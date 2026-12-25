"""The example settings the tests stand on (tests/settings-example.toml)."""

import tempfile
from pathlib import Path

from ear.cards import DECLARE
from ear.settings import Settings, read, settings_path

EXAMPLE = (Path(__file__).resolve().parent / "settings-example.toml").read_text(encoding="utf-8")


def write_settings(data_root: str | Path, text: str = EXAMPLE) -> None:
    path = settings_path(data_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fill_cards(home: str | Path, address: str | None) -> None:
    """Under `home`, the slot command answering `address`; None where nothing fills the card slot."""
    path = Path(home) / DECLARE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + (f"echo {address}\n" if address else "exit 3\n"), encoding="utf-8")
    path.chmod(0o755)


def example_settings() -> Settings:
    with tempfile.TemporaryDirectory() as root:
        write_settings(root)
        return read(root)
