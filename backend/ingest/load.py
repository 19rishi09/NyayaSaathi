"""Step 4: write the sections to the database. Safe to run again and again.

Running twice never duplicates anything: rows are matched on (act, section_no) and updated in place. A section
whose heading or text changed gets its embedding cleared, so it is embedded again. Sections that disappeared from
the new parse are deleted (unless prune=False). The whole load for one Act is a single transaction: if anything
fails, nothing is half-written.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from sqlalchemy import select

from ingest.embeddings import EmbeddingCache, Embedder, embed_all, embedding_text
from ingest.sectionize import SectionRecord
from ingest.sources import Source


@dataclass
class LoadStats:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0

    def line(self) -> str:
        return f"created {self.created}, updated {self.updated}, unchanged {self.unchanged}, deleted {self.deleted}"


def open_database():
    """Imported late on purpose: validating a PDF (--dry-run) must work without any database settings."""
    from app import models  # noqa: F401  (registers the tables)
    from app.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)  # creates law_acts / law_sections if the backend has not yet
    return SessionLocal


def load_act(session, source: Source, sections: list[SectionRecord], prune: bool = True) -> LoadStats:
    from app.models import LawAct, LawSection, utcnow

    stats = LoadStats()
    try:
        act = session.scalar(select(LawAct).where(LawAct.code == source.code))
        if act is None:
            act = LawAct(code=source.code)
            session.add(act)
        act.short_name = source.short_name
        act.full_name = source.full_name
        act.year = source.year
        act.kind = source.kind
        act.source_url = source.source_url
        act.as_on = source.as_on
        act.section_count = sum(1 for s in sections if s.parent_no is None)
        act.loaded_at = utcnow()
        session.flush()

        existing = {s.section_no: s for s in session.scalars(select(LawSection).where(LawSection.act_id == act.id))}
        seen: set[str] = set()
        for rec in sections:
            seen.add(rec.section_no)
            row = existing.get(rec.section_no)
            if row is None:
                session.add(
                    LawSection(
                        act_id=act.id,
                        section_no=rec.section_no,
                        parent_no=rec.parent_no,
                        heading=rec.heading,
                        chapter=rec.chapter,
                        text=rec.text,
                        source_method=rec.source_method,
                        needs_review=rec.needs_review,
                    )
                )
                stats.created += 1
                continue
            fields = {
                "parent_no": rec.parent_no,
                "heading": rec.heading,
                "chapter": rec.chapter,
                "text": rec.text,
                "source_method": rec.source_method,
                "needs_review": rec.needs_review,
            }
            if all(getattr(row, k) == v for k, v in fields.items()):
                stats.unchanged += 1
                continue
            # a section recovered by the model that a person has already approved stays approved when the model
            # returns the very same text again (otherwise every re-run would take the approval away)
            if (
                row.source_method == "llm"
                and rec.source_method == "llm"
                and not row.needs_review
                and row.heading == rec.heading
                and row.text == rec.text
            ):
                stats.unchanged += 1
                continue
            if row.heading != rec.heading or row.text != rec.text:
                row.embedding = None  # the old vector no longer describes this text
            for k, v in fields.items():
                setattr(row, k, v)
            stats.updated += 1
        if prune:
            for number, row in existing.items():
                if number not in seen:
                    session.delete(row)
                    stats.deleted += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return stats


def embed_pending(
    session,
    code: str,
    embedder: Embedder,
    cache: EmbeddingCache,
    *,
    batch_size: int = 20,
    pause: float = 0.5,
    limit: Optional[int] = None,
    chunk: int = 100,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> int:
    """Embeds every section of the Act that has no vector yet. Saves to the database every `chunk` sections, so a
    stopped run keeps its progress (the cache keeps it too)."""
    from app.models import LawAct, LawSection

    act = session.scalar(select(LawAct).where(LawAct.code == code))
    if act is None:
        return 0
    rows = list(
        session.scalars(
            select(LawSection).where(LawSection.act_id == act.id, LawSection.embedding.is_(None)).order_by(LawSection.id)
        )
    )
    if limit is not None:
        rows = rows[:limit]
    total, done = len(rows), 0
    for start in range(0, total, chunk):
        part = rows[start : start + chunk]
        texts = [embedding_text(act.short_name, r.section_no, r.heading, r.text) for r in part]
        vectors = embed_all(embedder, texts, cache, batch_size=batch_size, pause=pause)
        for row, vector in zip(part, vectors):
            row.embedding = vector
        session.commit()
        done += len(part)
        if on_progress:
            on_progress(done, total)
    return done
