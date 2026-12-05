"""rhca status's checkout lines, against a throwaway git repo and remote."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from robinhood_crypto_agent import checkout

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def commit(repo: Path, msg: str) -> None:
    git(repo, "commit", "--allow-empty", "-q", "-m", msg)


@pytest.fixture
def clones(tmp_path: Path) -> tuple[Path, Path]:
    """An upstream repo on main and a clone of it (the 'running checkout')."""
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    commit(upstream, "one")
    live = tmp_path / "live"
    subprocess.run(["git", "clone", "-q", str(upstream), str(live)], check=True)
    return upstream, live


def test_up_to_date_checkout_is_not_stale(clones):
    _, live = clones
    line = checkout.describe_checkout(live)[0]
    assert f"HEAD {git(live, 'rev-parse', '--short', 'HEAD')}" in line
    assert "up to date with origin/main" in line
    assert "stale" not in line


def test_behind_counts_only_what_the_last_fetch_saw(clones):
    upstream, live = clones
    commit(upstream, "two")
    commit(upstream, "three")
    # Not fetched yet: no network call, so it cannot know.
    assert "up to date" in checkout.describe_checkout(live)[0]

    git(live, "fetch", "-q", "origin")
    before = git(live, "rev-parse", "HEAD")
    line = checkout.describe_checkout(live)[0]
    assert "2 commits behind origin/main" in line
    assert "stale: merged fixes are not live" in line
    assert git(live, "rev-parse", "HEAD") == before  # read-only: nothing pulled


def test_no_origin_main_and_no_repo(clones, tmp_path):
    _, live = clones
    git(live, "remote", "remove", "origin")
    assert "origin/main not known here" in checkout.describe_checkout(live)[0]
    assert "unknown" in checkout.describe_checkout(tmp_path / "nowhere")[0]


def test_drift_gate_line_reports_the_installed_code():
    gate_line = checkout.describe_checkout(Path("."))[1]
    assert checkout.drift_gate_is_ask_to_ask()  # this branch carries PR #45
    assert "ask-to-ask" in gate_line
