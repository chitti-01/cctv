from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _normalize_database_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def build_engine(database_url: str | None = None) -> Engine:
    settings = get_settings()
    raw_url = database_url or settings.DATABASE_URL
    normalized_url = _normalize_database_url(raw_url)

    connect_args = {}
    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if normalized_url.startswith("sqlite:///"):
            db_file = normalized_url.replace("sqlite:///", "", 1)
            if db_file != ":memory:":
                Path(db_file).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        normalized_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )

    if normalized_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
