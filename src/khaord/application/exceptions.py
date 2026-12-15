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


class ResourceNotFound(Exception):
    """Raised when a project, run or requirement set does not exist or belongs to another user."""


class InvalidRequirementsState(Exception):
    """Raised when a requirements action does not fit the current step (e.g. approving twice)."""


class InvalidRequirementsInput(Exception):
    """Raised when answers or edited requirements are empty or do not match what was asked."""


class ResearchNotReady(Exception):
    """Raised when research is asked for a project whose requirements are not approved yet."""


class ArchitectureNotReady(Exception):
    """Raised when architecture is asked for before the project has a research report."""


class DevelopmentNotReady(Exception):
    """Raised when code is asked for before the requirements are approved and an architecture exists."""


class QaNotReady(Exception):
    """Raised when a review is asked for before a finished build exists."""


class DevelopmentInProgress(Exception):
    """Raised when a new build is asked for while the previous one is still being written."""


class ProjectLocked(Exception):
    """Raised when a project change no longer fits its stage (e.g. a new idea after the agents started)."""
