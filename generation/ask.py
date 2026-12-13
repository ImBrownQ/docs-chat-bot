"""Ask one question from the command line: python -m generation.ask "câu hỏi" """
import sys

from generation.answer import answer_question
from generation.citations import source_label
from generation.ollama_chat import OllamaChat
from ingestion.embedding import OllamaEmbedder
from ingestion.ollama import OllamaError, ollama_client
from ingestion.settings import DB_PATH
from ingestion.store import open_table
from retrieval.search import EmptyIndexError

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
USAGE = 'Cách dùng: python -m generation.ask "câu hỏi"'
FIX_HINT_LABEL = "Cách sửa:"
NO_CITATION_WARNING = "⚠ Câu trả lời không có trích dẫn."
EXCERPT_CHARS = 120
EXCERPT_INDENT = "    "


def excerpt(text):
    one_line = " ".join(text.split())
    return one_line[:EXCERPT_CHARS].strip()


def print_answer(answer):
    print(answer.text)
    if answer.citations:
        print()
        print("Nguồn:")
    for number, chunk in answer.citations:
        print(f"[{number}] {source_label(chunk)}")
        print(f"{EXCERPT_INDENT}{excerpt(chunk.text)}")
    if not answer.cited:
        print()
        print(NO_CITATION_WARNING)


def run(question, table, embedder, chat):
    """Returns the exit code."""
    try:
        answer = answer_question(question, table, embedder, chat)
    except (EmptyIndexError, OllamaError) as failure:
        print(failure)
        if failure.hint:
            print(f"{FIX_HINT_LABEL} {failure.hint}")
        return EXIT_FAILED
    print_answer(answer)
    return EXIT_OK


def main(arguments):
    question = " ".join(arguments).strip()
    if not question:
        print(USAGE)
        return EXIT_USAGE
    client = ollama_client()
    return run(question, open_table(DB_PATH), OllamaEmbedder(client), OllamaChat(client))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
