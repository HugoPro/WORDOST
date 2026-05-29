# WORDOST

> Successeur moderne de **CUPP** — générateur de wordlists ciblées pour pentest et CTF.
> Réécrit en Python propre avec une CLI Click + Rich confortable.

WORDOST garde l'idée centrale de CUPP (construire un dictionnaire à partir d'un
profil cible) et corrige ses limites principales :

- ✅ **CLI moderne** Click + Rich (couleurs propres sous Windows, panneaux, tables, progress).
- ✅ **Mode interactif avec back navigation** — `<` à n'importe quelle question revient à la précédente.
- ✅ **Deux modes de wordlist** : `short` (focus, ~milliers) et `detailed` (combinatoire agressive).
- ✅ **Profils sauvegardables** en YAML/JSON, rejouables et modifiables.
- ✅ **Patterns modernes** : keyboard walks (`azerty`, `qwerty`, `1qaz2wsx`), suffixes numériques, années courantes, top-passwords des fuites, leet speak full + voyelles, décorations (`!`, `!@#`, `!!`).
- ✅ **Presets de longueur et de caractères spéciaux** (`short`, `medium`, `long`, `policy`, `custom`).
- ✅ **Statistiques** : distribution de longueurs, % conforme à une politique courante, échantillons.
- ✅ **OSINT stub local** — dérive des usernames probables (`prenom.nom`, `pnom`, …) sans appel réseau. Voir la note légale.
- ✅ **Améliorer une wordlist existante** (`improve`) — applique les mutations WORDOST à un fichier existant.

CUPP original reste dans le dossier `CUPP/` à titre de référence.

## Installation

```powershell
# Depuis le dossier WORDOST/
pip install -e .
```

Ou sans installer :

```powershell
pip install -r requirements.txt
python -m wordost --help
```

## Usage

### Mode interactif (recommandé pour les TP)

```powershell
python -m wordost interactive
```

À chaque question :
- Entrée vide → garde la valeur actuelle.
- `<` ou `back` → revient à la question précédente.
- `?` → affiche l'aide contextuelle.
- `quit` → abandonne.

Sauver le profil pour le réutiliser :

```powershell
python -m wordost interactive -p profiles/julie.yaml -o wordlists/julie.txt
```

### Génération depuis un profil sauvegardé

```powershell
python -m wordost generate examples/example_profile.yaml -o wordlists/julie.txt
python -m wordost generate examples/example_profile.yaml --mode detailed
```

### Améliorer une wordlist existante

```powershell
python -m wordost improve some_dict.txt -o improved.txt
```

### Statistiques sur une wordlist

```powershell
python -m wordost stats wordlists/julie.txt
```

## Structure du profil

Un profil YAML/JSON contient :

```yaml
target:    { name, nickname, birthdate }   # birthdate: DDMMYYYY
partner:   { name, nickname, birthdate }
children:  [ { name, nickname, birthdate }, ... ]
pets:      [...]
surname:   "..."
company:   "..."
sports:    [...]
keywords:  [...]
options:
  mode: short | detailed
  length_preset / length_min / length_max
  special_chars_preset / special_chars
  years_preset / years
  leet, add_numeric_suffixes, add_decorations
  add_keyboard_walks, add_top_bases, reverse_words
```

Voir `examples/example_profile.yaml`.

## Modes de génération

| Mode | Combinatoire | Volume typique | Quand l'utiliser |
|---|---|---|---|
| `short` | tokens + années + suffixes numériques + chars spéciaux, sans bigrammes de bases | ~quelques milliers à ~30k | TP rapide, online bruteforce ciblé |
| `detailed` | tout `short` + bigrammes de bases + séparateurs `_ . -` + base+num+spécial + spécial+base+année | jusqu'à centaines de milliers / millions | crack offline, audit complet |

## Note légale

WORDOST est conçu pour des **tests d'intrusion autorisés**, des **CTF**, et des
**TP encadrés**. L'usage contre une cible sans autorisation écrite est illégal
dans la plupart des juridictions (en France : art. 323-1 et suivants du Code pénal).

Le module OSINT livré est volontairement un **stub local** : il ne contacte aucun
réseau social ni base de fuites. Pour brancher Sherlock / Holehe / HIBP, le
faire **explicitement et au cas par cas**, avec l'autorisation du commanditaire.

## Licence

GPL-3.0-or-later — comme CUPP. Voir `CUPP/LICENSE`.
