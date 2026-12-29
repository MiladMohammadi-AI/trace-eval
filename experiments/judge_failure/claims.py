"""Does a judge's explanation say that the answer cites a source?"""

from __future__ import annotations

import re

# Checked by hand for the recorded judge only. Other judges use other words, so it is not applied to them.
CLAIM = re.compile(r"\bcit(?:es|ing|ed)\b|with the source ID")
DENIAL = re.compile(r"(?:without|not|no) cit|does not (?:include|contain|provide)[^.]*(?:source|ID|citation)", re.I)


def claims_citation(explanation: str) -> bool:
    return bool(CLAIM.search(explanation)) and not DENIAL.search(explanation)
