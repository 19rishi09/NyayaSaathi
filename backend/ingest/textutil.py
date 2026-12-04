"""Shared text helpers for the command-line tools."""
from __future__ import annotations

import re
import sys

STOPWORDS = set(
    "a an and any are as at be been by can could do does for from had has have if in into is it its may no not "
    "of on or shall should such that the their them then there these they this to under was were what when which "
    "who whom will with would you your".split()
)


def stem(token: str) -> str:
    """A very rough plural / verb ending remover so that 'prices' matches 'price'. Good enough for a sanity check."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith(("ing", "ed")):
        return token[:-3] if token.endswith("ing") else token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words if w not in STOPWORDS]


def safe_console() -> None:
    """Printing a law text with a rupee sign or a curly quote must never crash on a Windows console."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
