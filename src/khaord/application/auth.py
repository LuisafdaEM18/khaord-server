from datetime import datetime, timezone
from uuid import uuid4

from khaord.application.exceptions import (
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidPassword,
    InvalidToken,
)
from khaord.application.ports import PasswordHasher, TokenProvider, UserRepository
from khaord.domain.user import User

_MIN_PASSWORD_LENGTH = 8


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        passwords: PasswordHasher,
        tokens: TokenProvider,
    ) -> None:
        self._users = users
        self._passwords = passwords
        self._tokens = tokens

    def register(self, email: str, password: str, full_name: str | None) -> User:
        normalized_email = email.strip().lower()
        if len(password) < _MIN_PASSWORD_LENGTH:
            raise InvalidPassword("Password must be at least 8 characters")
        if self._users.get_by_email(normalized_email) is not None:
            raise EmailAlreadyRegistered("Email is already registered")

        try:
            password_hash = self._passwords.hash(password)
        except ValueError as exc:
            raise InvalidPassword("Password is too long") from exc

        now = datetime.now(timezone.utc)
        user = User(
            id=uuid4(),
            email=normalized_email,
            password_hash=password_hash,
            full_name=_clean_name(full_name),
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        return self._users.add(user)

    def login(self, email: str, password: str) -> str:
        user = self._users.get_by_email(email.strip().lower())
        if user is None or not user.is_active:
            raise InvalidCredentials("Invalid email or password")
        if not self._passwords.verify(password, user.password_hash):
            raise InvalidCredentials("Invalid email or password")
        return self._tokens.issue(user.id)

    def authenticate(self, token: str) -> User:
        user_id = self._tokens.read_user_id(token)
        user = self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidToken("Invalid or expired token")
        return user


def _clean_name(full_name: str | None) -> str | None:
    if full_name is None:
        return None
    cleaned = full_name.strip()
    return cleaned or None
