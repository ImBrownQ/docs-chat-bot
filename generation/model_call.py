"""One chat call with the Ollama errors turned into OllamaError, used by summary and question rewriting."""
from ingestion.ollama import ollama_errors


def complete(chat, messages):
    with ollama_errors(chat.model):
        return chat.invoke(messages).content.strip()
