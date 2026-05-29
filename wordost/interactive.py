"""Interactive Rich-based form to build a Profile with back navigation.

Conventions:
- At any prompt, the user can type `<` or `back` to go back to the previous step,
  `quit` to abort, or `?` to display contextual help.
- An empty answer keeps the existing value (useful when revisiting steps).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from .config import (
    LENGTH_PRESETS,
    SPECIAL_CHAR_PRESETS,
    YEAR_PRESETS,
)
from .profile import GenerationOptions, Person, Profile
from .session import Session, clear_session
from .ui import (
    BackSignal,
    QuitSignal,
    add_lines,
    arrow_select,
    clear_prefill,
    consume_line_counter,
    erase_lines,
    install_line_tracker,
    request_prefill_next,
    reset_line_counter,
    text_input,
)


BACK_TOKENS = {"<", "back", "b", "retour"}
QUIT_TOKENS = {"quit", "exit", "q"}
HELP_TOKENS = {"?", "help", "aide"}


@dataclass
class StepResult:
    action: str  # "next" | "back" | "quit"


def _hint_line() -> Text:
    t = Text()
    t.append("Astuce :\n", style="dim")
    t.append("  • ", style="dim")
    t.append("Esc", style="cyan")
    t.append(" ou ", style="dim")
    t.append("↑", style="cyan")
    t.append(" pour revenir à la question précédente\n", style="dim")
    t.append("  • ", style="dim")
    t.append("'?'", style="cyan")
    t.append(" pour l'aide, ", style="dim")
    t.append("'quit'", style="cyan")
    t.append(" pour abandonner\n", style="dim")
    t.append("  • ", style="dim")
    t.append("Entrée vide", style="cyan")
    t.append(" = garder valeur actuelle", style="dim")
    return t


def _section(console: Console, title: str, subtitle: str = "") -> None:
    body = Text(subtitle, style="dim") if subtitle else Text("")
    console.print(Panel(body, title=f"[bold cyan]{title}[/bold cyan]", border_style="cyan"))
    # Panel = bordure haut + contenu + bordure bas = 3 lignes visibles.
    add_lines(3)


def _ask(
    console: Console,
    prompt: str,
    *,
    default: str = "",
    help_text: str = "",
    validator: Optional[Callable[[str], Optional[str]]] = None,
) -> tuple[str, str]:
    """Returns (action, value). action in {'next','back','quit'}.
    Esc / Ctrl-B → back. Also accepts the text tokens '<' / 'back' / 'quit' / '?'.
    """
    while True:
        try:
            raw = text_input(prompt, default=default)
        except BackSignal:
            return ("back", default)
        except QuitSignal:
            return ("quit", default)

        stripped = raw.strip()
        low = stripped.lower()
        if low in BACK_TOKENS:
            return ("back", default)
        if low in QUIT_TOKENS:
            return ("quit", default)
        if low in HELP_TOKENS:
            console.print(Panel(help_text or "Pas d'aide spécifique pour cette question.",
                                title="Aide", border_style="yellow"))
            add_lines(3)
            continue
        value = stripped if stripped else default
        if validator:
            err = validator(value)
            if err:
                console.print(f"[red]✗ {err}[/red]")
                add_lines(1)
                continue
        return ("next", value)


def _ask_bool(
    console: Console,
    prompt: str,
    *,
    default: bool = False,
    help_text: str = "",
) -> tuple[str, bool]:
    """Yes/No prompt. Esc → back. Empty → keep default."""
    while True:
        d = "o" if default else "n"
        try:
            raw = text_input(f"{prompt} (o/n)", default=d)
        except BackSignal:
            return ("back", default)
        except QuitSignal:
            return ("quit", default)

        low = raw.strip().lower()
        if low in BACK_TOKENS:
            return ("back", default)
        if low in QUIT_TOKENS:
            return ("quit", default)
        if low in HELP_TOKENS:
            console.print(Panel(help_text or "Réponds o (oui) ou n (non).",
                                title="Aide", border_style="yellow"))
            add_lines(3)
            continue
        if low == "":
            return ("next", default)
        if low in {"o", "oui", "y", "yes"}:
            return ("next", True)
        if low in {"n", "non", "no"}:
            return ("next", False)
        console.print("[red]✗ Réponse non reconnue. Tape o/n, ou Esc pour revenir.[/red]")
        add_lines(1)


def _ask_choice(
    console: Console,
    prompt: str,
    choices: List,
    *,
    default: str = "",
    help_text: str = "",
) -> tuple[str, str]:
    """Arrow-key select with Back/Quit options.

    `choices` may be a list of plain strings (label = value) or a list of
    `(label, value)` / `(label, value, hint)` tuples — hints are rendered in
    a dim style next to the label.
    """
    options: List[tuple] = []
    values: List[str] = []
    for c in choices:
        if isinstance(c, str):
            options.append((c, c))
            values.append(c)
        else:
            options.append(tuple(c))
            values.append(c[1])
    answer = arrow_select(console, prompt, options,
                          default_value=default if default in values else None,
                          allow_back=True)
    if answer is None:
        return ("quit", default)
    if answer == "__back__":
        return ("back", default)
    return ("next", answer)


def _validate_birthdate(value: str) -> Optional[str]:
    """Accept 05/05/1999, 05-05-1999, 05.05.1999, or 05051999."""
    if value == "":
        return None
    digits = "".join(c for c in value if c.isdigit())
    if len(digits) != 8:
        return "Format attendu: jj/mm/aaaa (ex: 05/05/1999). Laisse vide si inconnu."
    return None


def _normalize_birthdate(value: str) -> str:
    """Reduce '05/05/1999' (or any separator) to '05051999'. Empty → empty."""
    digits = "".join(c for c in (value or "") if c.isdigit())
    return digits if len(digits) == 8 else ""


def _format_birthdate_display(stored: str) -> str:
    """Display stored DDMMYYYY as jj/mm/aaaa for the 'actuel:' hint."""
    if len(stored) == 8 and stored.isdigit():
        return f"{stored[:2]}/{stored[2:4]}/{stored[4:]}"
    return stored


def _validate_required(value: str) -> Optional[str]:
    if not value:
        return "Champ obligatoire."
    return None


def _validate_int(lo: int, hi: int):
    def _v(value: str) -> Optional[str]:
        if not value.isdigit():
            return f"Entier attendu entre {lo} et {hi}."
        n = int(value)
        if n < lo or n > hi:
            return f"Doit être entre {lo} et {hi}."
        return None
    return _v


def _split_csv(s: str) -> List[str]:
    return [tok.strip() for tok in s.split(",") if tok.strip()]


# ────────────────────────────────────────────────────────────────────────────
# Step implementations
# ────────────────────────────────────────────────────────────────────────────

def step_target_name(console: Console, profile: Profile) -> StepResult:
    _section(console, "Cible — Identité", "On commence par les infos de base.")
    action, value = _ask(console, "Prénom de la cible", default=profile.target.name,
                         help_text="Prénom usuel. Obligatoire.",
                         validator=_validate_required)
    if action == "next":
        profile.target.name = value.lower()
    return StepResult(action)


def step_surname(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Nom de famille", default=profile.surname,
                         help_text="Nom de famille de la cible. Laisse vide si inconnu.")
    if action == "next":
        profile.surname = value.lower()
    return StepResult(action)


def step_target_nick(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Surnom / pseudo", default=profile.target.nickname,
                         help_text="Pseudo en ligne, surnom utilisé en famille, gamer tag, etc.")
    if action == "next":
        profile.target.nickname = value.lower()
    return StepResult(action)


def step_target_birth(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Date de naissance (jj/mm/aaaa)",
                         default=_format_birthdate_display(profile.target.birthdate),
                         help_text="Formats acceptés: 05/05/1999, 05-05-1999, 05.05.1999, 05051999. "
                                   "Laisse vide si inconnu.",
                         validator=_validate_birthdate)
    if action == "next":
        profile.target.birthdate = _normalize_birthdate(value)
    return StepResult(action)


def step_partner_name(console: Console, profile: Profile) -> StepResult:
    _section(console, "Cible — Famille", "Conjoint et enfants, si pertinent.")
    action, value = _ask(console, "Prénom du/de la partenaire (vide si aucun)",
                         default=profile.partner.name,
                         help_text="Conjoint, copain/copine, ex récent. Laisse vide si inconnu/aucun.")
    if action == "next":
        profile.partner.name = value.lower()
    return StepResult(action)


def step_partner_nick(console: Console, profile: Profile) -> StepResult:
    if not profile.partner.name:
        return StepResult("next")
    action, value = _ask(console, "Surnom du/de la partenaire", default=profile.partner.nickname)
    if action == "next":
        profile.partner.nickname = value.lower()
    return StepResult(action)


def step_partner_birth(console: Console, profile: Profile) -> StepResult:
    if not profile.partner.name:
        return StepResult("next")
    action, value = _ask(console, "Date de naissance du/de la partenaire (jj/mm/aaaa)",
                         default=_format_birthdate_display(profile.partner.birthdate),
                         validator=_validate_birthdate)
    if action == "next":
        profile.partner.birthdate = _normalize_birthdate(value)
    return StepResult(action)


def step_children(console: Console, profile: Profile) -> StepResult:
    summary = ", ".join(c.name for c in profile.children) or "aucun"
    console.print(f"[dim]Enfants actuels: {summary}[/dim]")
    add_lines(1)
    action, value = _ask(console, "Nombre d'enfants (0-10)",
                         default=str(len(profile.children)) if profile.children else "0",
                         help_text="Combien d'enfants connus pour la cible. 0 si aucun.",
                         validator=_validate_int(0, 10))
    if action != "next":
        return StepResult(action)
    n = int(value)
    profile.children = profile.children[:n]
    while len(profile.children) < n:
        profile.children.append(Person())
    for i, child in enumerate(profile.children, 1):
        console.print(f"[cyan]— Enfant {i}/{n} —[/cyan]")
        add_lines(1)
        a, v = _ask(console, f"  Prénom enfant {i}", default=child.name)
        if a != "next":
            return StepResult(a)
        child.name = v.lower()
        a, v = _ask(console, f"  Surnom enfant {i}", default=child.nickname)
        if a != "next":
            return StepResult(a)
        child.nickname = v.lower()
        a, v = _ask(console, f"  Date naissance enfant {i} (jj/mm/aaaa)",
                    default=_format_birthdate_display(child.birthdate),
                    validator=_validate_birthdate)
        if a != "next":
            return StepResult(a)
        child.birthdate = _normalize_birthdate(v)
    return StepResult("next")


def step_pets(console: Console, profile: Profile) -> StepResult:
    _section(console, "Cible — Contexte", "Animaux, employeur, sports, mots-clés.")
    action, value = _ask(console, "Animaux de compagnie (séparés par virgule)",
                         default=", ".join(profile.pets),
                         help_text="Ex: pikachu, rex, mistigri")
    if action == "next":
        profile.pets = _split_csv(value)
    return StepResult(action)


def step_company(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Entreprise / employeur", default=profile.company)
    if action == "next":
        profile.company = value.lower()
    return StepResult(action)


def step_sports(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Sports / hobbies (séparés par virgule)",
                         default=", ".join(profile.sports),
                         help_text="Ex: football, escalade, gaming, judo")
    if action == "next":
        profile.sports = _split_csv(value)
    return StepResult(action)


def step_keywords(console: Console, profile: Profile) -> StepResult:
    action, value = _ask(console, "Mots-clés divers (séparés par virgule)",
                         default=", ".join(profile.keywords),
                         help_text="Tout autre indice: ville, équipe favorite, marque, citation, etc.")
    if action == "next":
        profile.keywords = _split_csv(value)
    return StepResult(action)


def step_mode(console: Console, profile: Profile) -> StepResult:
    _section(console, "Options de génération",
             "short = focus, ~quelques milliers de mots. "
             "detailed = combinatoire agressive, peut dépasser le million.")
    action, value = _ask_choice(console, "Mode de wordlist",
                                ["short", "detailed"],
                                default=profile.options.mode,
                                help_text="'short' pour TP rapides, 'detailed' pour cracks longs/offline.")
    if action == "next":
        profile.options.mode = value
    return StepResult(action)


def step_options_header_only(console: Console, profile: Profile) -> StepResult:
    """Substitute for step_mode when mode is pre-selected from the main menu.
    Prints the section header so the user still sees the phase transition,
    but skips the mode question entirely.
    """
    label = "Rapide" if profile.options.mode == "short" else "Complète"
    _section(console, "Options de génération",
             f"Mode pré-sélectionné : Wordlist {label}. "
             "Configuration des autres options.")
    return StepResult("next")


_DEFAULT_LENGTH_PRESET = GenerationOptions.__dataclass_fields__["length_preset"].default

_LENGTH_PRESET_USAGE = {
    "short":    "PIN / sites laxistes",
    "medium":   "équilibré",
    "long":     "politique entreprise",
    "standard": "ANSSI / NIST",
}


def _format_count(n: int) -> str:
    """Format an integer with thin-space thousand separators (French style)."""
    return f"{n:,}".replace(",", " ")


def _estimate_counts_per_preset(profile: Profile) -> dict[str, int]:
    """Generate once with no length filter, then count per preset range."""
    from copy import deepcopy
    from .generator import generate
    try:
        opts = deepcopy(profile.options)
        opts.length_min, opts.length_max = 0, 10_000
        all_words = generate(profile, opts)
    except Exception:
        return {}
    counts: dict[str, int] = {}
    for name, (lo, hi) in LENGTH_PRESETS.items():
        counts[name] = sum(1 for w in all_words if lo <= len(w) <= hi)
    return counts


def step_length(console: Console, profile: Profile) -> StepResult:
    # Migration douce: ancien preset "policy" → "standard".
    if profile.options.length_preset == "policy":
        profile.options.length_preset = "standard"

    counts = _estimate_counts_per_preset(profile)
    choices: List[tuple] = []
    for name, (lo, hi) in LENGTH_PRESETS.items():
        usage = _LENGTH_PRESET_USAGE.get(name, "")
        n = counts.get(name)
        count_part = f"~{_format_count(n)} mots de passe" if n is not None else "—"
        if name == _DEFAULT_LENGTH_PRESET:
            count_part += " · défaut"
        hint = f"{count_part}  ({lo}–{hi} chars · {usage})" if usage else f"{count_part}  ({lo}–{hi} chars)"
        choices.append((name, name, hint))
    choices.append(("custom", "custom", "tu choisis min et max"))

    action, value = _ask_choice(console, "Preset de longueur", choices,
                                default=profile.options.length_preset)
    if action != "next":
        return StepResult(action)
    profile.options.length_preset = value
    if value == "custom":
        a, v = _ask(console, "  Longueur min", default=str(profile.options.length_min),
                    validator=_validate_int(1, 64))
        if a != "next":
            return StepResult(a)
        profile.options.length_min = int(v)
        a, v = _ask(console, "  Longueur max", default=str(profile.options.length_max),
                    validator=_validate_int(profile.options.length_min, 128))
        if a != "next":
            return StepResult(a)
        profile.options.length_max = int(v)
    else:
        lo, hi = LENGTH_PRESETS[value]
        profile.options.length_min = lo
        profile.options.length_max = hi
    return StepResult("next")


def step_special_chars(console: Console, profile: Profile) -> StepResult:
    presets = list(SPECIAL_CHAR_PRESETS.keys()) + ["custom"]
    for k, v in SPECIAL_CHAR_PRESETS.items():
        console.print(f"  [cyan]{k}[/cyan]: {' '.join(v) if v else '(aucun)'}")
        add_lines(1)
    action, value = _ask_choice(console, "Preset de caractères spéciaux",
                                presets, default=profile.options.special_chars_preset)
    if action != "next":
        return StepResult(action)
    profile.options.special_chars_preset = value
    if value == "custom":
        a, v = _ask(console, "  Caractères spéciaux (séparés par virgule)",
                    default=",".join(profile.options.special_chars),
                    help_text="Ex: !,@,#,$")
        if a != "next":
            return StepResult(a)
        profile.options.special_chars = _split_csv(v)
    else:
        profile.options.special_chars = list(SPECIAL_CHAR_PRESETS[value])
    return StepResult("next")


def step_years(console: Console, profile: Profile) -> StepResult:
    presets = list(YEAR_PRESETS.keys()) + ["custom", "none"]
    for k, v in YEAR_PRESETS.items():
        console.print(f"  [cyan]{k}[/cyan]: {v[0]}–{v[-1]} ({len(v)} années)")
        add_lines(1)
    action, value = _ask_choice(console, "Preset d'années à injecter", presets,
                                default=profile.options.years_preset)
    if action != "next":
        return StepResult(action)
    profile.options.years_preset = value
    if value == "custom":
        a, v = _ask(console, "  Année min", default="2010", validator=_validate_int(1900, 2100))
        if a != "next":
            return StepResult(a)
        lo = int(v)
        a, v = _ask(console, "  Année max", default="2030", validator=_validate_int(lo, 2100))
        if a != "next":
            return StepResult(a)
        profile.options.years = list(range(lo, int(v) + 1))
    elif value == "none":
        profile.options.years = []
    else:
        profile.options.years = list(YEAR_PRESETS[value])
    return StepResult("next")


def step_mutations(console: Console, profile: Profile) -> StepResult:
    opts = profile.options
    for prompt, attr, help_text in [
        ("Générer des variantes 'leet speak' (motdepasse → m07d3p455e) ?", "leet",
         "Le leet speak remplace certaines lettres par des chiffres qui leur ressemblent : "
         "a→4, e→3, i→1, o→0, s→5, t→7, b→8, g→9, l→1, z→2. "
         "Très courant dans les mots de passe (Password → P4ssw0rd). "
         "Génère une variante leet pour chaque mot du dictionnaire."),
        ("Ajouter suffixes numériques (123, 2024, 007, ...) ?", "add_numeric_suffixes",
         "Concatène les suffixes numériques les plus communs en fin de mot."),
        ("Ajouter décorations (!, !!, ?, !@#, ...) ?", "add_decorations",
         "Suffixes de ponctuation très répandus en fin de mot."),
        ("Inclure keyboard walks (azerty, qwerty, 1qaz2wsx, ...) ?", "add_keyboard_walks",
         "Mots de passe basés sur des chemins de clavier — souvent vus dans les fuites."),
        ("Inclure top-passwords classiques (password, admin, ...) ?", "add_top_bases",
         "Mots de passe les plus vus dans les fuites publiques."),
        ("Générer aussi les mots inversés (julie → eiluj) ?", "reverse_words",
         "Inverse chaque token de base. Astuce vue parfois dans les vrais mots de passe."),
    ]:
        action, value = _ask_bool(console, prompt, default=getattr(opts, attr), help_text=help_text)
        if action != "next":
            return StepResult(action)
        setattr(opts, attr, value)
    return StepResult("next")


def step_output_filename(console: Console, profile: Profile) -> StepResult:
    """Ask for the wordlist output filename. Default = <target_name>.txt."""
    default = profile.output_filename or f"{profile.target.name or 'target'}.txt"
    action, value = _ask(
        console,
        "Nom du fichier de sortie",
        default=default,
        help_text="Nom du fichier de la wordlist générée. "
                  "Sera placé dans le dossier wordlists/. "
                  "L'extension .txt est ajoutée automatiquement si absente.",
    )
    if action != "next":
        return StepResult(action)
    name = value.strip()
    if not name.lower().endswith(".txt"):
        name = name + ".txt"
    profile.output_filename = name
    return StepResult("next")


def step_confirm(console: Console, profile: Profile) -> StepResult:
    _section(console, "Récapitulatif", "Vérifie avant génération.")
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column(style="cyan", no_wrap=True)
    table.add_column()
    table.add_row("Cible", f"{profile.target.name} {profile.surname} (nick: {profile.target.nickname or '—'}, "
                          f"né: {profile.target.birthdate or '—'})")
    table.add_row("Partenaire", profile.partner.name or "—")
    table.add_row("Enfants", ", ".join(c.name for c in profile.children) or "—")
    table.add_row("Animaux", ", ".join(profile.pets) or "—")
    table.add_row("Entreprise", profile.company or "—")
    table.add_row("Sports", ", ".join(profile.sports) or "—")
    table.add_row("Mots-clés", ", ".join(profile.keywords) or "—")
    o = profile.options
    table.add_row("Mode", o.mode)
    table.add_row("Longueur", f"{o.length_min}–{o.length_max} ({o.length_preset})")
    table.add_row("Spéciaux", " ".join(o.special_chars) or "—")
    table.add_row("Années", f"{len(o.years)} année(s)" if o.years else "—")
    table.add_row("Mutations",
                  ", ".join(k for k, v in [
                      ("leet", o.leet), ("nums", o.add_numeric_suffixes),
                      ("deco", o.add_decorations), ("kbd", o.add_keyboard_walks),
                      ("tops", o.add_top_bases), ("reverse", o.reverse_words),
                  ] if v) or "aucune")
    table.add_row("Fichier", f"wordlists/{profile.output_filename or profile.target.name + '.txt'}")
    console.print(Panel(table, border_style="green", title="Profil prêt"))
    action, ok = _ask_bool(console, "Lancer la génération ?", default=True)
    if action == "next" and not ok:
        return StepResult("back")
    return StepResult(action)


STEPS: List[Callable[[Console, Profile], StepResult]] = [
    step_target_name,
    step_surname,
    step_target_nick,
    step_target_birth,
    step_partner_name,
    step_partner_nick,
    step_partner_birth,
    step_children,
    step_pets,
    step_company,
    step_sports,
    step_keywords,
    step_mode,
    step_length,
    step_special_chars,
    step_years,
    step_mutations,
    step_output_filename,
    step_confirm,
]


def _persist_session(profile: Profile, step_index: int, preset_mode: Optional[str]) -> None:
    """Best-effort session save. Never raises — losing a save shouldn't crash the form."""
    try:
        import time
        Session(profile=profile, step_index=step_index,
                saved_at=time.time(), preset_mode=preset_mode).save()
    except Exception:
        pass


def run_interactive(console: Console, profile: Optional[Profile] = None,
                    *, preset_mode: Optional[str] = None,
                    start_step: int = 0) -> Optional[Profile]:
    """Walk the user through the form. Returns the profile, or None if quit.

    If `preset_mode` is given (`"short"` or `"detailed"`), the mode question
    is skipped — used by the "Wordlist Rapide" / "Wordlist Complète"
    shortcuts in the main menu.

    `start_step` lets a caller resume mid-form (used by session restore).

    A session file is persisted after every step transition; it is cleared on
    explicit `quit` and on successful completion. If the process is killed
    abruptly, the file remains and the next launch can offer to resume.
    """
    profile = profile or Profile()
    if preset_mode:
        profile.options.mode = preset_mode
    _apply_preset_defaults(profile)
    console.print(_hint_line())

    steps = list(STEPS)
    if preset_mode:
        steps = [step_options_header_only if s is step_mode else s for s in steps]

    install_line_tracker(console)
    line_counts: List[int] = []

    import os as _os
    _debug = bool(_os.environ.get("WORDOST_DEBUG"))
    _dbg_path = Path(__file__).resolve().parent.parent / "wordost_debug.log"

    def _dbg(msg: str) -> None:
        if not _debug:
            return
        try:
            with _dbg_path.open("a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass

    i = max(0, min(start_step, len(steps) - 1))
    while i < len(steps):
        reset_line_counter()
        result = steps[i](console, profile)
        step_lines = consume_line_counter()
        clear_prefill()
        _dbg(f"step={i} action={result.action} step_lines={step_lines} "
             f"stack={line_counts}")

        if result.action == "quit":
            console.print("[yellow]Abandon.[/yellow]")
            clear_session()
            return None
        if result.action == "back":
            prev_lines = line_counts.pop() if line_counts else 0
            total = step_lines + prev_lines
            _dbg(f"  → BACK erasing {total} lines (current={step_lines} prev={prev_lines})")
            erase_lines(total)
            i = max(0, i - 1)
            request_prefill_next()
            _persist_session(profile, i, preset_mode)
            continue
        line_counts.append(step_lines)
        i += 1
        _persist_session(profile, i, preset_mode)
    return profile


def _apply_preset_defaults(profile: Profile) -> None:
    """Make sure preset-selected lists are populated if user never visited those steps."""
    o = profile.options
    if not o.special_chars and o.special_chars_preset in SPECIAL_CHAR_PRESETS:
        o.special_chars = list(SPECIAL_CHAR_PRESETS[o.special_chars_preset])
    if not o.years and o.years_preset in YEAR_PRESETS:
        o.years = list(YEAR_PRESETS[o.years_preset])
    if o.length_preset in LENGTH_PRESETS:
        lo, hi = LENGTH_PRESETS[o.length_preset]
        o.length_min, o.length_max = lo, hi
