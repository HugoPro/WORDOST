"""Statistics & scoring for generated wordlists."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import List, Sequence


@dataclass
class WordlistStats:
    total: int
    length_min: int
    length_max: int
    length_avg: float
    length_distribution: Counter
    policy_compliant: int   # >=8 chars, has upper, lower, digit, special
    has_digit: int
    has_upper: int
    has_special: int
    sample_top: List[str]
    sample_random: List[str]


def _is_policy_compliant(s: str) -> bool:
    if len(s) < 8:
        return False
    has_lower = any(c.islower() for c in s)
    has_upper = any(c.isupper() for c in s)
    has_digit = any(c.isdigit() for c in s)
    has_special = any(not c.isalnum() for c in s)
    return has_lower and has_upper and has_digit and has_special


def analyze(words: Sequence[str], *, sample_size: int = 10) -> WordlistStats:
    if not words:
        return WordlistStats(
            total=0, length_min=0, length_max=0, length_avg=0.0,
            length_distribution=Counter(),
            policy_compliant=0, has_digit=0, has_upper=0, has_special=0,
            sample_top=[], sample_random=[],
        )

    lengths = [len(w) for w in words]
    dist = Counter(lengths)

    has_digit = sum(1 for w in words if any(c.isdigit() for c in w))
    has_upper = sum(1 for w in words if any(c.isupper() for c in w))
    has_special = sum(1 for w in words if any(not c.isalnum() for c in w))
    policy = sum(1 for w in words if _is_policy_compliant(w))

    sample_top = list(words[:sample_size])
    step = max(1, len(words) // max(sample_size, 1))
    sample_random = [words[i] for i in range(0, len(words), step)][:sample_size]

    return WordlistStats(
        total=len(words),
        length_min=min(lengths),
        length_max=max(lengths),
        length_avg=sum(lengths) / len(lengths),
        length_distribution=dist,
        policy_compliant=policy,
        has_digit=has_digit,
        has_upper=has_upper,
        has_special=has_special,
        sample_top=sample_top,
        sample_random=sample_random,
    )
