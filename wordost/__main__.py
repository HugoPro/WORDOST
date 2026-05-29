"""Entry point for `python -m wordost` and `python wordost/`.

Order matters here:
  1. Make the package importable when called without -m (sys.path tweak).
  2. Verify/auto-install runtime prerequisites (click, rich, pyyaml, questionary)
     — done BEFORE importing wordost.cli, which uses those libraries.
  3. Import and dispatch to the Click CLI.
"""

import sys
from pathlib import Path

_parent = str(Path(__file__).resolve().parent.parent)
if _parent not in sys.path:
    sys.path.insert(0, _parent)

from wordost.prereq import check_prerequisites

check_prerequisites()

from wordost.cli import cli

if __name__ == "__main__":
    cli()
