"""Database tables."""
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, Float, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """DateTime that always comes back timezone-aware (UTC).
    Postgres/Neon already does this; SQLite drops the timezone, which made the
    browser read times as local time. This makes both behave the same."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    chats: Mapped[list["Chat"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    drafts: Mapped[list["Draft"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    cases: Mapped[list["Case"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # set explicitly when a message is added (NOT on rename, so renaming does not reorder the history)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="chats")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="chat", cascade="all, delete-orphan", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # "user" or "assistant"
    text: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    chat: Mapped[Chat] = relationship(back_populates="messages")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="processed")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    flagged_clauses: Mapped[list] = mapped_column(JSON, default=list)
    next_steps: Mapped[list] = mapped_column(JSON, default=list)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="documents")


class Draft(Base):
    __tablename__ = "drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    draft_type: Mapped[str] = mapped_column(String(40))  # "rti" or "consumer_complaint"
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="drafts")


# ---------------------------------------------------------------------------
# Law data (loaded by the command-line tool in backend/ingest, read by the app)
# ---------------------------------------------------------------------------
class LawAct(Base):
    """One Act or set of Rules, for example the Consumer Protection Act, 2019."""

    __tablename__ = "law_acts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # short id, e.g. "cpa2019"
    short_name: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(500))
    year: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))  # "act" or "rules"
    source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    as_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # date the official text was current
    section_count: Mapped[int] = mapped_column(Integer, default=0)  # sections only (not the per-term definition rows)
    loaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    sections: Mapped[list["LawSection"]] = relationship(
        back_populates="act", cascade="all, delete-orphan", order_by="LawSection.id"
    )


class LawSection(Base):
    """One section (or rule, or schedule) of an Act. A "Definitions" section also gets one extra row per
    defined term (section_no like "2(7)", parent_no "2") so a single definition can be found on its own."""

    __tablename__ = "law_sections"
    __table_args__ = (UniqueConstraint("act_id", "section_no", name="uq_law_sections_act_section"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    act_id: Mapped[int] = mapped_column(ForeignKey("law_acts.id", ondelete="CASCADE"), index=True)
    section_no: Mapped[str] = mapped_column(String(40))  # "2", "12A", "2(7)", "Schedule-1"
    parent_no: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # set for definition rows
    heading: Mapped[str] = mapped_column(Text, default="")
    chapter: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    # none_as_null: Python None must become SQL NULL (not the JSON value "null"), or "has no embedding yet" queries miss it
    embedding: Mapped[Optional[list]] = mapped_column(JSON(none_as_null=True), nullable=True)  # numbers, filled by --embed
    source_method: Mapped[str] = mapped_column(String(10), default="regex")  # "regex" or "llm"
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)

    act: Mapped[LawAct] = relationship(back_populates="sections")



# ---------------------------------------------------------------------------
# Cases: a problem the user describes, the proof they upload and what the engine worked out
# ---------------------------------------------------------------------------
class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="intake")  # intake | evidence | analysed | drafted
    problem: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(5), default="en")
    facts: Mapped[dict] = mapped_column(JSON, default=dict)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # private working data (search queries), never sent to the website
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    draft_ids: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="cases")
    evidence: Mapped[list["CaseEvidence"]] = relationship(
        back_populates="case", cascade="all, delete-orphan", order_by="CaseEvidence.id"
    )


class CaseEvidence(Base):
    __tablename__ = "case_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    mime: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))  # "photo" or "pdf"
    status: Mapped[str] = mapped_column(String(20), default="processed")  # processed | failed
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    case: Mapped[Case] = relationship(back_populates="evidence")


# ---------------------------------------------------------------------------
# The lawyer directory (read by "Find a lawyer"; filled with ingest/lawyers.py). Not tied to a user.
# ---------------------------------------------------------------------------
class Lawyer(Base):
    __tablename__ = "lawyers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    specialties: Mapped[list] = mapped_column(JSON, default=list)  # keys from config_data/lawyer_options.yaml
    city: Mapped[str] = mapped_column(String(80), index=True)
    state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    years_experience: Mapped[int | None] = mapped_column(Integer, nullable=True)
    languages: Mapped[list] = mapped_column(JSON, default=list)  # English names, e.g. "Hindi"
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    website: Mapped[str | None] = mapped_column(String(300), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    coords_exact: Mapped[bool] = mapped_column(Boolean, default=False)  # False = only the city centre
    bar_council_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    source: Mapped[str] = mapped_column(String(200), default="unknown")  # where the entry came from; "demo" for fictional ones
    verified: Mapped[bool] = mapped_column(Boolean, default=False)  # a person checked it
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    added_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


@event.listens_for(Base, "before_insert", propagate=True)
@event.listens_for(Base, "before_update", propagate=True)
def _strip_nul_characters(mapper, connection, target):
    """PostgreSQL refuses the NUL character (\\x00) in text columns (SQLite accepts it).
    Text from the AI code or a PDF could contain it, so remove it before any save."""
    for attr in mapper.column_attrs:
        value = getattr(target, attr.key, None)
        if isinstance(value, str) and "\x00" in value:
            setattr(target, attr.key, value.replace("\x00", ""))
