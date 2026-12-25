"""Who gives cards on this system: whatever fills the slot `agency/cards` (bmo-app-sdk's `docs/slots.md`)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .identity import IDENTITY_FILE
from .master import DemandError, Unreached

SLOT = "agency/cards"
# The command that answers who fills a slot, under the key of the namespace asking, from the home folder.
DECLARE = ".local/share/bmo-app/deploy/bin/bmo-app-declare"
# Its exit where nothing fills the slot.
UNFILLED = 3


def filler(data_root: str | Path) -> str | None:
    """The address of whatever fills the slot, read now; None where nothing does."""
    command = [str(Path.home() / DECLARE), "slot", SLOT, "--namespace", "ear"]
    try:
        ran = subprocess.run(
            command, env=dict(os.environ, BMO_DATA_DIR=str(data_root)), capture_output=True, text=True
        )
    except OSError as why:
        raise DemandError(f"who fills {SLOT} cannot be asked: {why}") from why
    if ran.returncode == UNFILLED:
        return None
    if ran.returncode != 0:
        if not (Path(data_root) / IDENTITY_FILE).is_file():
            raise DemandError(f"ear has no key at {IDENTITY_FILE}, so who fills {SLOT} cannot be asked")
        raise Unreached(f"who fills {SLOT} could not be read: {ran.stderr.strip()}")
    return ran.stdout.strip().rstrip("/")
