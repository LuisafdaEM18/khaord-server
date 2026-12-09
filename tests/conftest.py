from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from khaord.infrastructure.db.models import UserModel
from khaord.infrastructure.db.session import SessionLocal
from khaord.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    created_emails: list[str] = []
    with TestClient(app) as test_client:
        test_client.created_emails = created_emails  # type: ignore[attr-defined]
        yield test_client
    if not created_emails:
        return
    with SessionLocal() as session:
        session.execute(delete(UserModel).where(UserModel.email.in_(created_emails)))
        session.commit()


def unique_email() -> str:
    return f"pytest-{uuid4()}@example.com"
