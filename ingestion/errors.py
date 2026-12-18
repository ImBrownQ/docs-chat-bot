"""The parent of the errors raised when a service the app needs (Ollama, Qdrant) fails."""


class ServiceError(Exception):
    """str(error) is shown to users, so it holds no command; the command that fixes it is in hint, for the CLIs."""
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.hint = hint
