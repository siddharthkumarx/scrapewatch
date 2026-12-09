"""Where the battle's private data lives: the vault (docs/battle.md, "Public and private").

Per-site data (the site list, the candidates, review labels, per-site results and the review
queue) never enters this public repository. It lives in a private repository, checked out
by the weekly workflow (and by a maintainer) next to this one; its folder for this project
holds::

    sites.yaml        the site list (hosts, plans, robots and Terms results)
    candidates.yaml   the candidates the survey reads
    labels.yaml       review labels
    results/<run>/    metrics.json (full) and sites/<host>.json per run
    review/<run>/     the review queue of a run (text excerpts of at most 300 characters)
    staging/<id>/     shard outputs of a workflow run, until the run is published

The folder is ``$BATTLE_VAULT_DIR``, else ``vault/scrapewatch`` in this checkout (``vault/``
is git-ignored). Code that needs the vault fails closed when it is missing.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "vault" / "scrapewatch"


def vault_dir() -> Path:
    env = os.environ.get("BATTLE_VAULT_DIR")
    return Path(env) if env else DEFAULT


def have_vault() -> bool:
    return (vault_dir() / "sites.yaml").is_file()


def require() -> Path:
    """The vault folder; stops with an error when it is not checked out (fail closed)."""
    d = vault_dir()
    if not (d / "sites.yaml").is_file():
        raise SystemExit(
            f"battle vault not found at {d} (set BATTLE_VAULT_DIR or check it out at vault/)"
        )
    return d


def sites_file() -> Path:
    return vault_dir() / "sites.yaml"


def candidates_file() -> Path:
    return vault_dir() / "candidates.yaml"


def labels_file() -> Path:
    return vault_dir() / "labels.yaml"


def results_dir() -> Path:
    return vault_dir() / "results"


def review_dir() -> Path:
    return vault_dir() / "review"
