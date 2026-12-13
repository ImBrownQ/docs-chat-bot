"""Talk to the local Ollama server; shared by embedding (indexing) and chat (answering)."""
import httpx

from ingestion.settings import OLLAMA_URL

NOT_FOUND = 404


class OllamaError(Exception):
    """str(error) is shown to users, so it holds no command; the command that fixes it is in hint, for the CLIs."""
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.hint = hint


def ollama_client(url=OLLAMA_URL, timeout=300):
    """The first call loads the model into memory, so allow it time."""
    return httpx.Client(base_url=url, timeout=timeout)


def post_json(client, path, body):
    """POST to Ollama and return the JSON answer; every failure becomes an OllamaError."""
    model = body["model"]
    try:
        response = client.post(path, json=body)
    except httpx.ConnectError as error:
        raise OllamaError("Không kết nối được Ollama.", hint="ollama serve") from error
    if response.status_code == NOT_FOUND:
        raise OllamaError(f"Chưa có model {model}.", hint=f"ollama pull {model}")
    if response.is_error:
        raise OllamaError(f"Ollama báo lỗi {response.status_code}: {response.text}")
    return response.json()
