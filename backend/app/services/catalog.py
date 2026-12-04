"""Loads the YAML files in app/config_data (categories, forums, filing guides).
They are plain data, read once and cached. See each file's header for how to edit it."""
import os
from functools import lru_cache
from typing import Any, Optional

import yaml

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config_data")


def pick(value: Any, language: str) -> Any:
    """{'en': ..., 'hi': ...} -> the text in the user's language (English if missing)."""
    if isinstance(value, dict):
        return value.get(language) or value.get("en")
    return value


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def categories() -> dict:
    return _load("categories.yaml")["categories"]


def category_keys() -> list[str]:
    return list(categories().keys())


def get_category(key: Optional[str]) -> dict:
    cats = categories()
    return cats.get(key or "") or cats["other"]


def fact_question_text(path: str, language: str) -> str:
    entry = _load("categories.yaml").get("fact_questions", {}).get(path)
    return pick(entry, language) or path


def get_forum(key: Optional[str]) -> Optional[dict]:
    return _load("forum_rules.yaml")["forums"].get(key) if key else None


def get_guide(key: Optional[str]) -> Optional[dict]:
    return _load("filing_guides.yaml")["guides"].get(key) if key else None
