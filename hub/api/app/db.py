"""Database engine and session. Every query goes through SQLAlchemy with bound parameters."""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import database_url


class Base(DeclarativeBase):
    pass


def _engine():
    url = database_url()
    if url.startswith("sqlite"):
        args = {"check_same_thread": False, "timeout": 30}
        if ":memory:" in url or url.rstrip("/") in ("sqlite:", "sqlite:/"):
            # one shared connection, so an in-memory test database lives as long as the process
            return create_engine(url, connect_args=args, poolclass=StaticPool)
        # a file database gets a connection per thread, so the monitor thread and requests never share one
        return create_engine(url, connect_args=args)
    return create_engine(url, pool_pre_ping=True, pool_recycle=1800, pool_size=10, max_overflow=10)


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
