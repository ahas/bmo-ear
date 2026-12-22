"""The example settings the tests stand on (tests/settings-example.toml)."""

import tempfile
from pathlib import Path

from ear.settings import Settings, read, settings_path

EXAMPLE = (Path(__file__).resolve().parent / "settings-example.toml").read_text(encoding="utf-8")


def write_settings(data_root: str | Path, text: str = EXAMPLE) -> None:
    path = settings_path(data_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def example_settings() -> Settings:
    with tempfile.TemporaryDirectory() as root:
        write_settings(root)
        return read(root)
