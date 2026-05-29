"""OSINT enrichment stub.

LEGAL & ETHICAL NOTICE
----------------------
OSINT enrichment must only be used against targets you have written
authorization to assess. This module ships as a deliberate stub:
it surfaces a confirmation gate and a few harmless local helpers,
but does NOT call out to social networks, breach databases, or any
third-party API by default. Wire your own integrations (sherlock,
holehe, HIBP, etc.) explicitly per engagement.

For supervised lab work / TP: keep using local profile data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class OsintHints:
    """Container for derived hints. Always populated locally, never via remote calls in this stub."""
    candidate_usernames: List[str]
    candidate_keywords: List[str]


def derive_local_hints(name: str, surname: str = "", nickname: str = "") -> OsintHints:
    """Derive plausible usernames + keywords from already-known identity fields.

    Strictly local string manipulation — no network calls. Useful to pre-fill
    keyword fields the operator can then refine by hand.
    """
    name = (name or "").strip().lower()
    surname = (surname or "").strip().lower()
    nickname = (nickname or "").strip().lower()

    usernames: List[str] = []
    if name and surname:
        usernames += [
            f"{name}.{surname}",
            f"{name}_{surname}",
            f"{name}{surname}",
            f"{name[0]}{surname}",
            f"{name}{surname[0]}",
            f"{surname}.{name}",
        ]
    if nickname:
        usernames.append(nickname)
    if name and not surname:
        usernames.append(name)

    keywords: List[str] = []
    if name:
        keywords.append(name)
    if surname:
        keywords.append(surname)
    if nickname:
        keywords.append(nickname)

    return OsintHints(
        candidate_usernames=_dedupe(usernames),
        candidate_keywords=_dedupe(keywords),
    )


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for it in items:
        if it and it not in seen:
            seen.add(it)
            out.append(it)
    return out
