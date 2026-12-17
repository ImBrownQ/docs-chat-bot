"""The chat model served by Ollama, through LangChain's ChatOllama."""
from langchain_ollama import ChatOllama

from ingestion.ollama import REQUEST_TIMEOUT
from ingestion.settings import CHAT_MODEL, OLLAMA_URL

CONTEXT_TOKENS = 8192       # five chunks are about 900 tokens; MLX models ignore it, GGUF models need it
KEEP_ALIVE = "10m"          # loading the model takes about 6 s; keep it between questions


def build_chat(url=OLLAMA_URL, model=CHAT_MODEL, transport=None):
    """transport is for tests: a fake httpx transport instead of the network."""
    return ChatOllama(
        model=model,
        base_url=url,
        reasoning=False,            # thinking gave the same answers 30 times slower (42 s instead of 1.4 s)
        num_ctx=CONTEXT_TOKENS,
        temperature=0,
        keep_alive=KEEP_ALIVE,
        client_kwargs={"timeout": REQUEST_TIMEOUT, "transport": transport},
    )
