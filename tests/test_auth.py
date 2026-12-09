from uuid import uuid4

from sqlalchemy import select

from khaord.infrastructure.db.models import UserModel
from khaord.infrastructure.db.session import SessionLocal


def unique_email() -> str:
    return f"pytest-{uuid4()}@example.com"


def test_register_stores_user_without_returning_the_password(client) -> None:
    email = unique_email()
    client.created_emails.append(email)

    response = client.post(
        "/auth/register",
        json={"email": email.upper(), "password": "secret123", "full_name": "  Ada Lovelace  "},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == email
    assert body["full_name"] == "Ada Lovelace"
    assert body["is_active"] is True
    assert "password" not in body
    assert "password_hash" not in body

    with SessionLocal() as session:
        row = session.scalar(select(UserModel).where(UserModel.email == email))
    assert row is not None
    assert row.password_hash != "secret123"
    assert row.password_hash.startswith("$2")


def test_register_rejects_a_duplicate_email(client) -> None:
    email = unique_email()
    client.created_emails.append(email)
    payload = {"email": email, "password": "secret123", "full_name": "Ada"}

    first = client.post("/auth/register", json=payload)
    second = client.post("/auth/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_register_rejects_a_short_password_and_a_blank_name(client) -> None:
    email = unique_email()

    short_password = client.post(
        "/auth/register",
        json={"email": email, "password": "short", "full_name": "Ada"},
    )
    blank_name = client.post(
        "/auth/register",
        json={"email": email, "password": "secret123", "full_name": "   "},
    )

    assert short_password.status_code == 422
    assert blank_name.status_code == 422
    with SessionLocal() as session:
        row = session.scalar(select(UserModel).where(UserModel.email == email))
    assert row is None


def test_login_returns_a_bearer_token_for_the_registered_user(client) -> None:
    email = unique_email()
    client.created_emails.append(email)
    client.post(
        "/auth/register",
        json={"email": email, "password": "secret123", "full_name": "Ada"},
    )

    response = client.post("/auth/login", json={"email": email, "password": "secret123"})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]

    projects = client.get(
        "/projects",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert projects.status_code == 200
    assert projects.json() == []


def test_login_rejects_unknown_email_and_wrong_password(client) -> None:
    email = unique_email()
    client.created_emails.append(email)
    client.post(
        "/auth/register",
        json={"email": email, "password": "secret123", "full_name": "Ada"},
    )

    unknown = client.post(
        "/auth/login",
        json={"email": unique_email(), "password": "secret123"},
    )
    wrong_password = client.post(
        "/auth/login",
        json={"email": email, "password": "other-password"},
    )

    assert unknown.status_code == 401
    assert wrong_password.status_code == 401
