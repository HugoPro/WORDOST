"""Smoke tests: generation, profile I/O, patterns, stats."""

from pathlib import Path

import pytest

from wordost.config import LENGTH_PRESETS, SPECIAL_CHAR_PRESETS, YEAR_PRESETS
from wordost.generator import generate
from wordost.patterns import expand_base_tokens, leet_variants
from wordost.profile import GenerationOptions, Person, Profile, parse_birthdate
from wordost.stats import analyze


def _make_profile(mode: str = "short") -> Profile:
    p = Profile(
        target=Person(name="julie", nickname="jujue", birthdate="14071995"),
        partner=Person(name="max", nickname="", birthdate="02031993"),
        children=[Person(name="leo", nickname="", birthdate="08092022")],
        pets=["pikachu"],
        surname="dupont",
        company="acme",
        sports=["judo"],
        keywords=["paris"],
        options=GenerationOptions(
            mode=mode,
            length_min=6, length_max=14,
            special_chars=list(SPECIAL_CHAR_PRESETS["basic"]),
            years=list(YEAR_PRESETS["recent"]),
        ),
    )
    return p


def test_parse_birthdate_valid_and_invalid():
    assert parse_birthdate("14071995")["yyyy"] == "1995"
    assert parse_birthdate("") is None
    assert parse_birthdate("abc") is None
    assert parse_birthdate("1234") is None


def test_leet_variants():
    variants = list(leet_variants("password"))
    assert any("p455w0rd" in v for v in variants) or "p4ssw0rd" in variants


def test_expand_base_tokens_dedupes():
    bases = expand_base_tokens(["Julie", "julie", "JULIE"], leet=False, reverse=False)
    assert len(bases) == len(set(bases))
    assert "Julie" in bases
    assert "julie" in bases


def test_generate_short_produces_words():
    profile = _make_profile("short")
    words = generate(profile)
    assert len(words) > 100
    lo, hi = profile.options.length_min, profile.options.length_max
    assert all(lo <= len(w) <= hi for w in words)
    assert len(words) == len(set(words))


def test_generate_detailed_is_larger_than_short():
    short_count = len(generate(_make_profile("short")))
    detailed_count = len(generate(_make_profile("detailed")))
    assert detailed_count >= short_count


def test_profile_yaml_roundtrip(tmp_path: Path):
    profile = _make_profile("short")
    path = tmp_path / "profile.yaml"
    profile.save(path)
    loaded = Profile.load(path)
    assert loaded.target.name == "julie"
    assert loaded.partner.name == "max"
    assert loaded.children[0].name == "leo"
    assert loaded.options.mode == "short"


def test_profile_json_roundtrip(tmp_path: Path):
    profile = _make_profile("detailed")
    path = tmp_path / "profile.json"
    profile.save(path)
    loaded = Profile.load(path)
    assert loaded.options.mode == "detailed"


def test_stats_on_generated_wordlist():
    words = generate(_make_profile("short"))
    s = analyze(words)
    assert s.total == len(words)
    assert s.length_min >= 6
    assert s.length_max <= 14
    assert sum(s.length_distribution.values()) == s.total
