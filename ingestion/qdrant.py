"""Talk to the Qdrant server (started with docker compose); shared by indexing, the UI and search."""
from contextlib import contextmanager

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from ingestion.errors import ServiceError
from ingestion.settings import QDRANT_URL

START_COMMAND = "docker compose up -d qdrant"
REQUEST_TIMEOUT = 60        # seconds; an upsert of a long file waits for the write to finish


class QdrantError(ServiceError):
    pass


def build_client(url=QDRANT_URL, transport=None):
    """transport is for tests: a fake httpx transport instead of the network."""
    extra = {}
    if transport is not None:
        extra["transport"] = transport
    # check_compatibility asks the server for its version on start; the versions are pinned instead.
    return QdrantClient(url=url, timeout=REQUEST_TIMEOUT, check_compatibility=False, **extra)


@contextmanager
def qdrant_errors():
    """Every network failure comes as ResponseHandlingException, with the httpx error in .source."""
    try:
        yield
    except ResponseHandlingException as error:
        if isinstance(error.source, httpx.ConnectError):
            raise QdrantError("Không kết nối được Qdrant.", hint=START_COMMAND) from error
        raise QdrantError(f"Qdrant không trả lời: {type(error.source).__name__}") from error
    except UnexpectedResponse as error:
        raise QdrantError(f"Qdrant báo lỗi {error.status_code}: {error.reason_phrase}") from error
