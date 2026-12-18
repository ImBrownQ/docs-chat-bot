"""Fingerprints that tell whether a file must be indexed again: its content, and the pipeline that indexed it.

The pipeline key is derived at run time, not bumped by hand, so it cannot be forgotten: it changes with
the parsing/chunking/embedding/storing code (constants included), the Docling, langchain-ollama, ollama and
fastembed versions, the embedding model and the keyword (BM25) model.
It misses Tesseract, its language data and the model weights in the Hugging Face cache: use --force
after changing those."""
import hashlib
from importlib import metadata

from ingestion.ollama import model_digest
from ingestion.settings import EMBED_DIMENSIONS, EMBED_MODEL, PROJECT_ROOT, SPARSE_MODEL

INGESTION_FOLDER = PROJECT_ROOT / "ingestion"
PIPELINE_MODULES = ("chunking.py", "embedding.py", "models.py", "text_cleaning.py", "store.py")
PIPELINE_PACKAGES = ("docling", "docling-core", "docling-parse", "docling-ibm-models", "pypdfium2",
                     "langchain-ollama", "ollama",     # they pass the parameters and build the /api/embed body
                     "fastembed")                      # it turns the text into keyword vectors
HASH_NAME = "sha256"


def content_hash(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, HASH_NAME).hexdigest()


def pipeline_files():
    """Every parser module, so a new one is covered without editing this list."""
    files = sorted((INGESTION_FOLDER / "documents").glob("*.py"))
    for name in PIPELINE_MODULES:
        files.append(INGESTION_FOLDER / name)
    return files


def package_versions():
    versions = {}
    for package in PIPELINE_PACKAGES:
        versions[package] = metadata.version(package)
    return versions


def pipeline_key(embed_model_digest, files=None, versions=None, root=INGESTION_FOLDER):
    if files is None:
        files = pipeline_files()
    if versions is None:
        versions = package_versions()
    digest = hashlib.new(HASH_NAME)
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    for package in sorted(versions):
        digest.update(f"{package}=={versions[package]}".encode())
    digest.update(f"{EMBED_MODEL}@{embed_model_digest}/{EMBED_DIMENSIONS}".encode())
    digest.update(SPARSE_MODEL.encode())
    return digest.hexdigest()


def current_pipeline_key(client):
    """Asks Ollama for the embedding model digest: raises OllamaError when it is down or the model is missing."""
    return pipeline_key(model_digest(client, EMBED_MODEL))
