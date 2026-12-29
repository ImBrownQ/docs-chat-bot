"""Ask one question from the command line: python -m generation.ask "câu hỏi" """
import sys

from generation.answer import DIRECT_REPLY_NOTE, answer_question
from generation.citations import excerpt, source_label
from generation.ollama_chat import build_chat
from generation.qa_log import answer_record, append_record
from ingestion.embedding import build_embedder, build_sparse_embedder
from ingestion.errors import ServiceError
from ingestion.qdrant import build_client
from ingestion.settings import QA_LOG_PATH
from ingestion.store import open_chunks
from retrieval.rerank import build_retriever
from retrieval.retriever import EmptyIndexError

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
USAGE = 'Cách dùng: python -m generation.ask "câu hỏi"'
FIX_HINT_LABEL = "Cách sửa:"
NO_CITATION_WARNING = "⚠ Câu trả lời không có trích dẫn."
EXCERPT_CHARS = 120
EXCERPT_INDENT = "    "
LOG_CHANNEL = "cli"


def print_answer(answer):
    print(answer.text)
    if answer.citations:
        print()
        print("Nguồn:")
    for number, chunk in answer.citations:
        print(f"[{number}] {source_label(chunk)}")
        print(f"{EXCERPT_INDENT}{excerpt(chunk.text, EXCERPT_CHARS)}")
    if not answer.cited:
        print()
        if not answer.not_found and not answer.chunks:
            print(DIRECT_REPLY_NOTE)
        else:
            print(NO_CITATION_WARNING)


def run(question, retriever, chat, log_path):
    """Returns the exit code."""
    try:
        answer = answer_question(question, retriever, chat)
    except (EmptyIndexError, ServiceError) as failure:
        append_record(answer_record(question, LOG_CHANNEL, error=str(failure)), log_path)
        print(failure)
        if failure.hint:
            print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    append_record(answer_record(question, LOG_CHANNEL, answer=answer), log_path)
    print_answer(answer)
    return EXIT_OK


def main(arguments):
    question = " ".join(arguments).strip()
    if not question:
        print(USAGE)
        return EXIT_USAGE
    table = open_chunks(build_client(), build_sparse_embedder())
    retriever = build_retriever(table, build_embedder())
    return run(question, retriever, build_chat(), QA_LOG_PATH)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
