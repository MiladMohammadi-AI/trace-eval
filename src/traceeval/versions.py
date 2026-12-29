"""Content-addressed versions and readable configuration diffs."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def content_hash(value: Any, length: int = 16) -> str:
    """Return a stable identifier derived only from content."""
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()[:length]


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping) and value:
        flat: dict[str, Any] = {}
        for key, child in value.items():
            flat.update(_flatten(child, f"{prefix}.{key}" if prefix else str(key)))
        return flat
    return {prefix: value}


def diff_configs(baseline: Mapping[str, Any], candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    """List changed leaves as ``{path, change, baseline, candidate}``."""
    left, right = _flatten(baseline), _flatten(candidate)
    changes: list[dict[str, Any]] = []
    for path in sorted(left.keys() | right.keys()):
        if path not in left:
            kind = "added"
        elif path not in right:
            kind = "removed"
        elif canonical_json(left[path]) != canonical_json(right[path]):
            kind = "changed"
        else:
            continue
        changes.append({"path": path, "change": kind, "baseline": left.get(path), "candidate": right.get(path)})
    return changes
