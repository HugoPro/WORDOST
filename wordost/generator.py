"""Wordlist generation engine. Two modes: `short` (focused) and `detailed` (aggressive)."""

from __future__ import annotations

from itertools import product
from typing import Iterable, Iterator, List, Set

from .config import (
    COMMON_DECORATIONS,
    COMMON_NUMERIC_SUFFIXES,
    KEYBOARD_WALKS,
    TOP_BASE_PASSWORDS,
)
from .patterns import expand_base_tokens, normalize
from .profile import GenerationOptions, Person, Profile, parse_birthdate


def _collect_base_tokens(profile: Profile) -> List[str]:
    """Pull every textual hint from the profile into a deduped, lowercase list."""
    raw: List[str] = []

    def push_person(p: Person) -> None:
        if p.name:
            raw.append(p.name)
        if p.nickname:
            raw.append(p.nickname)

    push_person(profile.target)
    push_person(profile.partner)
    for child in profile.children:
        push_person(child)

    if profile.surname:
        raw.append(profile.surname)
    if profile.company:
        raw.append(profile.company)

    raw.extend(profile.pets)
    raw.extend(profile.sports)
    raw.extend(profile.keywords)

    seen: Set[str] = set()
    out: List[str] = []
    for t in raw:
        n = normalize(t)
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _birth_tokens(profile: Profile) -> List[str]:
    """Numeric tokens derived from all known birthdates."""
    tokens: List[str] = []
    sources = [profile.target.birthdate, profile.partner.birthdate]
    sources += [c.birthdate for c in profile.children]
    for bd in sources:
        parts = parse_birthdate(bd)
        if not parts:
            continue
        tokens += [
            parts["yyyy"], parts["yy"],
            parts["dd"], parts["mm"],
            parts["dd"] + parts["mm"],
            parts["mm"] + parts["yy"],
            parts["dd"] + parts["mm"] + parts["yy"],
            parts["dd"] + parts["mm"] + parts["yyyy"],
        ]
    seen: Set[str] = set()
    out: List[str] = []
    for t in tokens:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _combine_two(left: Iterable[str], right: Iterable[str], separators: Iterable[str]) -> Iterator[str]:
    rights = list(right)
    seps = list(separators)
    for l, sep, r in product(left, seps, rights):
        yield l + sep + r


def _length_filter(items: Iterable[str], lo: int, hi: int) -> Iterator[str]:
    for s in items:
        if lo <= len(s) <= hi:
            yield s


def _dedupe_preserve(items: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for s in items:
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def generate(profile: Profile, options: GenerationOptions | None = None) -> List[str]:
    """Generate the full deduped, length-filtered wordlist for the profile."""
    opts = options or profile.options
    bases_raw = _collect_base_tokens(profile)
    bases = expand_base_tokens(bases_raw, leet=opts.leet, reverse=opts.reverse_words)
    birth_nums = _birth_tokens(profile)
    years = [str(y) for y in opts.years] if opts.years else []
    decorations = list(opts.special_chars)

    out: List[str] = []

    out.extend(bases)
    out.extend(birth_nums)

    if opts.add_top_bases:
        out.extend(TOP_BASE_PASSWORDS)
    if opts.add_keyboard_walks:
        out.extend(KEYBOARD_WALKS)

    seps_short = [""]
    seps_detailed = ["", "_", ".", "-"]
    seps = seps_detailed if opts.mode == "detailed" else seps_short

    if birth_nums:
        out.extend(_combine_two(bases, birth_nums, seps))
    if years:
        out.extend(_combine_two(bases, years, seps))

    if opts.add_numeric_suffixes:
        out.extend(_combine_two(bases, COMMON_NUMERIC_SUFFIXES, [""]))

    if decorations:
        out.extend(_combine_two(bases, decorations, [""]))
        if opts.add_numeric_suffixes:
            out.extend(b + n + d for b in bases for n in COMMON_NUMERIC_SUFFIXES for d in decorations)
        if years:
            out.extend(b + y + d for b in bases for y in years for d in decorations)

    if opts.add_decorations:
        out.extend(_combine_two(bases, COMMON_DECORATIONS, [""]))

    if opts.mode == "detailed":
        if len(bases) <= 40:
            out.extend(a + b for a in bases for b in bases if a != b)
            if years:
                out.extend(a + b + y for a in bases for b in bases if a != b for y in years)
        if birth_nums and decorations:
            out.extend(b + n + d for b in bases for n in birth_nums for d in decorations)
        if years and decorations:
            out.extend(d + b + y for b in bases for y in years for d in decorations)

    lo, hi = opts.length_min, opts.length_max
    filtered = _length_filter(out, lo, hi)
    return _dedupe_preserve(filtered)
