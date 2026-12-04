"""The lawyer directory: search, sorting and the labels shown to the user.

This module is plain Python (no web or database code) so it can be tested alone. A "lawyer" here is any object with the
attributes of the `Lawyer` table.

Honesty rules for this feature:
  * the directory only ever shows what was put into it (see ingest/lawyers.py); nothing is looked up or invented
  * `verified` is true only when a person has checked the entry; the website says so for everything else
  * a map position is shown only when the entry has real coordinates; `coords_exact` says whether it is the office
    itself or only the city centre
  * nothing is guessed about a person (for example gender from a name)
"""
import re
from functools import lru_cache
from typing import Optional

import yaml

from app.services.catalog import DATA_DIR, pick


@lru_cache(maxsize=None)
def _options() -> dict:
    with open(f"{DATA_DIR}/lawyer_options.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


@lru_cache(maxsize=None)
def _legal_aid() -> list:
    with open(f"{DATA_DIR}/legal_aid.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)["items"]


def specialty_keys() -> list[str]:
    return [s["key"] for s in _options()["specialties"]]


def specialty_options(language: str) -> list[dict]:
    return [{"key": s["key"], "label": pick(s["label"], language)} for s in _options()["specialties"]]


def language_label(name: str, language: str) -> str:
    entry = _options()["languages"].get(name)
    return pick(entry, language) if entry else name


def legal_aid(language: str) -> list[dict]:
    return [
        {
            "id": item["id"], "kind": item["kind"], "name": pick(item["name"], language),
            "description": pick(item["description"], language), "phone": item.get("phone"),
            "website": item.get("website"), "verified": bool(item.get("verified")),
        }
        for item in _legal_aid()
    ]


def _norm(text) -> str:
    return " ".join(str(text or "").lower().split())


def is_demo(lawyer) -> bool:
    return str(getattr(lawyer, "source", "") or "").lower().startswith("demo")


def matches(lawyer, specialty: Optional[str] = None, city: Optional[str] = None, min_experience: Optional[int] = None,
            language: Optional[str] = None, q: Optional[str] = None) -> bool:
    if specialty and specialty not in (lawyer.specialties or []):
        return False
    if city and _norm(lawyer.city) != _norm(city):
        return False
    if min_experience is not None and (lawyer.years_experience or 0) < min_experience:
        return False
    if language and _norm(language) not in [_norm(x) for x in (lawyer.languages or [])]:
        return False
    if q:
        haystack = _norm(" ".join([
            lawyer.name or "", lawyer.city or "", getattr(lawyer, "state", "") or "", getattr(lawyer, "address", "") or "",
            getattr(lawyer, "bio", "") or "", " ".join(lawyer.specialties or []),
        ]))
        # every word the person typed must appear somewhere (one-letter words are ignored: they match everything)
        if not all(word in haystack for word in _norm(q).split() if len(word) > 1):
            return False
    return True


def sort_key(lawyer):
    """Checked entries first, then the most experienced, then by name."""
    return (not lawyer.verified, -(lawyer.years_experience or 0), _norm(lawyer.name))


def search(lawyers, *, specialty=None, city=None, min_experience=None, language=None, q=None,
           limit: int = 12, offset: int = 0) -> tuple[int, list]:
    found = sorted((l for l in lawyers if l.active and matches(l, specialty, city, min_experience, language, q)), key=sort_key)
    return len(found), found[offset: offset + limit]


def cities(lawyers) -> list[str]:
    return sorted({l.city.strip() for l in lawyers if l.active and l.city and l.city.strip()}, key=str.lower)


def languages_in_use(lawyers, language: str) -> list[dict]:
    names = sorted({x for l in lawyers if l.active for x in (l.languages or [])}, key=str.lower)
    return [{"key": n, "label": language_label(n, language)} for n in names]


def serialize(lawyer, language: str) -> dict:
    labels = {s["key"]: s["label"] for s in specialty_options(language)}
    return {
        "id": lawyer.id, "name": lawyer.name,
        "specialties": [{"key": k, "label": labels[k]} for k in (lawyer.specialties or []) if k in labels],
        "city": lawyer.city, "state": lawyer.state, "years_experience": lawyer.years_experience,
        "languages": [language_label(x, language) for x in (lawyer.languages or [])],
        "phone": lawyer.phone, "email": lawyer.email, "website": lawyer.website, "address": lawyer.address,
        "bio": lawyer.bio, "lat": lawyer.lat, "lon": lawyer.lon, "coords_exact": bool(lawyer.coords_exact),
        "bar_council_no": lawyer.bar_council_no, "verified": bool(lawyer.verified), "is_demo": is_demo(lawyer),
    }


# ---------- checking rows that people type into a spreadsheet (used by ingest/lawyers.py) ----------
_EMAIL = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


class RowProblem(ValueError):
    """One row of the lawyer file cannot be used."""


def _split(value) -> list[str]:
    return [p.strip() for p in re.split(r"[;|]", str(value or "")) if p.strip()]


def _number(value, low, high, name):
    if value is None or str(value).strip() == "":
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        raise RowProblem(f"{name} must be a number")
    if not low <= number <= high:
        raise RowProblem(f"{name} must be between {low} and {high}")
    return number


def clean_row(raw: dict) -> dict:
    """Turns one spreadsheet row into the fields of the Lawyer table, or raises RowProblem saying what is wrong."""
    get = lambda k: (str(raw.get(k) or "").strip())  # noqa: E731
    name, city = get("name"), get("city")
    if len(name) < 3:
        raise RowProblem("name is missing")
    if not city:
        raise RowProblem("city is missing")
    keys = _split(raw.get("specialties"))
    unknown = [k for k in keys if k not in specialty_keys()]
    if not keys or unknown:
        raise RowProblem(f"specialties must be keys from lawyer_options.yaml (problem: {', '.join(unknown) or 'none given'})")
    email = get("email")
    if email and not _EMAIL.match(email):
        raise RowProblem("email is not valid")
    website = get("website")
    if website and not re.match(r"^https?://", website, re.I):
        raise RowProblem("website must start with http:// or https://")
    lat, lon = _number(raw.get("lat"), -90, 90, "lat"), _number(raw.get("lon"), -180, 180, "lon")
    if (lat is None) != (lon is None):
        raise RowProblem("give both lat and lon, or neither")
    years = _number(raw.get("years_experience"), 0, 80, "years_experience")
    return {
        "name": name[:150], "specialties": keys, "city": city[:80], "state": get("state")[:80] or None,
        "years_experience": int(years) if years is not None else None, "languages": _split(raw.get("languages")),
        "phone": get("phone")[:30] or None, "email": email[:150] or None, "website": website[:300] or None,
        "address": get("address")[:300] or None, "bio": get("bio")[:800] or None, "lat": lat, "lon": lon,
        "coords_exact": get("coords_exact").lower() in ("1", "true", "yes", "y"),
        "bar_council_no": get("bar_council_no")[:60] or None, "source": get("source")[:200] or "unknown",
        "verified": get("verified").lower() in ("1", "true", "yes", "y"),
    }
