"""Persist and restore an in-progress interactive form session.

The session file is saved at the project root as `.wordost_session.json` and
contains the partially-built profile plus the current step index. It is:

- written after every step of the interactive flow (cheap, ~1KB)
- cleared on successful generation
- cleared when the user picks `quit` (explicit abandon)
- LEFT IN PLACE if the user closes the terminal / Ctrl-C / power-cuts → that's
  the case where resume becomes useful on the next launch
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .profile import Profile


# Anchor the session file to the project root (parent of the wordost/ package),
# independent of the user's current working directory.
SESSION_PATH = Path(__file__).resolve().parent.parent / ".wordost_session.json"


@dataclass
class Session:
    profile: Profile
    step_index: int
    saved_at: float  # epoch seconds
    preset_mode: Optional[str] = None

    def save(self, path: Path = SESSION_PATH) -> None:
        path = Path(path)
        data = {
            "version": 1,
            "saved_at": self.saved_at,
            "step_index": self.step_index,
            "preset_mode": self.preset_mode,
            "profile": self.profile.to_dict(),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: Path = SESSION_PATH) -> Optional["Session"]:
        path = Path(path)
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            return None
        try:
            profile = Profile.from_dict(data.get("profile", {}))
            return cls(
                profile=profile,
                step_index=int(data.get("step_index", 0)),
                saved_at=float(data.get("saved_at", 0.0)),
                preset_mode=data.get("preset_mode"),
            )
        except Exception:
            return None


def clear_session(path: Path = SESSION_PATH) -> None:
    """Delete the session file. Safe to call when it doesn't exist."""
    try:
        Path(path).unlink(missing_ok=True)
    except (OSError, AttributeError):
        try:
            Path(path).unlink()
        except FileNotFoundError:
            pass


def humanize_age(seconds: float) -> str:
    """Return a short human-readable age (1 min, 2 h, 3 j)."""
    s = max(0, int(seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        return f"{s // 3600} h"
    return f"{s // 86400} j"
