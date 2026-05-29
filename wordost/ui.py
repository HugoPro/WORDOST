"""Reusable UI helpers: arrow-key select + text input with Esc-back keybinding.

Both fall back gracefully to Rich Prompt when no TTY is available (CI, pipes).

Le module expose aussi un petit système pour rendre la navigation arrière
"sur place" : un compteur de lignes émises sur stdout permet d'effacer
précisément les lignes du step courant et du step précédent, et un drapeau
`prefill` indique au prochain `text_input` de pré-charger la valeur précédente
dans le buffer (donc le curseur arrive sur la valeur, prêt à l'éditer).
"""

from __future__ import annotations

import sys
from typing import List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt


class BackSignal(Exception):
    """Raised by `text_input` / `bool_input` when the user presses Esc/Ctrl-B."""


class QuitSignal(Exception):
    """Raised on Ctrl-C / Ctrl-D / EOF during a prompt."""


# ─── Suivi explicite des lignes visibles produites par chaque step ──────────
#
# On essayait avant d'envelopper sys.stdout pour compter les '\n' écrits, mais
# ni Rich (qui peut capturer sys.stdout à la construction) ni prompt_toolkit
# (qui écrit via `sys.__stdout__` ou son propre `Vt100_Output`) ne passent
# fiablement par notre wrapper. Du coup le compteur sous-évaluait toujours
# le nombre de lignes vraiment occupées à l'écran.
#
# À la place, chaque helper qui produit de l'output (`_section`, `text_input`,
# `arrow_select`, et les `console.print` explicites dans les steps) déclare
# lui-même combien de lignes visibles il produit via `add_lines(n)`.

_LINE_COUNTER = [0]
_PREFILL_NEXT = False


def install_line_tracker(console=None) -> None:
    """No-op gardé pour compatibilité (l'ancien wrapper stdout est retiré)."""
    return None


def reset_line_counter() -> None:
    _LINE_COUNTER[0] = 0


def consume_line_counter() -> int:
    n = _LINE_COUNTER[0]
    _LINE_COUNTER[0] = 0
    return n


def add_lines(n: int) -> None:
    """À appeler par chaque helper après qu'il a produit `n` lignes visibles."""
    _LINE_COUNTER[0] += n


def request_prefill_next() -> None:
    """Le prochain `text_input` chargera sa valeur par défaut dans le buffer."""
    global _PREFILL_NEXT
    _PREFILL_NEXT = True


def clear_prefill() -> None:
    """À appeler après chaque step pour éviter qu'un prefill traîne."""
    global _PREFILL_NEXT
    _PREFILL_NEXT = False


def erase_lines(n: int) -> None:
    """Remonte le curseur de N lignes puis efface jusqu'au bas de l'écran."""
    if n <= 0:
        return
    try:
        if not sys.stdout.isatty():
            return
    except (AttributeError, OSError):
        return
    sys.stdout.write(f"\033[{n}F\033[J")
    sys.stdout.flush()


def arrow_select(
    console: Console,
    prompt: str,
    options: List[Tuple[str, ...]],
    *,
    default_value: Optional[str] = None,
    allow_back: bool = False,
) -> Optional[str]:
    """Arrow-key select.

    `options` is a list of tuples: either `(label, value)` or
    `(label, value, hint)`. The optional `hint` is rendered dimmed next to
    the label. Returns the chosen value, `"__back__"` if the user picked the
    Back option, or `None` if the user aborted with Ctrl-C.

    Falls back to a numbered Rich Prompt when stdin is not a TTY (pipes, CI).
    """
    items: List[Tuple[str, str, str]] = [
        (o[0], o[1], o[2] if len(o) > 2 else "") for o in options
    ]
    if allow_back:
        items = items + [("← Retour à la question précédente", "__back__", "")]

    if not sys.stdin.isatty():
        return _numeric_fallback(console, prompt, items, default_value)

    try:
        import questionary
        from questionary import Choice, Style
    except ImportError:
        return _numeric_fallback(console, prompt, items, default_value)

    style = Style([
        ("qmark",       "fg:#00afff bold"),
        ("question",    "bold"),
        ("pointer",     "fg:#00afff bold"),
        ("highlighted", "noinherit"),     # pas de surlignage de la ligne focus
        ("selected",    "noinherit"),
        ("answer",      "fg:#00ff87 bold"),
        ("instruction", "fg:#808080 italic"),
        ("hint",        "fg:#808080"),
    ])

    label_width = max((len(label) for label, _, hint in items if hint), default=0)
    qchoices = []
    for label, value, hint in items:
        if hint:
            padded = label.ljust(label_width)
            title = [("", padded), ("class:hint", "  " + hint)]
        else:
            title = label
        qchoices.append(Choice(title=title, value=value))
    default_choice = next((c for c in qchoices if c.value == default_value), None)

    # Après validation, questionary ne laisse qu'une seule ligne visible
    # à l'écran ("? prompt: choix"). On compte donc 1.
    try:
        answer = questionary.select(
            prompt,
            choices=qchoices,
            default=default_choice,
            style=style,
            instruction="(↑/↓ pour naviguer, Entrée pour valider)",
            use_arrow_keys=True,
            use_shortcuts=False,
            qmark="?",
        ).ask()
    except (EOFError, KeyboardInterrupt):
        return None
    add_lines(1)

    return answer


_session = None  # lazy-init prompt_toolkit.PromptSession with our keybindings


def _get_text_session():
    """Lazy-init a PromptSession that binds Esc and Ctrl-B to a 'back' signal."""
    global _session
    if _session is not None:
        return _session
    from prompt_toolkit import PromptSession
    from prompt_toolkit.key_binding import KeyBindings

    kb = KeyBindings()

    @kb.add("escape")
    def _back_esc(event):
        event.app.exit(exception=BackSignal())

    @kb.add("c-b")
    def _back_ctrlb(event):
        event.app.exit(exception=BackSignal())

    @kb.add("up")
    def _back_up(event):
        event.app.exit(exception=BackSignal())

    _session = PromptSession(key_bindings=kb)
    return _session


def text_input(message: str, *, default: str = "") -> str:
    """Single-line text prompt with Esc/Ctrl-B → BackSignal.

    Raises BackSignal on Esc or Ctrl-B, QuitSignal on Ctrl-C / Ctrl-D / EOF.
    Without a TTY, falls back to Rich Prompt (back via Esc impossible; caller
    must rely on text tokens '<' / 'back').

    Si `request_prefill_next()` a été appelé juste avant, la valeur `default`
    est chargée dans le buffer (le curseur arrive sur la valeur, éditable
    directement) au lieu d'apparaître comme indication "actuel: …".
    """
    global _PREFILL_NEXT
    use_prefill = _PREFILL_NEXT and bool(default)
    _PREFILL_NEXT = False

    if not sys.stdin.isatty():
        suffix = f" [dim](actuel: {default})[/dim]" if default and not use_prefill else ""
        return Prompt.ask(f"[bold]{message}[/bold]{suffix}",
                          default=default if use_prefill else "",
                          show_default=False)

    try:
        from prompt_toolkit.formatted_text import ANSI
    except ImportError:
        suffix = f" [dim](actuel: {default})[/dim]" if default and not use_prefill else ""
        return Prompt.ask(f"[bold]{message}[/bold]{suffix}",
                          default=default if use_prefill else "",
                          show_default=False)

    session = _get_text_session()
    prompt_str = f"\033[1m{message}\033[0m"
    if default and not use_prefill:
        prompt_str += f" \033[2m(actuel: {default})\033[0m"
    prompt_str += "\n\033[36m>\033[0m "
    # Le prompt occupe 2 lignes visibles (en-tête + ligne `> …`).
    add_lines(2)
    try:
        if use_prefill:
            return session.prompt(ANSI(prompt_str), default=default)
        return session.prompt(ANSI(prompt_str))
    except BackSignal:
        raise
    except (EOFError, KeyboardInterrupt):
        raise QuitSignal()


def _numeric_fallback(
    console: Console,
    prompt: str,
    items: List[Tuple[str, ...]],
    default_value: Optional[str],
) -> Optional[str]:
    """Numbered prompt — used when no TTY or questionary unavailable."""
    norm = [(o[0], o[1], o[2] if len(o) > 2 else "") for o in items]
    def _fmt(i: int, label: str, hint: str) -> str:
        suffix = f" [dim]{hint}[/dim]" if hint else ""
        return f"[bold cyan]{i+1}.[/bold cyan] {label}{suffix}"
    lines = "\n".join(_fmt(i, label, hint) for i, (label, _, hint) in enumerate(norm))
    console.print(Panel.fit(lines, title=f"[bold]{prompt}[/bold]", border_style="cyan"))
    default_idx = next((i for i, (_, v, _h) in enumerate(norm) if v == default_value), 0)
    choices = [str(i + 1) for i in range(len(norm))]
    idx_str = Prompt.ask("Choix", choices=choices, default=str(default_idx + 1))
    return norm[int(idx_str) - 1][1]
