"""Errors raised by conversation configuration, storage and use cases."""


class ConversationError(Exception):
    """Base class for conversation persistence errors."""


class DemoUserConfigError(ConversationError, ValueError):
    """Configured demo users are missing an id or display name, or repeat an id."""


class SchemaVersionError(ConversationError, RuntimeError):
    """The database schema is newer than this code can read."""


class UnknownUserError(ConversationError, LookupError):
    """The user id is not one of the configured demo users."""


class ConversationNotFound(ConversationError, LookupError):
    """No live conversation with this id belongs to the user."""


class ExchangeNotFound(ConversationError, LookupError):
    """No live exchange with this id belongs to the user."""


class ExchangeNotOwned(ExchangeNotFound):
    """The exchange exists but is not readable or ratable by this user."""


class ChartNotFound(ConversationError, LookupError):
    """No chart snapshot with this id belongs to the exchange."""


class InvalidTitleError(ConversationError, ValueError):
    """A conversation title is empty or too long."""


class InvalidRatingError(ConversationError, ValueError):
    """A rating must be up, down or None."""


class RatingNotAllowedError(ConversationError, ValueError):
    """Only exchanges with an answer can be rated."""


class InvalidChartError(ConversationError, ValueError):
    """A chart snapshot is missing fields or references missing columns."""


class InvalidExchangeError(ConversationError, ValueError):
    """An exchange needs an answer, an error, or a notice."""
