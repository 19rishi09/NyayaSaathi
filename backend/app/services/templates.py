"""Document templates (app/templates_library/*.yaml): which fields a document needs, and how the
final text is put together. The AI never writes a whole document: it writes only the facts
narrative and the relief. Everything else (the fixed wording, the grounds, the annexure list)
comes from code, so nothing legal is invented."""
import os
import re
from functools import lru_cache
from typing import Any, Optional

import yaml

from app.services.catalog import pick
from app.services.parsing import format_money, parse_amount, parse_date

LIB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates_library")
PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


@lru_cache(maxsize=None)
def _all() -> dict:
    found = {}
    for name in sorted(os.listdir(LIB_DIR)):
        if name.endswith(".yaml"):
            with open(os.path.join(LIB_DIR, name), encoding="utf-8") as handle:
                tpl = yaml.safe_load(handle)
            found[tpl["id"]] = tpl
    return found


def get_template(template_id: str) -> Optional[dict]:
    return _all().get(template_id)


def template_for_draft_type(draft_type: str) -> Optional[dict]:
    for tpl in _all().values():
        if tpl["draft_type"] == draft_type:
            return tpl
    return None


def public_template(tpl: dict, language: str) -> dict:
    """The Template shape of the API contract, in one language."""
    return {
        "id": tpl["id"],
        "title": pick(tpl["title"], language),
        "draft_type": tpl["draft_type"],
        "description": pick(tpl["description"], language),
        "required_fields": [
            {
                "key": f["key"],
                "label": pick(f["label"], language),
                "type": f.get("type", "text"),
                "help": pick(f.get("help", ""), language) or "",
            }
            for f in tpl["required_fields"]
        ],
    }


def list_templates(language: str) -> list[dict]:
    return [public_template(t, language) for t in _all().values()]


def _lookup(context: dict, path: str) -> Any:
    node: Any = context
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _format(field_type: str, value: Any) -> str:
    """Values are shown to the reader of the document, so tidy amounts and dates."""
    if value is None or value == "":
        return ""
    if field_type == "number":
        number = parse_amount(value)
        return format_money(number) if number is not None else str(value).strip()
    if field_type == "date":
        iso = parse_date(value)
        if iso:
            y, m, d = iso.split("-")
            return f"{d}/{m}/{y}"
    return str(value).strip()


def resolve_values(
    tpl: dict, context: dict, overrides: Optional[dict[str, str]] = None
) -> tuple[dict[str, str], list[str]]:
    """Finds a value for every required field: what the user typed now beats what the case
    already knows, which beats the account name. Returns (values, keys that are still empty)."""
    overrides = overrides or {}
    values: dict[str, str] = {}
    missing: list[str] = []
    for field in tpl["required_fields"]:
        key = field["key"]
        raw = overrides.get(key)
        if raw is None or str(raw).strip() == "":
            raw = _lookup(context, field["from_facts"]) if field.get("from_facts") else None
        if (raw is None or str(raw).strip() == "") and field.get("use_account_name"):
            raw = _lookup(context, "user.name")
        text = _format(field.get("type", "text"), raw)
        values[key] = text
        if not text:
            missing.append(key)
    return values, missing


def render(tpl: dict, language: str, values: dict[str, str], extras: dict[str, str]) -> tuple[str, list[str]]:
    """Fills {{placeholders}}. A value that is still empty stays visible as [__key__], so the
    person can see and fix it in the editor. Returns (text, keys left empty)."""
    body = pick(tpl["body"], language)
    left: list[str] = []
    merged = {**extras, **values}

    def fill(match: re.Match) -> str:
        key = match.group(1)
        value = (merged.get(key) or "").strip()
        if value:
            return value
        if key not in left:
            left.append(key)
        return f"[__{key}__]"

    return PLACEHOLDER.sub(fill, body).strip() + "\n", left
