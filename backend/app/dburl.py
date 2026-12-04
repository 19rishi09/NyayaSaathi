"""Helpers for the database connection string (pure functions, easy to test)."""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

NEON_HELP = (
    "This project uses Neon (PostgreSQL). In the Neon dashboard open your project, click 'Connect', "
    "copy the connection string and paste it into backend/.env as DATABASE_URL=..."
)


def clean_database_url(raw: str) -> str:
    """Accepts what people really paste from Neon: a bare URL, a quoted URL, or the whole
    `psql 'postgresql://...'` command shown in the dashboard."""
    value = (raw or "").strip()
    if value.lower().startswith("psql"):
        value = value[4:].strip()
    return value.strip().strip("'\"").strip()


def validate_database_url(url: str, allow_sqlite: bool = False) -> None:
    """Fails early with a clear message instead of a confusing connection error later."""
    if not url:
        raise RuntimeError("DATABASE_URL is empty. " + NEON_HELP)
    if any(marker in url for marker in ("USER:PASSWORD", "@HOST/", "ep-xxxx", "your-neon")):
        raise RuntimeError("DATABASE_URL still contains the example placeholder. " + NEON_HELP)
    if url.startswith("sqlite"):
        if not allow_sqlite:
            raise RuntimeError("SQLite is not used by this project. " + NEON_HELP)
        return
    if not url.startswith(("postgresql://", "postgres://", "postgresql+psycopg2://")):
        raise RuntimeError("DATABASE_URL must start with postgresql://  " + NEON_HELP)


def normalize_database_url(url: str) -> str:
    """Neon gives 'postgresql://...'; SQLAlchemy needs the driver name added.
    Neon always needs SSL, so sslmode=require is added if it is missing."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    if url.startswith("postgresql+psycopg2://"):
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if (parts.hostname or "").endswith(".neon.tech") and "sslmode" not in query:
            query["sslmode"] = "require"
            url = urlunsplit(parts._replace(query=urlencode(query)))
    return url
