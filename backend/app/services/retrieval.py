"""Finds the sections of the law that match a question.

Two searches run side by side and their rankings are merged (reciprocal rank fusion):
  1. BM25: keyword match, implemented here so there is nothing extra to install
  2. cosine similarity over the embeddings stored with each section (meaning match)
If the embeddings are not available (no embedding model set, or sections not embedded yet),
BM25 alone is used.

The index is built lazily from the law_sections table and kept in memory.
Call invalidate() after loading new Acts."""
import math
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from app import config
from ingest.textutil import stem  # the same rough stemmer as `python -m ingest.search`

STOPWORDS = frozenset(
    "a an the of to in on for and or is are was were be been by with as at from that this it its if any "
    "shall may such not no under which who whom their his her them they he she i my me we our you your "
    "has have had do does did can will would should than then so also into upon".split()
)
_TOKEN = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+")
RRF_K = 60


def tokenize(text: str) -> list[str]:
    """Lower-case words without common endings, so 'prices' matches 'price' and 'charged' matches 'charge'."""
    return [stem(t) for t in _TOKEN.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]


@dataclass
class Section:
    id: int
    act_id: int
    act_code: str
    act_name: str
    section_no: str
    heading: str
    text: str
    parent_no: Optional[str] = None
    embedding: Optional[list] = None


@dataclass
class Hit:
    section: Section
    score: float
    bm25: float = 0.0
    cosine: Optional[float] = None


@dataclass
class SearchResult:
    hits: list = field(default_factory=list)
    no_good_match: bool = True


def cosine(a: list, b: list) -> float:
    if len(a) != len(b):  # vectors from two different models cannot be compared
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class Index:
    K1, B = 1.5, 0.75

    def __init__(self, sections: list):
        self.sections = sections
        self.docs = []
        for s in sections:
            # the heading counts double: a heading match is a strong signal
            self.docs.append(tokenize(f"{s.heading} {s.heading} {s.act_name} {s.text}"))
        self.doc_len = [len(d) for d in self.docs]
        self.avg_len = (sum(self.doc_len) / len(self.docs)) if self.docs else 0.0
        self.freq = []
        df: dict = {}
        for tokens in self.docs:
            counts: dict = {}
            for t in tokens:
                counts[t] = counts.get(t, 0) + 1
            self.freq.append(counts)
            for t in counts:
                df[t] = df.get(t, 0) + 1
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def bm25(self, query: str) -> list[float]:
        terms = tokenize(query)
        scores = [0.0] * len(self.docs)
        for i, counts in enumerate(self.freq):
            norm = self.K1 * (1 - self.B + self.B * self.doc_len[i] / (self.avg_len or 1))
            total = 0.0
            for t in terms:
                f = counts.get(t)
                if f:
                    total += self.idf.get(t, 0.0) * f * (self.K1 + 1) / (f + norm)
            scores[i] = total
        return scores

    def search(self, queries: list[str], query_vectors: Optional[list] = None, k: int = 20,
               min_bm25: Optional[float] = None, min_cosine: Optional[float] = None) -> SearchResult:
        if not self.sections or not [q for q in queries if q and q.strip()]:
            return SearchResult()
        min_bm25 = config.RETRIEVAL_MIN_BM25 if min_bm25 is None else min_bm25
        min_cosine = config.RETRIEVAL_MIN_COSINE if min_cosine is None else min_cosine

        rankings = []
        best_bm25 = [0.0] * len(self.sections)
        for query in queries:
            scores = self.bm25(query)
            for i, v in enumerate(scores):
                best_bm25[i] = max(best_bm25[i], v)
            order = [i for i in sorted(range(len(scores)), key=lambda i: -scores[i]) if scores[i] > 0]
            rankings.append(order)

        best_cos: list = [None] * len(self.sections)
        for vector in query_vectors or []:
            sims = {}
            for i, s in enumerate(self.sections):
                if s.embedding and len(s.embedding) == len(vector):
                    sims[i] = cosine(vector, s.embedding)
                    best_cos[i] = max(best_cos[i] if best_cos[i] is not None else -1.0, sims[i])
            rankings.append(sorted(sims, key=lambda i: -sims[i]))

        fused: dict = {}
        for order in rankings:
            for rank, i in enumerate(order, start=1):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank)
        top = sorted(fused, key=lambda i: -fused[i])[:k]
        hits = [Hit(self.sections[i], fused[i], best_bm25[i], best_cos[i]) for i in top]
        good = any(h.bm25 >= min_bm25 or (h.cosine is not None and h.cosine >= min_cosine) for h in hits)
        return SearchResult(hits, no_good_match=not good)


# ---------- the shared, lazily loaded index ----------
_lock = threading.Lock()
_index: Optional[Index] = None
_loaded_at = 0.0
# Reload now and then, so laws loaded by the separate ingest command show up without a restart
INDEX_MAX_AGE_SECONDS = 600


def load_sections_from_db() -> list:
    """Reads law_sections (with their Act names) from the database."""
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import LawAct, LawSection

    with SessionLocal() as db:
        rows = db.execute(
            select(LawSection, LawAct).join(LawAct, LawSection.act_id == LawAct.id).order_by(LawSection.id)
        ).all()
        return [
            Section(
                id=s.id, act_id=a.id, act_code=a.code, act_name=a.short_name, section_no=s.section_no,
                heading=s.heading or "", text=s.text or "", parent_no=s.parent_no, embedding=s.embedding or None,
            )
            for s, a in rows
            if not (s.needs_review and s.source_method == "llm")  # unreviewed model-recovered text is never cited
        ]


def get_index() -> Index:
    global _index, _loaded_at
    with _lock:
        if _index is None or time.monotonic() - _loaded_at > INDEX_MAX_AGE_SECONDS:
            fresh = Index(load_sections_from_db())
            if not fresh.sections:
                return fresh  # nothing loaded yet: do not remember an empty index
            _index, _loaded_at = fresh, time.monotonic()
        return _index


def invalidate() -> None:
    global _index
    with _lock:
        _index = None


def search(queries: list[str], k: int = 20, index: Optional[Index] = None) -> SearchResult:
    """The search used by the app. Falls back to keywords only if embeddings cannot be made."""
    from app.services import llm  # imported here: llm needs settings, this module should stay light

    index = index or get_index()
    vectors = None
    if any(s.embedding for s in index.sections):
        try:
            vectors = llm.embed_texts([q for q in queries if q.strip()]) or None
        except Exception:  # embeddings are a bonus: keyword search still works
            vectors = None
    return index.search(queries, vectors, k=k)
