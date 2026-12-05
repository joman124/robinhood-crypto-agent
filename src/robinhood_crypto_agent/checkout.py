"""``rhca status`` lines saying whether the running code is what main holds.

rhca runs from an editable install, so a fix merged to origin/main is not
live until the owner pulls it into this checkout and restarts the loop.
Read-only: it compares HEAD with the origin/main ref from the last fetch and
never fetches, pulls or touches the working tree.
"""

from __future__ import annotations

import inspect
import subprocess
from pathlib import Path

from .execution.gate import ApprovalGate

# src/robinhood_crypto_agent/checkout.py -> the repo root of the running install.
INSTALL_ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = "origin/main"


def _git(repo: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def drift_gate_is_ask_to_ask() -> bool:
    """True when the installed ApprovalGate._check_drift compares the live
    quote's same-side price (ask for a buy) rather than the mid."""
    return "price_for(" in inspect.getsource(ApprovalGate._check_drift)


def describe_checkout(repo: Path = INSTALL_ROOT) -> list[str]:
    head = _git(repo, "rev-parse", "--short", "HEAD")
    if head is None:
        line = f"checkout       : unknown -- {repo} is not a readable git checkout"
    else:
        behind = _git(repo, "rev-list", "--count", f"HEAD..{UPSTREAM}")
        if behind is None:
            line = f"checkout       : HEAD {head}; {UPSTREAM} not known here (never fetched?)"
        elif behind == "0":
            line = f"checkout       : HEAD {head}; up to date with {UPSTREAM} as of the last fetch"
        else:
            line = (
                f"checkout       : HEAD {head}; {behind} commits behind {UPSTREAM} "
                "as of the last fetch -- stale: merged fixes are not live"
            )
    gate = "ask-to-ask" if drift_gate_is_ask_to_ask() else "ask-vs-mid (old gate)"
    return [line, f"drift gate     : installed _check_drift compares {gate}"]
