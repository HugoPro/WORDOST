"""Click-based CLI entry point. Wires interactive flow, generation, and stats."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Prompt
from rich.table import Table

import time

from . import __version__
from .generator import generate
from .interactive import run_interactive
from .profile import Profile
from .session import Session, clear_session, humanize_age
from .stats import analyze
from .ui import arrow_select


console = Console()


BANNER = r"""
 __        _____  ____  ____   ___  ____ _____
 \ \      / / _ \|  _ \|  _ \ / _ \/ ___|_   _|
  \ \ /\ / / | | | |_) | | | | | | \___ \ | |
   \ V  V /| |_| |  _ <| |_| | |_| |___) || |
    \_/\_/  \___/|_| \_\____/ \___/|____/ |_|
"""


def _print_banner() -> None:
    console.print(f"[bold cyan]{BANNER}[/bold cyan]")
    console.print(
        f"[dim]WORDOST {__version__} — successeur moderne de CUPP. "
        f"Usage autorisé uniquement.[/dim]\n"
    )


def _print_stats(words: list, output_path: Path) -> None:
    stats = analyze(words)
    if stats.total == 0:
        console.print("[red]Aucun mot généré. Profil trop vide ?[/red]")
        return

    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column(style="cyan", no_wrap=True); table.add_column()
    table.add_row("Total", f"[bold]{stats.total:,}[/bold] mots")
    table.add_row("Longueur", f"min {stats.length_min} / avg {stats.length_avg:.1f} / max {stats.length_max}")
    table.add_row("Avec chiffre", f"{stats.has_digit:,} ({100*stats.has_digit/stats.total:.1f}%)")
    table.add_row("Avec majuscule", f"{stats.has_upper:,} ({100*stats.has_upper/stats.total:.1f}%)")
    table.add_row("Avec spécial", f"{stats.has_special:,} ({100*stats.has_special/stats.total:.1f}%)")
    table.add_row("Conforme politique 8+/upper+digit+special",
                  f"{stats.policy_compliant:,} ({100*stats.policy_compliant/stats.total:.1f}%)")
    table.add_row("Fichier", str(output_path))
    console.print(Panel(table, title="[green]Statistiques[/green]", border_style="green"))

    dist_table = Table(title="Distribution des longueurs", show_header=True, header_style="bold magenta")
    dist_table.add_column("Longueur", justify="right")
    dist_table.add_column("Compte", justify="right")
    dist_table.add_column("%", justify="right")
    for length in sorted(stats.length_distribution.keys()):
        count = stats.length_distribution[length]
        pct = 100 * count / stats.total
        bar = "█" * max(1, int(pct / 2))
        dist_table.add_row(str(length), f"{count:,}", f"{pct:5.1f}% {bar}")
    console.print(dist_table)

    sample_table = Table(title="Échantillon (10 premiers + 10 répartis)",
                         show_header=True, header_style="bold magenta")
    sample_table.add_column("#", justify="right")
    sample_table.add_column("Premier"); sample_table.add_column("Réparti")
    for i in range(max(len(stats.sample_top), len(stats.sample_random))):
        a = stats.sample_top[i] if i < len(stats.sample_top) else ""
        b = stats.sample_random[i] if i < len(stats.sample_random) else ""
        sample_table.add_row(str(i + 1), a, b)
    console.print(sample_table)


def _write_wordlist(words: list, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(words))
        if words:
            f.write("\n")


def _resolve_output_path(cli_output: Optional[str], profile: Profile) -> Path:
    """Priority: explicit --output flag > profile.output_filename > <name>.txt default.
    The profile.output_filename is always relative to wordlists/."""
    if cli_output:
        return Path(cli_output)
    if profile.output_filename:
        return Path("wordlists") / profile.output_filename
    return Path("wordlists") / f"{profile.target.name or 'target'}.txt"


def _run_generation(profile: Profile, output: Path, no_stats: bool) -> None:
    with Progress(SpinnerColumn(),
                  TextColumn("[progress.description]{task.description}"),
                  transient=True, console=console) as progress:
        task = progress.add_task("Génération en cours...", total=None)
        words = generate(profile)
        progress.update(task, description=f"Écriture de {len(words):,} mots...")
        _write_wordlist(words, output)

    abs_path = output.resolve()
    console.print(Panel(
        f"[green]✓[/green] [bold]{len(words):,} mots[/bold] générés\n\n"
        f"[dim]Emplacement :[/dim]\n"
        f"  [bold cyan]{abs_path}[/bold cyan]\n\n"
        f"[dim]Ouvrir / inspecter :[/dim]\n"
        f"  [white]less[/white] [yellow]{output}[/yellow]\n"
        f"  [white]head -20[/white] [yellow]{output}[/yellow]\n"
        f"  [white]wc -l[/white]   [yellow]{output}[/yellow]",
        title="[bold green]Wordlist prête[/bold green]",
        border_style="green",
    ))
    if not no_stats:
        _print_stats(words, output)


def _offer_resume(session: Session) -> bool:
    """Offer to resume a previous interactive session.
    Returns True if a resume was launched (caller should exit), False otherwise.
    """
    age = humanize_age(time.time() - session.saved_at)
    target = session.profile.target.name or "(inconnu)"
    mode_label = {"short": "Wordlist Rapide",
                  "detailed": "Wordlist Complète"}.get(session.preset_mode, "session")

    console.print(Panel(
        f"Une [bold]{mode_label}[/bold] est en cours pour "
        f"[bold]{target}[/bold]\n"
        f"interrompue il y a [dim]{age}[/dim] — "
        f"reprise possible à l'étape [bold]{session.step_index + 1}[/bold].",
        title="[yellow]Session précédente détectée[/yellow]",
        border_style="yellow",
    ))

    options = [
        ("Reprendre la session",                       "resume"),
        ("Recommencer (supprimer la session)",         "fresh"),
        ("Ignorer cette fois (garder pour plus tard)", "ignore"),
    ]
    answer = arrow_select(console, "Que faire ?", options, default_value="resume")

    if answer == "resume":
        _do_interactive(profile=session.profile,
                        preset_mode=session.preset_mode,
                        start_step=session.step_index)
        return True
    if answer == "fresh":
        clear_session()
        console.print("[dim]Session précédente supprimée.[/dim]")
    return False


def _show_main_menu(ctx: click.Context) -> None:
    """Menu principal — propose la reprise si une session existe, sinon 3 modes + Quitter."""
    session = Session.load()
    if session and _offer_resume(session):
        return

    while True:
        options = [
            ("Wordlist Rapide   — formulaire allégé, ~milliers de mots",          "quick"),
            ("Wordlist Complète — combinatoire agressive, jusqu'à millions",      "full"),
            ("Autre             — profil sauvegardé, améliorer, stats, aide…",   "other"),
            ("Quitter",                                                           "quit"),
        ]
        answer = arrow_select(console, "Que veux-tu faire ?", options, default_value="quick")
        if answer in (None, "quit"):
            console.print("[dim]À plus.[/dim]")
            return
        if answer == "quick":
            _do_interactive(preset_mode="short")
            return
        if answer == "full":
            _do_interactive(preset_mode="detailed")
            return
        if answer == "other":
            if _show_other_menu(ctx):
                return
            # else loop: user picked Retour, re-show main menu


def _show_other_menu(ctx: click.Context) -> bool:
    """Sous-menu pour les commandes secondaires. Retourne True si une commande
    a été exécutée (le programme doit s'arrêter), False si l'utilisateur veut
    revenir au menu principal."""
    options = [
        ("Générer   — depuis un profil sauvegardé (YAML/JSON)", "generate"),
        ("Améliorer — enrichir une wordlist existante",         "improve"),
        ("Stats     — analyser une wordlist existante",         "stats"),
        ("Aide      — afficher l'aide CLI complète",            "help"),
        ("← Retour au menu principal",                          "back"),
    ]
    answer = arrow_select(console, "Autre…", options, default_value="generate")
    if answer in (None, "back"):
        return False
    if answer == "generate":
        path = Prompt.ask("Chemin du profil (YAML/JSON)").strip()
        if path:
            ctx.invoke(cmd_generate, profile_path=path)
    elif answer == "improve":
        path = Prompt.ask("Chemin de la wordlist à enrichir").strip()
        if path:
            ctx.invoke(cmd_improve, wordlist_path=path)
    elif answer == "stats":
        path = Prompt.ask("Chemin de la wordlist à analyser").strip()
        if path:
            ctx.invoke(cmd_stats, wordlist_path=path)
    elif answer == "help":
        click.echo(ctx.get_help())
    return True


@click.group(invoke_without_command=True)
@click.option("--quiet", "-q", is_flag=True, help="Ne pas afficher la bannière.")
@click.version_option(__version__, prog_name="wordost")
@click.pass_context
def cli(ctx: click.Context, quiet: bool) -> None:
    """WORDOST — générateur de wordlists ciblées (successeur de CUPP)."""
    ctx.ensure_object(dict)
    ctx.obj["quiet"] = quiet
    if not quiet and ctx.invoked_subcommand != "version":
        _print_banner()
    if ctx.invoked_subcommand is None:
        _show_main_menu(ctx)


def _do_interactive(
    profile: Optional[Profile] = None,
    *,
    preset_mode: Optional[str] = None,
    start_step: int = 0,
    output: Optional[str] = None,
    profile_out: Optional[str] = None,
    no_stats: bool = False,
) -> None:
    """Run the interactive flow + generation. Shared by `cmd_interactive`
    (Click entry) and `_offer_resume` (session restore)."""
    final = run_interactive(console, profile, preset_mode=preset_mode, start_step=start_step)
    if not final:
        return
    out_path = _resolve_output_path(output, final)
    if profile_out:
        final.save(Path(profile_out))
        console.print(f"[green]✓[/green] Profil sauvegardé: {profile_out}")
    _run_generation(final, out_path, no_stats)
    clear_session()


@cli.command("interactive", help="Construire un profil en mode interactif, puis générer.")
@click.option("-o", "--output", default=None,
              help="Chemin du fichier de sortie. Défaut: wordlists/<prénom>.txt")
@click.option("-p", "--profile-out", default=None,
              help="Sauver le profil dans ce fichier (JSON ou YAML).")
@click.option("--from-profile", type=click.Path(exists=True), default=None,
              help="Pré-charger un profil existant pour le modifier.")
@click.option("--mode", type=click.Choice(["short", "detailed"]), default=None,
              help="Pré-sélectionner le mode (saute la question dans le formulaire).")
@click.option("--no-stats", is_flag=True, help="Ne pas afficher les statistiques.")
def cmd_interactive(output: Optional[str], profile_out: Optional[str],
                    from_profile: Optional[str], mode: Optional[str],
                    no_stats: bool) -> None:
    profile = Profile.load(Path(from_profile)) if from_profile else None
    if from_profile:
        console.print(f"[dim]Profil pré-chargé depuis {from_profile}[/dim]")
    _do_interactive(profile=profile, preset_mode=mode,
                    output=output, profile_out=profile_out, no_stats=no_stats)


@cli.command("generate", help="Générer directement depuis un profil sauvegardé.")
@click.argument("profile_path", type=click.Path(exists=True))
@click.option("-o", "--output", default=None)
@click.option("--mode", type=click.Choice(["short", "detailed"]), default=None,
              help="Surcharger le mode défini dans le profil.")
@click.option("--no-stats", is_flag=True)
def cmd_generate(profile_path: str, output: Optional[str],
                 mode: Optional[str], no_stats: bool) -> None:
    profile = Profile.load(Path(profile_path))
    if mode:
        profile.options.mode = mode
    out_path = _resolve_output_path(output, profile)
    _run_generation(profile, out_path, no_stats)


@cli.command("improve", help="Améliorer une wordlist existante en y appliquant les mutations WORDOST.")
@click.argument("wordlist_path", type=click.Path(exists=True))
@click.option("-o", "--output", default=None,
              help="Défaut: <wordlist>.wordost.txt")
@click.option("--leet/--no-leet", default=True)
@click.option("--decorations/--no-decorations", default=True)
@click.option("--numeric/--no-numeric", default=True)
def cmd_improve(wordlist_path: str, output: Optional[str],
                leet: bool, decorations: bool, numeric: bool) -> None:
    from .config import COMMON_DECORATIONS, COMMON_NUMERIC_SUFFIXES
    from .patterns import expand_base_tokens

    wl_path = Path(wordlist_path)
    out = Path(output) if output else wl_path.with_suffix(wl_path.suffix + ".wordost.txt")
    raw_tokens = []
    with wl_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            tok = line.strip()
            if tok:
                raw_tokens.append(tok)
    console.print(f"[dim]Source: {len(raw_tokens):,} tokens[/dim]")

    bases = expand_base_tokens(raw_tokens, leet=leet, reverse=False)
    final = list(bases)
    if numeric:
        final.extend(b + s for b in bases for s in COMMON_NUMERIC_SUFFIXES)
    if decorations:
        final.extend(b + d for b in bases for d in COMMON_DECORATIONS)

    seen, dedup = set(), []
    for w in final:
        if w not in seen:
            seen.add(w); dedup.append(w)
    _write_wordlist(dedup, out)
    console.print(f"[green]✓[/green] Wordlist enrichie: [bold]{out}[/bold] "
                  f"({len(dedup):,} mots)")
    _print_stats(dedup, out)


@cli.command("stats", help="Analyser une wordlist existante.")
@click.argument("wordlist_path", type=click.Path(exists=True))
def cmd_stats(wordlist_path: str) -> None:
    wl = Path(wordlist_path)
    with wl.open("r", encoding="utf-8", errors="ignore") as f:
        words = [line.strip() for line in f if line.strip()]
    _print_stats(words, wl)


@cli.command("version")
def cmd_version() -> None:
    click.echo(f"wordost {__version__}")


if __name__ == "__main__":
    cli()
