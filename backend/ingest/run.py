"""Command-line runner for the law-data pipeline.

    python -m ingest.run --status                    what is downloaded and loaded
    python -m ingest.run --act cpa2019 --dry-run     read, check and write a report; touch no database
    python -m ingest.run --act cpa2019               ...and load it if the check passes
    python -m ingest.run --act cpa2019 --embed       ...and compute the vectors for search
    python -m ingest.run --all --tier 1              every Tier 1 document whose PDF is present

Exit codes: 0 fine, 1 a document failed validation (more than 2% mismatch), 2 the PDF is missing (single --act),
3 something else went wrong (for example an unreadable PDF).
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ingest.extract import extract_pdf
from ingest.sectionize import sectionize_text
from ingest.sources import REPORT_DIR, SOURCES_FILE, Source, SourcesError, get_source, load_sources
from ingest.textutil import safe_console
from ingest.validate import MAX_MISMATCH_PCT, Report, validate, write_report


@dataclass
class Options:
    dry_run: bool = False
    embed: bool = False
    embed_limit: Optional[int] = None
    llm_fallback: bool = False
    force: bool = False
    debug_dump: bool = False
    prune: bool = True
    seed: Optional[int] = None
    report_dir: Path = REPORT_DIR


@dataclass
class Outcome:
    code: str
    status: str  # loaded | validated | failed | skipped | error
    report: Optional[Report] = None
    detail: str = ""
    stats: dict = field(default_factory=dict)


def missing_pdf_message(source: Source) -> str:
    where = source.download_page or "the official government website"
    return (
        f"{source.code}: PDF not found: {source.pdf_path}\n"
        f"  Download the official English text of \"{source.full_name}\" from {where}\n"
        f"  (search for the title and choose the text PDF, not a scan), save it as\n"
        f"  backend/ingest/pdfs/{source.pdf}, note the address and date in sources.yaml, then run this again."
    )


def process_source(
    source: Source,
    opts: Options,
    say: Callable[[str], None] = print,
    *,
    session_factory=None,
    embedder=None,
    llm_client=None,
) -> Outcome:
    if not source.pdf_path.exists():
        say(missing_pdf_message(source))
        return Outcome(source.code, "skipped", detail="PDF missing")

    say(f"{source.code}: reading {source.pdf}")
    try:
        text = extract_pdf(source.pdf_path, source.strip_patterns)
    except ValueError as exc:
        say(f"{source.code}: {exc}")
        return Outcome(source.code, "error", detail=str(exc))
    except Exception as exc:  # noqa: BLE001  (a damaged PDF)
        say(f"{source.code}: could not read the PDF ({exc}). Try downloading it again.")
        return Outcome(source.code, "error", detail=str(exc))

    if opts.debug_dump:
        opts.report_dir.mkdir(parents=True, exist_ok=True)
        dump = opts.report_dir / f"{source.code}.cleaned.txt"
        dump.write_text(text, encoding="utf-8")
        say(f"{source.code}: cleaned text written to {dump}")

    result = sectionize_text(text, source.index_markers or None)

    if opts.llm_fallback and result.has_index and result.missing:
        from ingest.llm_fallback import GeminiClient, LlmError, recover_sections

        try:
            outcome = recover_sections(result, llm_client or GeminiClient())
            for number in outcome.recovered:
                say(f"{source.code}: section {number} recovered with the language model (marked NEEDS REVIEW)")
            for number, why in outcome.rejected.items():
                say(f"{source.code}: section {number} NOT recovered: {why}")
        except LlmError as exc:
            say(f"{source.code}: language model fallback skipped: {exc}")

    report = validate(
        source.code,
        result,
        full_name=source.full_name,
        require_index=source.require_index,
        seed=opts.seed,
        as_on=source.as_on,
        source_url=source.source_url,
    )
    path = write_report(report, opts.report_dir)
    say(report.summary_line())
    say(f"{source.code}: report written to {path}")

    if not report.passed:
        for reason in report.reasons:
            say(f"{source.code}: {reason}")
        if not opts.force:
            say(f"{source.code}: NOT loaded. Read the report, fix the cause, run again (or --force to load anyway).")
            return Outcome(source.code, "failed", report)
        say(f"{source.code}: --force given: loading despite the failed check.")

    if opts.dry_run:
        say(f"{source.code}: dry run, nothing written to the database.")
        return Outcome(source.code, "validated", report)

    from ingest.load import embed_pending, load_act, open_database

    try:
        Session = session_factory or open_database()
        with Session() as session:
            stats = load_act(session, source, result.sections, prune=opts.prune)
            say(f"{source.code}: database: {stats.line()}")
            if source.code != "demo":
                # Real law is now in the database: the DEMO placeholder text must not sit beside it,
                # where a real answer could cite it.
                from ingest.seed_demo import remove as remove_demo_law

                if remove_demo_law(session):
                    say(f"{source.code}: removed the DEMO placeholder law (it is not real law)")
            embedded = 0
            if opts.embed:
                from ingest.embeddings import cache_for, get_embedder

                emb = embedder or get_embedder()
                embedded = embed_pending(
                    session,
                    source.code,
                    emb,
                    cache_for(emb.model),
                    limit=opts.embed_limit,
                    on_progress=lambda done, total: say(f"{source.code}: embedded {done} of {total}"),
                )
                say(f"{source.code}: {embedded} sections embedded")
    except Exception as exc:  # noqa: BLE001
        say(f"{source.code}: database step failed: {exc}")
        return Outcome(source.code, "error", report, detail=str(exc))
    return Outcome(source.code, "loaded", report, stats={"embedded": embedded, **stats.__dict__})


def print_status(sources: list[Source], say: Callable[[str], None] = print) -> int:
    counts: dict[str, tuple[int, int, int, int]] = {}
    db_note = ""
    try:
        from sqlalchemy import func, select

        from ingest.load import open_database
        from app.models import LawAct, LawSection

        Session = open_database()
        with Session() as session:
            for code, top, defs, emb, review in session.execute(
                select(
                    LawAct.code,
                    func.count(LawSection.id).filter(LawSection.parent_no.is_(None)),
                    func.count(LawSection.id).filter(LawSection.parent_no.is_not(None)),
                    func.count(LawSection.id).filter(LawSection.embedding.is_not(None)),
                    func.count(LawSection.id).filter(LawSection.needs_review.is_(True)),
                )
                .join(LawSection, LawSection.act_id == LawAct.id, isouter=True)
                .group_by(LawAct.code)
            ):
                counts[code] = (top, defs, emb, review)
    except Exception as exc:  # noqa: BLE001
        db_note = f"(database not reachable: {str(exc).splitlines()[0][:90]})"

    say(f"{'code':10} {'tier':4} {'PDF':8} {'in database':44}")
    for s in sources:
        pdf = "found" if s.pdf_path.exists() else "MISSING"
        if db_note:
            loaded = "unknown"
        elif s.code in counts:
            top, defs, emb, review = counts[s.code]
            loaded = f"{top} sections + {defs} definitions, {emb} embedded, {review} to review"
        else:
            loaded = "not loaded"
        say(f"{s.code:10} {s.tier:<4} {pdf:8} {loaded}")
    if db_note:
        say(db_note)
    missing = [s for s in sources if not s.pdf_path.exists()]
    if missing:
        say("")
        say(f"{len(missing)} PDF(s) still to download. Run  python -m ingest.run --act <code>  for the instructions.")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m ingest.run", description=__doc__.split("\n\n")[0])
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--act", nargs="+", metavar="CODE", help="one or more Act codes, e.g. cpa2019")
    which.add_argument("--all", action="store_true", help="every document in sources.yaml whose PDF is present")
    which.add_argument("--status", action="store_true", help="show what is downloaded and loaded")
    parser.add_argument("--tier", type=int, help="with --all: only this tier (1 or 2)")
    parser.add_argument("--dry-run", action="store_true", help="read, check, write the report; do not touch the database")
    parser.add_argument("--embed", action="store_true", help="after loading, compute vectors (needs .env settings)")
    parser.add_argument("--embed-limit", type=int, metavar="N", help="embed only N sections (to test your API key)")
    parser.add_argument("--llm-fallback", action="store_true", help="try a language model for missing sections (copy-only)")
    parser.add_argument("--force", action="store_true", help="load even if the check failed (not recommended)")
    parser.add_argument("--debug-dump", action="store_true", help="also write the cleaned text to ingest/reports/")
    parser.add_argument("--keep-extra", action="store_true", help="do not delete sections that are no longer found")
    parser.add_argument("--seed", type=int, help="seed for the random spot-check sample")
    parser.add_argument("--sources", type=Path, default=SOURCES_FILE, help="another sources file")
    args = parser.parse_args(argv)

    try:
        sources = load_sources(args.sources)
        if args.status:
            return print_status(sources)
        if args.act:
            chosen = [get_source(code, args.sources) for code in args.act]
        elif args.all:
            chosen = [s for s in sources if args.tier is None or s.tier == args.tier]
        else:
            parser.print_help()
            return 0
    except SourcesError as exc:
        print(f"Problem with sources.yaml: {exc}")
        return 3

    opts = Options(
        dry_run=args.dry_run,
        embed=args.embed,
        embed_limit=args.embed_limit,
        llm_fallback=args.llm_fallback,
        force=args.force,
        debug_dump=args.debug_dump,
        prune=not args.keep_extra,
        seed=args.seed,
        report_dir=REPORT_DIR,  # read here, not at import time, so tests can point it elsewhere
    )
    if args.embed and args.dry_run:
        print("Note: --embed does nothing with --dry-run.")

    outcomes: list[Outcome] = []
    for source in chosen:
        if args.all and not source.pdf_path.exists():
            print(f"{source.code}: skipped, PDF not downloaded yet")
            outcomes.append(Outcome(source.code, "skipped"))
            continue
        outcomes.append(process_source(source, opts))
        print()

    print("Summary")
    for o in outcomes:
        print(f"  {o.code:10} {o.status}")
    if any(o.status == "error" for o in outcomes):
        return 3
    if any(o.status == "failed" for o in outcomes):
        return 1
    if args.act and any(o.status == "skipped" for o in outcomes):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
