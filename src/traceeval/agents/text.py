"""Small lexical search used by retrieval and by the fixture model."""

from __future__ import annotations

import math
import re
from collections import Counter

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "in",
        "into",
        "is",
        "it",
        "its",
        "many",
        "may",
        "me",
        "must",
        "my",
        "of",
        "on",
        "or",
        "please",
        "should",
        "that",
        "the",
        "their",
        "then",
        "there",
        "they",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
        "get",
    ]
)


def tokens(text: str) -> list[str]:
    """Lowercase words without stop words and with simple plural and suffix stripping."""
    words = re.findall(r"[a-z0-9][a-z0-9:.@-]*[a-z0-9]|[a-z0-9]", text.lower())
    return [_stem(w) for w in words if w not in _STOP]


def _stem(word: str) -> str:
    if any(c.isdigit() for c in word):
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


class LexicalIndex:
    """TF-IDF cosine similarity over a small in-memory corpus."""

    def __init__(self, texts: list[str]) -> None:
        counts = [Counter(tokens(t)) for t in texts]
        frequency = Counter(term for c in counts for term in c)
        self._idf = {t: math.log((1 + len(texts)) / (1 + n)) + 1 for t, n in frequency.items()}
        self._vectors = [self._weigh(c) for c in counts]

    def _weigh(self, counts: Counter[str]) -> dict[str, float]:
        vector = {t: n * self._idf[t] for t, n in counts.items() if t in self._idf}
        norm = math.sqrt(sum(v * v for v in vector.values()))
        return {t: v / norm for t, v in vector.items()} if norm else {}

    def scores(self, query: str) -> list[float]:
        # Unknown query terms still count towards the norm, so off-topic queries score low.
        counts = Counter(tokens(query))
        top = max(self._idf.values(), default=1.0)
        weights = {t: n * self._idf.get(t, top) for t, n in counts.items()}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1.0
        return [sum(w / norm * vector.get(t, 0.0) for t, w in weights.items()) for vector in self._vectors]
