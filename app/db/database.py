"""Database engine, session factory and declarative base."""

from contextlib import asynccontextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.core.config import settings

if not settings.DATABASE_URL:
    raise ValueError("DATABASE_URL topilmadi. .env faylini tekshiring.")

# SQLAlchemy engine (connection pooling is enabled by default).
engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DB_ECHO,
)

# Session factory used to create short-lived database sessions.
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# Declarative base for all SQLAlchemy models.
Base = declarative_base()


def get_db():
    """Yield a database session for FastAPI dependency injection."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def get_db_context():
    """Async context manager for database sessions (for background tasks)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
