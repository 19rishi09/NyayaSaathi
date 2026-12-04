"""Small, careful parsers for amounts and dates that come from users, photos and the AI."""
import re
from datetime import date, datetime
from typing import Any, Optional

# Devanagari digits -> ASCII digits
_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\.\d+")


def parse_amount(value: Any) -> Optional[float]:
    """'₹1,299.50', 'Rs. 40/-', 40, '४०' -> a non-negative number, otherwise None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if number == number and 0 <= number < 1e12 else None
    text = str(value).translate(_DIGITS)
    match = _NUMBER.search(text)
    if not match:
        return None
    try:
        number = float(match.group(0).replace(",", ""))
    except ValueError:
        return None
    return number if 0 <= number < 1e12 else None


_DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%d %b %Y", "%d %B %Y", "%d %b, %Y", "%d %B, %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
)


def parse_date(value: Any) -> Optional[str]:
    """Returns 'YYYY-MM-DD' for the common ways dates are written in India, otherwise None.
    Day first (12/11/2026 is 12 November), as people write it here."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).translate(_DIGITS).strip()
    if not text:
        return None
    text = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", text, flags=re.I)  # 12th Nov 2026
    # drop a time part such as '12/11/2026 14:30'
    text = re.split(r"\s+\d{1,2}:\d{2}", text)[0].strip()
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        if 1950 <= parsed.year <= 2100:
            return parsed.isoformat()
    return None


def clean_text(value: Any, limit: int = 500) -> str:
    """A single trimmed string, never None, cut to a safe length."""
    if value is None:
        return ""
    return " ".join(str(value).split())[:limit]


def format_money(value: float) -> str:
    return f"₹{value:,.2f}".replace(".00", "")
