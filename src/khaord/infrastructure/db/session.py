from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from khaord.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Create the MVP tables when they are missing. This is a development bootstrap."""
    from khaord.infrastructure.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
