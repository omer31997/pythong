"""Database setup for Rahtuk Medical Services.

- Creates a SQLite engine `office.db` in the project directory.
- Exposes `SessionLocal` for sessions and a `get_session` context manager.
- Provides `init_db()` which calls `Base.metadata.create_all(engine)`.

Compatible with `Base` defined in `models.py`.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from models import Base

# Database file next to this module
DB_PATH = Path(__file__).resolve().parent / "office.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

# Engine and sessionmaker configured for SQLAlchemy 2.0 style
engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True, expire_on_commit=False)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Yield a transactional `Session` and handle commit/rollback automatically."""
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create all tables (if they don't exist) using `Base` from `models.py`."""
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    print(f"Initializing database at: {DB_PATH}")
    init_db()
    print("Database initialized.")
