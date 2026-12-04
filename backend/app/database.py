"""Database connection: Neon (PostgreSQL). SQLite exists only for the automated tests."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config
from app.dburl import normalize_database_url

_url = normalize_database_url(config.DATABASE_URL)

_engine_kwargs: dict = {"pool_pre_ping": True}  # replaces connections Neon closed while it was asleep
if _url.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _engine_kwargs.update(
        pool_size=5,  # Neon's free plan has a limited number of connections
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=300,
        connect_args={"connect_timeout": 15},  # a sleeping Neon project can take a few seconds to wake
    )

engine = create_engine(_url, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
