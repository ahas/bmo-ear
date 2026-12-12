"""Ear's identity key, and how a unit is asked under it (docs/design.md, 「The key it calls under」)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

# The key under the data root, which the deployment makes.
IDENTITY_FILE = "env/identity/ear.token"

_REFUSED = (401, 403)


def _said_to_log(line: str) -> None:
    print(f"ear: {line}", file=sys.stderr, flush=True)


def _key(data_root: str | Path) -> str | None:
    try:
        return (Path(data_root) / IDENTITY_FILE).read_text(encoding="utf-8").strip() or None
    except (OSError, UnicodeDecodeError):
        return None


class Identity:
    """The key one call asks one unit under, where the data root holds one."""

    def __init__(self, data_root: str | Path | None, unit: str, said: Callable[[str], None] = _said_to_log):
        self.key = None if data_root is None else _key(data_root)
        self.unit = unit
        self.said = said
        self._told = False

    def ask(
        self, send: Callable[[str | None], tuple[int, bytes]], old: str | None = None
    ) -> tuple[int, bytes]:
        """`send(bearer)` under the key and, where that is answered 401 or 403, once more under `old`, the
        credential the call stands under without a key, or none; the second answer stands."""
        if self.key is None:
            return send(old)
        status, read = send(self.key)
        if status not in _REFUSED:
            return status, read
        if not self._told:
            self.said(f"{self.unit} refused the key; asked again without it")
            self._told = True
        return send(old)
