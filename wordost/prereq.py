"""Pre-launch dependency check. MUST only import stdlib.

This runs before any other wordost module is imported, so it can't depend
on click/rich/etc — those are precisely what it verifies and installs.
"""

import importlib
import os
import subprocess
import sys
from typing import List, Tuple

# (importable_name, pip_spec). Order = display order.
REQUIRED: List[Tuple[str, str]] = [
    ("click",       "click>=8.1"),
    ("rich",        "rich>=13.7"),
    ("yaml",        "pyyaml>=6.0"),
    ("questionary", "questionary>=2.0"),
]

# Reconfigure stdout/stderr to UTF-8 on Windows BEFORE printing anything.
# cli.py also does this, but prereq runs first.
if sys.platform == "win32":
    try:
        os.system("")  # enable VT/ANSI mode on Windows 10+
    except Exception:
        pass
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

# Box-drawing chars; degrade to ASCII if encoding can't handle them.
def _can_encode(s: str) -> bool:
    enc = getattr(sys.stdout, "encoding", "utf-8") or "utf-8"
    try:
        s.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False

if _can_encode("┌─└─✓⟳✗ⓘ"):
    _G_OK, _G_WIP, _G_KO, _G_INFO = "✓", "⟳", "✗", "ⓘ"
    _BOX_TL, _BOX_BL, _BOX_H, _BOX_V = "┌", "└", "─", "│"
else:
    _G_OK, _G_WIP, _G_KO, _G_INFO = "[OK]", "...", "[X]", "[i]"
    _BOX_TL, _BOX_BL, _BOX_H, _BOX_V = "+", "+", "-", "|"

_GREEN  = "\033[32m"
_YELLOW = "\033[33m"
_RED    = "\033[31m"
_DIM    = "\033[2m"
_CYAN   = "\033[36m"
_BOLD   = "\033[1m"
_RESET  = "\033[0m"
_CLR_EOL = "\033[K"


def _color_ok() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _c(text: str, code: str) -> str:
    return f"{code}{text}{_RESET}" if _color_ok() else text


def _eol() -> str:
    return _CLR_EOL if _color_ok() else ""


_PEP668_MARKERS = ("externally-managed-environment", "externally managed environment")
_pep668_detected = False  # module-level: once tripped, all subsequent installs go --user


def _ensure_user_site_on_path() -> None:
    """Make sure ~/.local/...site-packages is importable in the current process.
    Without this, a --user install would only be visible to the *next* Python run.
    """
    import site
    try:
        user_site = site.getusersitepackages()
    except Exception:
        return
    if user_site and os.path.isdir(user_site) and user_site not in sys.path:
        sys.path.insert(0, user_site)


def _run_pip(extra_flags: List[str], spec: str) -> Tuple[int, str]:
    cmd = [
        sys.executable, "-m", "pip", "install",
        "--quiet", "--disable-pip-version-check",
        *extra_flags, spec,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return 1, "pip install timeout (>5min)"
    except Exception as e:
        return 1, f"pip subprocess error: {e}"
    return r.returncode, (r.stderr or r.stdout or "").strip()


def _pip_install(spec: str) -> Tuple[bool, str]:
    """Install one package. Auto-fallback to `--user --break-system-packages` on PEP 668.

    Used by Kali/Debian/Ubuntu with externally-managed system Python: the first
    install attempt fails, we detect the PEP 668 marker, retry into the user
    site, and remember the flag for the rest of this session.
    """
    global _pep668_detected

    extra = ["--user", "--break-system-packages"] if _pep668_detected else []
    rc, err = _run_pip(extra, spec)
    if rc == 0:
        if _pep668_detected:
            _ensure_user_site_on_path()
        return True, ""

    if not _pep668_detected and any(m in err.lower() for m in _PEP668_MARKERS):
        _pep668_detected = True
        rc2, err2 = _run_pip(["--user", "--break-system-packages"], spec)
        if rc2 == 0:
            _ensure_user_site_on_path()
            return True, ""
        return False, err2

    return False, err


def _line(prefix_glyph: str, prefix_color: str, name: str, suffix: str, suffix_color: str = _DIM) -> str:
    return f"{_BOX_V}  {_c(prefix_glyph, prefix_color)} {name:<14} {_c(suffix, suffix_color)}{_eol()}"


def check_prerequisites(verbose: bool = True) -> None:
    """Verify each required dep is importable; auto-install any missing.

    Stays silent when every dependency is already present (happy path).
    Only emits output when something needs to be installed.

    Exits with code 1 on installation failure. Set $WORDOST_SKIP_PREREQ=1 to bypass.
    """
    if os.environ.get("WORDOST_SKIP_PREREQ") == "1":
        return

    # Fast path: probe all imports first. If nothing is missing, return silently.
    missing_names = set()
    for mod_name, _ in REQUIRED:
        try:
            importlib.import_module(mod_name)
        except ImportError:
            missing_names.add(mod_name)
    if not missing_names:
        return

    # At least one module is missing → show the verbose check + install.
    if verbose:
        title = _c(" Vérification des prérequis ", _BOLD)
        print()
        print(_c(_BOX_TL + _BOX_H, _CYAN) + title + _c(_BOX_H * 28, _CYAN))

    any_installed = False
    failures: List[str] = []

    for mod_name, pip_spec in REQUIRED:
        if mod_name not in missing_names:
            if verbose:
                print(_line(_G_OK, _GREEN, mod_name, "présent"))
            continue

        if verbose:
            sys.stdout.write(_line(_G_WIP, _YELLOW, mod_name, "installation…"))
            sys.stdout.flush()

        was_pep668 = _pep668_detected
        ok, err = _pip_install(pip_spec)
        if _pep668_detected and not was_pep668 and verbose:
            sys.stdout.write(
                "\r" + f"{_BOX_V}  " + _c(_G_INFO, _CYAN)
                + " PEP 668 (Kali/Debian) — installation dans ~/.local --user"
                + _eol() + "\n"
            )
            sys.stdout.flush()
        if not ok:
            if verbose:
                sys.stdout.write("\r" + _line(_G_KO, _RED, mod_name, "échec pip", _RED) + "\n")
                sys.stdout.flush()
            failures.append(f"{mod_name}: {err[:300]}")
            continue

        importlib.invalidate_caches()
        try:
            importlib.import_module(mod_name)
            any_installed = True
            if verbose:
                sys.stdout.write("\r" + _line(_G_OK, _GREEN, mod_name, "installé") + "\n")
                sys.stdout.flush()
        except ImportError as e:
            if verbose:
                sys.stdout.write("\r" + _line(_G_KO, _RED, mod_name, f"non importable: {e}", _RED) + "\n")
                sys.stdout.flush()
            failures.append(f"{mod_name}: installed but not importable ({e})")

    if verbose:
        print(_c(_BOX_BL + _BOX_H * 56, _CYAN))

    if failures:
        print()
        print(_c("Échec d'installation des prérequis :", _RED))
        for f in failures:
            print(_c(f"  • {f}", _RED))
        print()
        print(_c("Tente manuellement :", _DIM))
        print(_c(f"  {sys.executable} -m pip install " + " ".join(pkg for _, pkg in REQUIRED), _DIM))
        sys.exit(1)

    if any_installed and verbose:
        print(_c("  → Modules fraîchement installés, on continue.", _DIM))
