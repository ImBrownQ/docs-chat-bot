"""Settings shared by indexing and question answering."""
import os

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "bge-m3"
DB_PATH = ".lancedb"
TABLE_NAME = "chunks"
EMBED_DIMENSIONS = 1024
