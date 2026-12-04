"""Reads settings from environment variables (and the .env file)."""
import os

from dotenv import load_dotenv

from app.dburl import clean_database_url, validate_database_url

load_dotenv()


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Missing required setting '{name}'. Copy .env.example to .env and fill it in."
        )
    return value


# Only the automated tests may use SQLite (see tests/conftest.py). The real app is Neon / PostgreSQL only.
ALLOW_SQLITE = os.getenv("NYAYA_ALLOW_SQLITE") == "1"
DATABASE_URL = clean_database_url(_require("DATABASE_URL"))
validate_database_url(DATABASE_URL, allow_sqlite=ALLOW_SQLITE)
SECRET_KEY = _require("SECRET_KEY")
if SECRET_KEY.startswith("replace-me") or len(SECRET_KEY) < 32:
    raise RuntimeError(
        "SECRET_KEY is missing or too weak. Generate one with: "
        'python -c "import secrets; print(secrets.token_urlsafe(48))"'
    )

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
    ).split(",")
    if o.strip()
]
# Optional regex for extra allowed origins (e.g. Vercel preview URLs). Empty = disabled.
CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX") or None

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
# Absolute path, so uploads land in the same place no matter where the server is started from
UPLOAD_DIR = os.path.abspath(os.getenv("UPLOAD_DIR", "uploads"))


# ---------------------------------------------------------------------------
# AI / case engine settings. Everything is read when it is used, so tests can change them.
# ---------------------------------------------------------------------------
# "gemini" (real) or "fake" (deterministic canned answers: tests and frontend development, no key needed)
LLM_PROVIDER = (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# Model names change over time: copy the current ones from Google's documentation into .env.
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
VISION_MODEL = os.getenv("VISION_MODEL", "").strip() or LLM_MODEL
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "").strip()
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

# A search result counts as "a good match" only if its keyword score or its meaning score passes
# one of these. They are starting values: calibrate them on your own questions.
RETRIEVAL_MIN_BM25 = float(os.getenv("RETRIEVAL_MIN_BM25", "2.0"))
RETRIEVAL_MIN_COSINE = float(os.getenv("RETRIEVAL_MIN_COSINE", "0.55"))

# Calls to the AI per user per hour (chat, documents, every case step that uses the AI)
AI_RATE_LIMIT_PER_HOUR = int(os.getenv("AI_RATE_LIMIT_PER_HOUR", "60"))

MAX_EVIDENCE_PER_CASE = int(os.getenv("MAX_EVIDENCE_PER_CASE", "8"))
# Evidence photos are shrunk so that their longest side is at most this many pixels
EVIDENCE_MAX_SIDE_PX = int(os.getenv("EVIDENCE_MAX_SIDE_PX", "2000"))
