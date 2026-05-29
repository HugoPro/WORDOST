"""Target profile model with JSON/YAML persistence."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class Person:
    name: str = ""
    nickname: str = ""
    birthdate: str = ""  # DDMMYYYY


@dataclass
class GenerationOptions:
    mode: str = "short"                       # "short" | "detailed"
    length_preset: str = "medium"             # key in LENGTH_PRESETS, or "custom"
    length_min: int = 6
    length_max: int = 14
    special_chars_preset: str = "basic"       # key in SPECIAL_CHAR_PRESETS, or "custom"
    special_chars: List[str] = field(default_factory=list)
    years_preset: str = "recent"              # key in YEAR_PRESETS, or "custom"
    years: List[int] = field(default_factory=list)
    leet: bool = True
    add_numeric_suffixes: bool = True
    add_decorations: bool = True
    add_keyboard_walks: bool = True
    add_top_bases: bool = True
    reverse_words: bool = True


@dataclass
class Profile:
    """All known target details + generation options."""

    target: Person = field(default_factory=Person)
    partner: Person = field(default_factory=Person)
    children: List[Person] = field(default_factory=list)
    pets: List[str] = field(default_factory=list)
    surname: str = ""
    company: str = ""
    sports: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    options: GenerationOptions = field(default_factory=GenerationOptions)
    output_filename: str = ""  # If set, used as basename of the wordlist file (no path).

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Profile":
        target = Person(**data.get("target", {}))
        partner = Person(**data.get("partner", {}))
        children = [Person(**c) for c in data.get("children", [])]
        options_data = dict(data.get("options", {}))
        if options_data.get("length_preset") == "policy":
            options_data["length_preset"] = "standard"
        options = GenerationOptions(**options_data)
        return cls(
            target=target,
            partner=partner,
            children=children,
            pets=list(data.get("pets", [])),
            surname=data.get("surname", ""),
            company=data.get("company", ""),
            sports=list(data.get("sports", [])),
            keywords=list(data.get("keywords", [])),
            options=options,
            output_filename=data.get("output_filename", ""),
        )

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.to_dict()
        if path.suffix.lower() in (".yml", ".yaml"):
            with path.open("w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
        else:
            with path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: Path) -> "Profile":
        path = Path(path)
        with path.open("r", encoding="utf-8") as f:
            if path.suffix.lower() in (".yml", ".yaml"):
                data = yaml.safe_load(f) or {}
            else:
                data = json.load(f)
        return cls.from_dict(data)


def parse_birthdate(bd: str) -> Optional[Dict[str, str]]:
    """Split DDMMYYYY into reusable tokens. Returns None if empty/invalid."""
    bd = (bd or "").strip()
    if len(bd) != 8 or not bd.isdigit():
        return None
    return {
        "dd": bd[0:2],
        "mm": bd[2:4],
        "yyyy": bd[4:8],
        "yy": bd[6:8],
        "d": bd[1:2],
        "m": bd[3:4],
    }
