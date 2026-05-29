"""Static configuration: presets for length, special chars, years, leet map."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Tuple

CURRENT_YEAR = date.today().year

LEET_MAP: Dict[str, str] = {
    "a": "4",
    "b": "8",
    "e": "3",
    "g": "9",
    "i": "1",
    "l": "1",
    "o": "0",
    "s": "5",
    "t": "7",
    "z": "2",
}

LENGTH_PRESETS: Dict[str, Tuple[int, int]] = {
    "short":  (6, 8),
    "medium": (6, 14),
    "long":   (8, 20),
    "standard": (8, 16),
}

SPECIAL_CHAR_PRESETS: Dict[str, List[str]] = {
    "none":     [],
    "basic":    ["!", "@", "#", "$"],
    "extended": ["!", "@", "#", "$", "%", "&", "*", "?", ".", "-", "_", "+", "="],
    "french":   ["!", "@", "#", "$", "%", "&", "*", "?", "."],
}

YEAR_PRESETS: Dict[str, List[int]] = {
    "recent":  list(range(CURRENT_YEAR - 5, CURRENT_YEAR + 2)),
    "decade":  list(range(CURRENT_YEAR - 10, CURRENT_YEAR + 2)),
    "wide":    list(range(1980, CURRENT_YEAR + 2)),
}

COMMON_NUMERIC_SUFFIXES: List[str] = [
    "1", "12", "123", "1234", "12345", "123456", "1234567",
    "0", "00", "01", "07", "11", "21", "22", "23", "24", "25", "26", "69", "77", "88", "99",
    "111", "222", "321", "666", "777", "999", "007",
]

COMMON_DECORATIONS: List[str] = [
    "!", "!!", "!!!", "?", "@", "#", "$",
    "!@#", "123!", "!123", "*",
]

KEYBOARD_WALKS: List[str] = [
    "azerty", "azerty123", "azertyuiop",
    "qwerty", "qwerty123", "qwertyuiop",
    "qwertz", "asdf", "asdfgh", "asdfghjkl",
    "1qaz2wsx", "qazwsx", "zaqwsx",
    "123456", "1234567890", "0987654321",
    "abcdef", "abcdefg",
    "&eaz", "&eazert",
]

TOP_BASE_PASSWORDS: List[str] = [
    "password", "Password", "password1", "Password1", "Password123",
    "admin", "administrator", "root", "toor",
    "motdepasse", "Motdepasse", "Motdepasse1", "Motdepasse123",
    "secret", "letmein", "welcome", "Welcome1", "Welcome123",
    "iloveyou", "monster", "dragon", "soleil", "bonjour",
    "azerty", "qwerty", "abc123",
]
