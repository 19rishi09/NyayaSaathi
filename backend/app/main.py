import logging
import re
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session

from app import config
from app.database import Base, engine, get_db
from app.routers import auth, cases, chat, documents, drafts, lawyers


log = logging.getLogger("nyayasaathi")


def init_database(attempts: int = 4, delay: float = 3.0) -> None:
    """Connect and create the tables. A sleeping Neon project can take a few seconds to wake up,
    so try a few times before giving up with a readable message."""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)  # creates missing tables (no migration tool yet)
            return
        except OperationalError as exc:
            last_error = exc
            log.warning("Database not reachable yet (attempt %s/%s). Neon may be waking up...", attempt, attempts)
            time.sleep(delay)
    reason = str(getattr(last_error, "orig", last_error)).strip().splitlines()[0]
    raise RuntimeError(
        "Could not connect to the database. Check DATABASE_URL in backend/.env "
        "(password, host, and that the Neon project exists and you are online). "
        f"Details: {reason}"
    ) from last_error


def seed_demo_law_if_needed() -> None:
    """For development only: with LLM_PROVIDER=fake and no law loaded yet, load the clearly labelled
    DEMO placeholder sections so the case flow can be tried. Never runs in the automated tests,
    and never when a real model is configured (real laws are loaded with the ingest scripts)."""
    if config.LLM_PROVIDER != "fake" or config.ALLOW_SQLITE:
        return
    from sqlalchemy import func, select

    from app.database import SessionLocal
    from app.models import Lawyer, LawSection
    from ingest.seed_demo import seed, seed_lawyers

    with SessionLocal() as db:
        if (db.scalar(select(func.count()).select_from(LawSection)) or 0) == 0:
            seed(db)
            log.warning("Loaded the DEMO placeholder law (LLM_PROVIDER=fake). It is NOT real law text.")
        if (db.scalar(select(func.count()).select_from(Lawyer)) or 0) == 0:
            seed_lawyers(db)
            log.warning("Loaded FICTIONAL demo lawyers (LLM_PROVIDER=fake). They are not real people.")


def remove_demo_law_unless_fake() -> None:
    """With a real AI provider the DEMO placeholder law and the FICTIONAL demo lawyers must not exist:
    they are labelled as such, but a real answer could still cite the law and a real person could
    still read a made-up lawyer's details."""
    if config.LLM_PROVIDER == "fake":
        return
    from app.database import SessionLocal
    from ingest.seed_demo import remove, remove_lawyers

    try:
        with SessionLocal() as db:
            law = remove(db)
            lawyers = remove_lawyers(db)
            if law or lawyers:
                log.warning("Removed the DEMO law and the fictional demo lawyers: LLM_PROVIDER is not 'fake'.")
    except Exception:  # noqa: BLE001  (a failed clean-up must never stop the server from starting)
        log.exception("Could not check for the DEMO placeholder law")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    remove_demo_law_unless_fake()
    if config.LLM_PROVIDER == "fake" and not config.ALLOW_SQLITE:
        log.warning("LLM_PROVIDER=fake: every AI answer is canned demo data. Do not use this setting in production.")
    seed_demo_law_if_needed()
    yield


app = FastAPI(
    title="NyayaSaathi API",
    description="Backend for the AI Legal Aid Assistant. Legal information only, not legal advice.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_origin_regex=config.CORS_ORIGIN_REGEX,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _cors_headers(request: Request) -> dict:
    """CORS headers for responses built by the crash handler (CORSMiddleware does not see those),
    so the browser can read the error instead of showing a confusing 'network error'."""
    origin = request.headers.get("origin")
    if not origin:
        return {}
    allowed = origin in config.CORS_ORIGINS or bool(
        config.CORS_ORIGIN_REGEX and re.fullmatch(config.CORS_ORIGIN_REGEX, origin)
    )
    return {"Access-Control-Allow-Origin": origin, "Vary": "Origin"} if allowed else {}


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(PoolTimeoutError)
async def database_unavailable(request: Request, exc: Exception):
    log.error("Database error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "The database is temporarily unavailable. Please try again in a moment."},
    )


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on the server. Please try again."},
        headers=_cors_headers(request),
    )


app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(cases.router)
app.include_router(lawyers.router)
app.include_router(documents.router)
app.include_router(drafts.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


@app.get("/health/db", tags=["system"])
def health_db(db: Session = Depends(get_db)):
    """Opens a real database connection: use it to check that Neon is reachable."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": engine.dialect.name}


@app.get("/", tags=["system"])
def root():
    return {"name": "NyayaSaathi API", "docs": "/docs"}
