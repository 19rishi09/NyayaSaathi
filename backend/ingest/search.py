"""Quick sanity check: search the loaded sections with plain keyword scoring (BM25), no AI involved.

    python -m ingest.search "price above maximum retail price"
    python -m ingest.search "how long to reply" --act rti2005 --top 8

If the section you expect is not near the top, the data (or your wording) needs a look.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from ingest.textutil import safe_console, tokenize


@dataclass
class Hit:
    code: str
    section_no: str
    heading: str
    score: float
    text: str


def rank(rows: list[tuple[str, str, str, str]], query: str, top: int = 5) -> list[Hit]:
    """rows are (act code, section number, heading, text)."""
    from rank_bm25 import BM25Okapi

    q = tokenize(query)
    if not rows or not q:
        return []
    corpus = [tokenize(f"{heading} {heading} {text}") for _, _, heading, text in rows]
    scores = BM25Okapi(corpus).get_scores(q)
    order = sorted(range(len(rows)), key=lambda i: scores[i], reverse=True)
    return [Hit(rows[i][0], rows[i][1], rows[i][2], float(scores[i]), rows[i][3]) for i in order[:top] if scores[i] > 0]


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m ingest.search", description=__doc__.split("\n\n")[0])
    parser.add_argument("query")
    parser.add_argument("--act", help="only this Act code, e.g. cpa2019")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--no-definitions", action="store_true", help="leave out the per-term definition rows")
    args = parser.parse_args(argv)

    from sqlalchemy import select

    from ingest.load import open_database
    from app.models import LawAct, LawSection

    Session = open_database()
    with Session() as session:
        stmt = select(LawAct.code, LawSection.section_no, LawSection.heading, LawSection.text, LawSection.parent_no).join(
            LawAct, LawAct.id == LawSection.act_id
        )
        if args.act:
            stmt = stmt.where(LawAct.code == args.act)
        rows = [(c, n, h, t) for c, n, h, t, parent in session.execute(stmt) if not (args.no_definitions and parent)]
    if not rows:
        print("No sections in the database yet. Load an Act first:  python -m ingest.run --act cpa2019")
        return 1
    hits = rank(rows, args.query, args.top)
    if not hits:
        print("No section contains those words.")
        return 0
    for i, h in enumerate(hits, 1):
        snippet = " ".join(h.text.split())[:220]
        print(f"{i}. [{h.code}] section {h.section_no}: {h.heading}   (score {h.score:.2f})\n   {snippet}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
