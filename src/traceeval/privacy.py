"""Redaction applied before export and again at ingestion.

Pattern matching reduces accidental leaks. It cannot recognise every secret or
every kind of personal data; see docs/privacy-security.md.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from traceeval import semconv

REDACTED = "[REDACTED]"

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
        REDACTED,
    ),
    (re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"), REDACTED),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}"), REDACTED),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), REDACTED),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), REDACTED),
    (re.compile(r"\bAIza[A-Za-z0-9_-]{30,}"), REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), REDACTED),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), rf"\1 {REDACTED}"),
    (re.compile(r"(?i)(://[^/\s:@]+:)[^/\s@]+@"), rf"\1{REDACTED}@"),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|secret|password|passwd)"
            r"([\"']?\s*[:=]\s*[\"']?)(?!\[REDACTED\])[^\s\"',;}&]{4,}"
        ),
        rf"\1\2{REDACTED}",
    ),
)
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SENSITIVE_KEY = re.compile(
    r"(?i)(?:^|[._-])(api[_-]?key|authorization|password|passwd|secret|cookie|credentials?|private[_-]?key"
    r"|access[_-]?token|auth[_-]?token|refresh[_-]?token)$"
)


@dataclass(frozen=True)
class PrivacyPolicy:
    """What may leave the process in span attributes."""

    capture_content: bool = False
    redact_emails: bool = True
    sensitive_fields: frozenset[str] = field(default_factory=frozenset)
    max_value_length: int = 4000

    def text(self, value: str) -> str:
        for pattern, replacement in _PATTERNS:
            value = pattern.sub(replacement, value)
        if self.redact_emails:
            value = _EMAIL.sub("[EMAIL]", value)
        if len(value) > self.max_value_length:
            value = value[: self.max_value_length] + "…[truncated]"
        return value

    def is_sensitive(self, key: str) -> bool:
        return bool(_SENSITIVE_KEY.search(key)) or key.lower() in {f.lower() for f in self.sensitive_fields}

    def value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, Mapping):
            return {
                str(k): REDACTED if self.is_sensitive(str(k)) else self.value(v)
                for k, v in value.items()
                if not _is_reasoning(str(k))
            }
        if isinstance(value, Sequence) and not isinstance(value, bytes | bytearray):
            return [self.value(v) for v in value]
        if isinstance(value, bytes | bytearray):
            return f"[{len(value)} bytes]"
        return value

    def attributes(self, attributes: Mapping[str, Any] | None) -> dict[str, Any]:
        """Return a redacted copy; content is dropped unless capture is enabled."""
        clean: dict[str, Any] = {}
        for key, value in (attributes or {}).items():
            if _is_reasoning(key) or (not self.capture_content and _is_content(key)):
                continue
            clean[key] = REDACTED if self.is_sensitive(key) else self.value(value)
        return clean


def _is_content(key: str) -> bool:
    if key in semconv.CONTENT_ATTRIBUTES:
        return True
    # Indexed attributes such as gen_ai.prompt.0.content from older libraries.
    return bool(re.match(r"gen_ai\.(prompt|completion)\.\d+\.", key))


def _is_reasoning(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in semconv.FORBIDDEN_MARKERS)
