"""Talk to the local Ollama server; shared by embedding (indexing) and chat (answering)."""
from contextlib import contextmanager

import httpx
import ollama

from ingestion.settings import OLLAMA_URL

NOT_FOUND = 404


class OllamaError(Exception):
    """str(error) is shown to users, so it holds no command; the command that fixes it is in hint, for the CLIs."""
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.hint = hint


REQUEST_TIMEOUT = 300       # seconds; the first call loads the model into memory, so allow it time


def ollama_client(url=OLLAMA_URL, timeout=REQUEST_TIMEOUT):
    return httpx.Client(base_url=url, timeout=timeout)


TAGS_PATH = "/api/tags"
LATEST_TAG = ":latest"


def connection_error():
    return OllamaError("Không kết nối được Ollama.", hint="ollama serve")


def missing_model_error(model):
    return OllamaError(f"Chưa có model {model}.", hint=f"ollama pull {model}")


@contextmanager
def ollama_errors(model):
    """Turn the errors of the ollama library (under LangChain's ChatOllama and OllamaEmbeddings) into OllamaError."""
    try:
        yield
    # The library raises the built-in ConnectionError on plain requests, but lets httpx.ConnectError
    # through on streamed ones, and ChatOllama always streams.
    except (ConnectionError, httpx.ConnectError) as error:
        raise connection_error() from error
    except ollama.ResponseError as error:
        if error.status_code == NOT_FOUND:
            raise missing_model_error(model) from error
        raise OllamaError(f"Ollama báo lỗi {error.status_code}: {error.error}") from error


def model_digest(client, model):
    """The digest of the pulled model: it changes when `ollama pull` brings a new version."""
    try:
        response = client.get(TAGS_PATH)
    except httpx.ConnectError as error:
        raise connection_error() from error
    if response.is_error:
        raise OllamaError(f"Ollama báo lỗi {response.status_code}: {response.text}")
    wanted_names = {model, model + LATEST_TAG}
    for listed in response.json()["models"]:
        if listed["name"] in wanted_names:
            return listed["digest"]
    raise missing_model_error(model)
