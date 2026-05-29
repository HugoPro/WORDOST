"""Token-level mutation patterns: casing, leet, reversal, decoration."""

from __future__ import annotations

from typing import Iterable, Iterator, List, Set

from .config import LEET_MAP


def normalize(token: str) -> str:
    return token.strip().lower()


def casing_variants(token: str) -> Iterator[str]:
    """Yield common case variants of a base token."""
    if not token:
        return
    seen: Set[str] = set()
    for variant in (token.lower(), token.upper(), token.capitalize(), token.title()):
        if variant and variant not in seen:
            seen.add(variant)
            yield variant


def leet_variants(token: str) -> Iterator[str]:
    """Yield leetspeak variants. Two flavors: full-replace, and a vowels-only pass."""
    if not token:
        return
    full = "".join(LEET_MAP.get(c, c) for c in token.lower())
    if full != token:
        yield full
    vowels = "".join(LEET_MAP[c] if c in "aeio" and c in LEET_MAP else c for c in token.lower())
    if vowels != token and vowels != full:
        yield vowels


def reverse_token(token: str) -> str:
    return token[::-1]


def expand_base_tokens(tokens: Iterable[str], *, leet: bool, reverse: bool) -> List[str]:
    """Apply casing (+ optional leet, + optional reverse) to each token, dedup, preserve order."""
    out: List[str] = []
    seen: Set[str] = set()

    def push(value: str) -> None:
        if value and value not in seen:
            seen.add(value)
            out.append(value)

    for raw in tokens:
        token = normalize(raw)
        if not token:
            continue
        for variant in casing_variants(token):
            push(variant)
            if leet:
                for lv in leet_variants(variant):
                    push(lv)
        if reverse:
            push(reverse_token(token))
            if leet:
                for lv in leet_variants(reverse_token(token)):
                    push(lv)
    return out


def decorate(base: str, decorations: Iterable[str]) -> Iterator[str]:
    """Yield base + each decoration (suffix)."""
    for dec in decorations:
        if dec:
            yield base + dec


def sandwich(base: str, decorations: Iterable[str]) -> Iterator[str]:
    """Yield dec + base + dec for each decoration. Useful for `!password!`."""
    for dec in decorations:
        if dec:
            yield dec + base + dec
