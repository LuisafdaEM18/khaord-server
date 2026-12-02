from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from passlib.context import CryptContext

from khaord.application.exceptions import InvalidToken
from khaord.config import settings

_password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class PasslibPasswordHasher:
    def hash(self, password: str) -> str:
        return _password_context.hash(password)

    def verify(self, plain_password: str, password_hash: str) -> bool:
        try:
            return _password_context.verify(plain_password, password_hash)
        except (ValueError, TypeError):
            return False


class JwtTokenProvider:
    def issue(self, user_id: UUID) -> str:
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.access_token_expire_minutes
        )
        payload = {"sub": str(user_id), "exp": expires_at}
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        return token if isinstance(token, str) else token.decode("utf-8")

    def read_user_id(self, token: str) -> UUID:
        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret,
                algorithms=[settings.jwt_algorithm],
            )
            return UUID(str(payload["sub"]))
        except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
            raise InvalidToken("Invalid or expired token") from exc
