"""OPTIONAL last resort for sections the regular-expression path could not find (`--llm-fallback`).

The model is only allowed to COPY. Its answer is accepted only if the text it returns appears, word for word
(ignoring spacing), inside the document text we gave it. So it cannot invent or "improve" law. Every section
recovered this way is stored with source_method = "llm" and needs_review = true, and a human must check it.

The HTTP request shape for Gemini follows Google's public REST description and has NOT been run from the build
environment. Try it on one missing section first. Model name comes from LLM_MODEL in .env (no default: copy the
current name from Google's docs).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol

from ingest.http import HttpError, post_json
from ingest.sectionize import ParseResult, SectionRecord, reflow, split_definitions

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
MAX_BODY_CHARS = 700_000
MAX_CALLS = 20
MAX_SHARE_OF_BODY = 0.30  # an answer longer than this share of the document is not one section


class LlmError(RuntimeError):
    pass


class LlmClient(Protocol):
    def complete_json(self, prompt: str) -> str:
        """Returns the model's answer as JSON text."""


class GeminiClient:
    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None, post: Callable = post_json):
        model = model or os.getenv("LLM_MODEL", "").strip()
        api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        if not model:
            raise LlmError("LLM_MODEL is empty. Put a model name from Google's current docs in backend/.env.")
        if not api_key:
            raise LlmError("GEMINI_API_KEY is empty. Put your Google AI Studio key in backend/.env.")
        self.model = model if model.startswith("models/") else f"models/{model}"
        self._key = api_key
        self._post = post

    def complete_json(self, prompt: str) -> str:
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        try:
            data = self._post(f"{GEMINI_BASE}/{self.model}:generateContent", payload, {"x-goog-api-key": self._key})
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except HttpError as exc:
            raise LlmError(f"The language model service refused the request ({exc}).") from exc
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("The language model answered in an unexpected shape. Check the model name and docs.") from exc


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def build_prompt(number: str, heading: str, body: str) -> str:
    return (
        "You are helping to extract ONE section from the text of an Indian Act or Rules.\n"
        "Answer with JSON only, in this shape: {\"section_no\": \"...\", \"heading\": \"...\", \"text\": \"...\"}.\n"
        "Rules: copy the text of the section EXACTLY as it appears in the document below: same words, same order, "
        "nothing added, nothing corrected, nothing summarised. The text starts after the heading and ends before the "
        "next section. If the section is not in the document, answer {\"found\": false}.\n\n"
        f"Section number: {number}\n"
        f"Heading from the official index: {heading}\n\n"
        "--- DOCUMENT START ---\n"
        f"{body}\n"
        "--- DOCUMENT END ---\n"
    )


@dataclass
class Recovery:
    recovered: list[str] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)  # section number -> why


def recover_sections(
    result: ParseResult,
    client: LlmClient,
    *,
    max_calls: int = MAX_CALLS,
    max_body_chars: int = MAX_BODY_CHARS,
) -> Recovery:
    """Tries to fill result.missing using the model. Changes `result` in place."""
    outcome = Recovery()
    if not result.has_index or not result.missing:
        return outcome
    if len(result.body) > max_body_chars:
        raise LlmError(
            f"The document is {len(result.body):,} characters, over the limit of {max_body_chars:,}. "
            "Fix the pattern problem instead of sending it all to a model."
        )
    headings = {e.number: e.heading for e in result.expected}
    squashed_body = _squash(result.body)
    new_records: dict[str, SectionRecord] = {}

    for number in list(result.missing)[:max_calls]:
        heading = headings.get(number, "")
        try:
            answer = json.loads(client.complete_json(build_prompt(number, heading, result.body)))
        except (ValueError, TypeError):
            outcome.rejected[number] = "the model did not answer with valid JSON"
            continue
        if not isinstance(answer, dict) or answer.get("found") is False:
            outcome.rejected[number] = "the model said the section is not in the document"
            continue
        text = str(answer.get("text", "")).strip()
        squashed = _squash(text)
        if len(squashed) < 10:
            outcome.rejected[number] = "the answer was empty or far too short"
        elif squashed not in squashed_body:
            outcome.rejected[number] = "the text is not word for word in the document (possible invention)"
        elif len(squashed) > MAX_SHARE_OF_BODY * len(squashed_body):
            outcome.rejected[number] = "the answer is too long to be one section"
        else:
            record = SectionRecord(
                section_no=number,
                heading=heading,
                text=reflow(text),
                source_method="llm",
                needs_review=True,
            )
            new_records[number] = record
            outcome.recovered.append(number)

    if new_records:
        _insert_in_order(result, new_records)
        result.missing = [n for n in result.missing if n not in new_records]
    return outcome


def _insert_in_order(result: ParseResult, new_records: dict[str, SectionRecord]) -> None:
    """Rebuilds result.sections in the order of the official index, adding definition rows for recovered ones."""
    existing: dict[str, list[SectionRecord]] = {}
    current = ""
    for rec in result.sections:
        if rec.parent_no is None:
            current = rec.section_no
            existing[current] = [rec]
        else:
            existing[current].append(rec)
    for number, rec in new_records.items():
        existing[number] = [rec, *split_definitions(rec)]
    ordered: list[SectionRecord] = []
    placed: set[str] = set()
    for entry in result.expected:
        if entry.number in existing:
            ordered.extend(existing[entry.number])
            placed.add(entry.number)
    for number, group in existing.items():  # anything not in the index keeps its place at the end
        if number not in placed:
            ordered.extend(group)
    result.sections = ordered
