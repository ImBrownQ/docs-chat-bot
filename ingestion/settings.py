"""Settings shared by indexing and question answering."""
import os
from pathlib import Path

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "bge-m3"
CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen3.5:9b-mlx")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = str(PROJECT_ROOT / ".lancedb")    # one store, whatever folder the command is run from
TABLE_NAME = "chunks"
QA_LOG_PATH = os.environ.get("QA_LOG_PATH", str(PROJECT_ROOT / "logs" / "qa.jsonl"))   # gitignored
EMBED_DIMENSIONS = 1024
