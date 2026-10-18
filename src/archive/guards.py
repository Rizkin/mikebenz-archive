"""Download guardrails as code (D-009 admission control, D-011 format, Gate B).

These were prose-only rules; every download path must call them.
"""

from __future__ import annotations

import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# D-011: lowest available quality (worst video+audio, else worst combined).
DOWNLOAD_FORMAT = "wv*+wa/w"

# D-009 (provisional until Gate B sets the real budget from measured sizes).
MIN_FREE_BYTES = 50 * 1024**3
MIN_FREE_FRACTION = 0.15

# The operator creates this file to give the Gate B "go" for historical batches.
GATE_B_APPROVAL = PROJECT_ROOT / "GATE_B_APPROVED"


class DownloadBlocked(RuntimeError):
    """A guardrail refused the download."""


def check_admission(
    dest_dir: Path | str,
    *,
    min_free_bytes: int = MIN_FREE_BYTES,
    min_free_fraction: float = MIN_FREE_FRACTION,
) -> None:
    """Refuse when free space at the destination is < 50 GB or < 15% of the drive."""
    dest = Path(dest_dir)
    while not dest.exists() and dest != dest.parent:
        dest = dest.parent
    usage = shutil.disk_usage(dest)
    if usage.free < min_free_bytes:
        raise DownloadBlocked(
            f"admission: {usage.free / 1024**3:.1f} GB free < {min_free_bytes / 1024**3:.0f} GB floor")
    if usage.free < min_free_fraction * usage.total:
        raise DownloadBlocked(
            f"admission: {usage.free / usage.total:.0%} free < {min_free_fraction:.0%} of drive")


def require_gate_b(approval: Path | str | None = None) -> None:
    """Historical batches need the operator's explicit go (marker file)."""
    approval = Path(approval or GATE_B_APPROVAL)
    if not approval.exists():
        raise DownloadBlocked(
            f"Gate B: no operator approval ({approval.name} missing); "
            "batch downloads are not allowed")
