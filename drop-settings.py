#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["tomlkit>=0.13,<1"]
# ///
"""Takes out of the settings file the tables this release no longer reads, keeping a copy beside it."""

import shutil
import sys
from pathlib import Path

import tomlkit


def main(path: Path, tables: list[str]) -> None:
    if not path.exists():
        return
    target = path.resolve()
    held = tomlkit.parse(target.read_text(encoding="utf-8"))
    dropped = [table for table in tables if held.pop(table, None) is not None]
    if not dropped:
        return
    writing = target.with_suffix(".writing")
    # Each copy first, so both files keep the mode the settings stood in.
    shutil.copy2(target, target.with_suffix(".toml.before-drop"))
    shutil.copy2(target, writing)
    writing.write_text(tomlkit.dumps(held), encoding="utf-8")
    writing.replace(target)
    print(f"taken out of {path}: {', '.join(dropped)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
