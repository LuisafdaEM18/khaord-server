class EmailAlreadyRegistered(Exception):
    """Raised when a registration uses an email that already exists."""


class InvalidPassword(Exception):
    """Raised when a new password does not meet the registration rule."""


class InvalidCredentials(Exception):
    """Raised when the email and password do not match an active user."""


class InvalidToken(Exception):
    """Raised when a bearer token is missing, expired, or not a known user."""


class InvalidProjectData(Exception):
    """Raised when a project name or idea description is empty."""


class ModelUnavailable(Exception):
    """Raised when the language model runtime cannot complete a request."""
