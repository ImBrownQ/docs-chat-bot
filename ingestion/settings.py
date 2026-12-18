"""Settings shared by indexing and question answering."""
import os
from pathlib import Path

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "bge-m3"
CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen3.5:9b-mlx")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(PROJECT_ROOT / "data" / "uploads"))   # files sent from the UI
QA_LOG_PATH = os.environ.get("QA_LOG_PATH", str(PROJECT_ROOT / "logs" / "qa.jsonl"))   # gitignored
EMBED_DIMENSIONS = 1024
QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")
# collections are named <prefix>chunks and <prefix>files; the E2E tests use a random prefix
COLLECTION_PREFIX = os.environ.get("COLLECTION_PREFIX", "")
SPARSE_MODEL = "Qdrant/bm25"        # keyword vectors (BM25), computed on this machine by fastembed
SPARSE_CACHE = str(PROJECT_ROOT / ".venvs" / "fastembed")     # gitignored; the default, /tmp, is wiped on reboot
