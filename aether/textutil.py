"""Small, dependency-free text helpers shared by retrieval, validation and judging."""
from __future__ import annotations

import re
import unicodedata

STOPWORDS = frozenset("""
a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have
having he her here hers him his how i if in into is it its itself just me more most my no nor not
now of off on once only or other our out over own same she should so some such than that the their
them then there these they this those through to too under until up very was we were what when where
which while who whom why will with would you your yours also per may must shall any each every one
""".split())

_WS = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z0-9]+(?:[-./][a-z0-9]+)*")
_NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    return _WS.sub(" ", text).strip().lower()


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(normalize(text))


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOPWORDS and len(t) > 1]


def numbers(text: str) -> set[str]:
    """Numbers normalised so '25,000' == '25000' and '18.0' == '18'."""
    out = set()
    for n in _NUM.findall(normalize(text)):
        n = n.replace(",", "")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        out.add(n)
    return out


def contains_span(haystack: str, needle: str) -> bool:
    """Whitespace/case/quote-insensitive verbatim containment."""
    n = normalize(needle).strip(" .")
    return bool(n) and n in normalize(haystack)


def token_recall(reference: str, candidate: str) -> float:
    ref = set(content_tokens(reference))
    if not ref:
        return 1.0
    cand = set(content_tokens(candidate))
    return len(ref & cand) / len(ref)


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])|\n+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 2]
