"""Small Git identity record captured before an SF4 evidence writer mutates outputs."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def source_tree_identity(repo_root: Path, declared_commit: str) -> dict[str, object]:
    """Return exact HEAD and clean/dirty state without embedding local filenames."""

    root = repo_root.resolve()
    head = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    status = subprocess.run(
        ("git", "status", "--porcelain=v1", "--untracked-files=all"),
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    entries = tuple(line for line in status.splitlines() if line)
    return {
        "declared_code_commit": declared_commit,
        "head_commit": head,
        "head_matches_declared_commit": head == declared_commit,
        "worktree_clean_before_output_write": not entries,
        "dirty_entry_count": len(entries),
        "porcelain_sha256": hashlib.sha256(status.encode("utf-8")).hexdigest(),
    }


__all__ = ["source_tree_identity"]
