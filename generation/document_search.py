"""The search_documents tool declaration and running the model's tool calls on the retriever."""
import re
import unicodedata

from retrieval.document_filter import comparable, quoted_matches, quoted_phrases, quoted_spans
from retrieval.retriever import TOP_K, document_to_chunk, reciprocal_rank_fusion

SEARCH_TOOL_NAME = "search_documents"
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": SEARCH_TOOL_NAME,
        "description": "Tìm các đoạn liên quan trong tài liệu nội bộ.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Câu hỏi đầy đủ, tự đứng một mình. Giữ nguyên văn câu hỏi của người dùng, kể cả cụm trong "
                        "ngoặc; nếu là câu hỏi tiếp theo thì thay đại từ và phần bị lược bằng tên tài liệu hoặc "
                        "đối tượng lấy từ ngữ cảnh hội thoại."
                    ),
                },
            },
            "required": ["query"],
        },
    },
}


def whole_term_pattern(text):
    pattern = r"(?<!\w)(?<!\w[-/.])" + re.escape(text) + r"(?!\w)(?![-/.]\w)"
    return re.compile(pattern, re.IGNORECASE)


def overlaps_quoted_span(start, end, spans):
    for span_start, span_end in spans:
        if start < span_end and end > span_start:
            return True
    return False


def replace_quoted_in_place(query, inner, quoted_text):
    spans = quoted_spans(query)
    for match in whole_term_pattern(inner).finditer(query):
        if overlaps_quoted_span(match.start(), match.end(), spans):
            continue
        return query[:match.start()] + quoted_text + query[match.end():]
    return None


def keep_quoted_phrases(question, rewritten):
    """Retrieval filters by the quoted document name, so a phrase the model dropped is put back.
    Its original quoted text goes back where the phrase text is in the query, or at the end when absent."""
    question = unicodedata.normalize("NFC", question)
    rewritten = unicodedata.normalize("NFC", rewritten)
    present = list(quoted_phrases(rewritten))
    for quoted_text, inner in quoted_matches(question):
        phrase = comparable(inner)
        if phrase in present:
            continue
        present.append(phrase)
        replaced = replace_quoted_in_place(rewritten, inner, quoted_text)
        if replaced is not None:
            rewritten = replaced
        elif rewritten:
            rewritten = f"{rewritten} {quoted_text}"
        else:
            rewritten = quoted_text
    return rewritten


def requested_query(tool_call, question):
    """The query of a search_documents call, or the original question when the call is malformed."""
    if tool_call.get("name") != SEARCH_TOOL_NAME:
        return question
    query = tool_call["args"].get("query")
    if not isinstance(query, str):
        return question
    query = query.strip()
    if not query:
        return question
    return keep_quoted_phrases(question, query)


def distinct_queries(tool_calls, question):
    queries = []
    for tool_call in tool_calls:
        query = requested_query(tool_call, question)
        if query not in queries:
            queries.append(query)
    return queries


def unique_documents(documents):
    """Keeps each chunk once in the retriever's order, at most TOP_K chunks."""
    seen = set()
    kept = []
    for document in documents:
        chunk_id = document.metadata["chunk_id"]
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        kept.append(document)
        if len(kept) >= TOP_K:
            break
    return kept


def combined_documents(rankings):
    if len(rankings) == 1:
        return unique_documents(rankings[0])
    return reciprocal_rank_fusion(rankings, TOP_K)


def run_tool_calls(tool_calls, question, retriever):
    """Runs each distinct query and returns (chunks, queries) for the answer."""
    queries = distinct_queries(tool_calls, question)
    rankings = []
    for query in queries:
        rankings.append(retriever.invoke(query))
    documents = combined_documents(rankings)
    chunks = []
    for document in documents:
        chunks.append(document_to_chunk(document))
    return tuple(chunks), queries
