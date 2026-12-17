"""Find the chunks for a question: vector search, or vector and full-text search merged by RRF."""
from lancedb.rerankers import RRFReranker

from ingestion.ollama import ollama_errors
from ingestion.store import TEXT_COLUMN, count_rows, row_to_chunk

TOP_K = 5
HYBRID = "hybrid"
VECTOR = "vector"
MODES = (HYBRID, VECTOR)
VECTOR_COLUMN = "vector"
# Shown to users as is: no command here; the ask CLI adds the indexing hint for the terminal.
EMPTY_INDEX_MESSAGE = "Chưa có tài liệu nào để hỏi."
INDEX_COMMAND = "python -m ingestion.index"


class EmptyIndexError(Exception):
    """An empty store is not 'no answer in the documents': nothing has been indexed yet.
    Like OllamaError, the command that fixes it is in hint, printed by the CLIs only."""
    def __init__(self):
        super().__init__(EMPTY_INDEX_MESSAGE)
        self.hint = INDEX_COMMAND


def fts_safe(question):
    """Spaces are kept, not stripped: hybrid search raises on an empty text."""
    characters = []
    for character in question:
        if character.isalnum() or character.isspace():
            characters.append(character)
        else:
            characters.append(" ")
    return "".join(characters)


def search(question, table, embedder, top_k=TOP_K, mode=HYBRID):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    # LanceDB returns [] on an empty table, so the check is explicit, and done before calling Ollama.
    if count_rows(table) == 0:
        raise EmptyIndexError()
    with ollama_errors(embedder.model):
        vector = embedder.embed_query(question)
    if mode == VECTOR:
        query = table.search(vector, vector_column_name=VECTOR_COLUMN)
    else:
        query = table.search(query_type="hybrid", vector_column_name=VECTOR_COLUMN, fts_columns=TEXT_COLUMN)
        # A question wrapped in double quotes is a phrase query, which an index without positions rejects.
        query = query.vector(vector).text(fts_safe(question)).rerank(RRFReranker())
    # limit is also how many candidates each side of a hybrid search fetches before RRF.
    rows = query.limit(top_k).to_list()
    return [row_to_chunk(row) for row in rows]
