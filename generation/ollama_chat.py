"""Ask the chat model served by Ollama for one answer."""
from ingestion.ollama import post_json
from ingestion.settings import CHAT_MODEL

CHAT_PATH = "/api/chat"
CONTEXT_TOKENS = 8192       # five chunks are about 900 tokens; MLX models ignore it, GGUF models need it
KEEP_ALIVE = "10m"          # loading the model takes about 6 s; keep it between questions


class OllamaChat:
    def __init__(self, client, model=CHAT_MODEL):
        self.client = client
        self.model = model

    def complete(self, messages):
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,             # thinking gave the same answers 30 times slower (42 s instead of 1.4 s)
            "options": {"num_ctx": CONTEXT_TOKENS, "temperature": 0},
            "keep_alive": KEEP_ALIVE,
        }
        answer = post_json(self.client, CHAT_PATH, body)
        return answer["message"]["content"]
