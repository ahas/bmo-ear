#!/usr/bin/env python3
"""The card master's adapter for the `ear` service (ear.card.toml).

The master runs one verb here, from the folder this file stands in, and reads the last line as JSON.
Each verb acts on the node the master names in it, reached through the hub console under that name;
the settings name no node. `install` puts this repository's node program and a virtual environment with
`faster-whisper` on the node and warms the model's weights; `health` says whether that environment
reads; the service has no resident process, so `start` and `stop` say what stands without starting
anything.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ear.node import NodeError, exec_on_node, inbox, tail, upload
from ear.settings import SettingsError, machine_data_root, read

HERE = Path(__file__).resolve().parent


def say(fields: dict, code: int = 0) -> int:
    print(json.dumps(fields, sort_keys=True), flush=True)
    return code


def install(settings, node: str) -> tuple[bool, str]:
    root = settings.place.root
    made = exec_on_node(settings, node, ["mkdir", "-p", inbox(settings)])
    if made.returncode != 0:
        return False, f"the node's folders could not be made: {tail(made.stderr) or tail(made.stdout)}"

    for name in ("ear-transcribe.py", "ear-health.py", "requirements.txt"):
        upload(settings, node, HERE / "node" / name, f"{root}/{name}")

    venv = f"{root}/.venv"
    python = settings.place.python
    if exec_on_node(settings, node, ["test", "-x", python]).returncode != 0:
        made = exec_on_node(settings, node, [settings.place.uv, "venv", "--python", "3", venv])
        if made.returncode != 0:
            return False, f"the virtual environment could not be made: {tail(made.stderr)}"

    installed = exec_on_node(
        settings,
        node,
        [settings.place.uv, "pip", "install", "--quiet", "--python", python,
         "--system-certs", "-r", f"{root}/requirements.txt"],
    )
    if installed.returncode != 0:
        return False, f"faster-whisper could not be installed: {tail(installed.stderr)}"

    warmed = exec_on_node(settings, node, [python, f"{root}/ear-health.py", "--warm", settings.engine.model])
    if warmed.returncode != 0:
        return False, f"the model's weights could not be fetched: {tail(warmed.stderr) or tail(warmed.stdout)}"
    return True, "the node's environment and model stand"


def health(settings, node: str) -> tuple[bool, str]:
    ran = exec_on_node(settings, node, [settings.place.python, f"{settings.place.root}/ear-health.py"])
    if ran.returncode == 0:
        return True, "running"
    said = tail(ran.stderr) or tail(ran.stdout)
    return False, said or f"the environment check exited {ran.returncode}"


def main() -> int:
    parser = argparse.ArgumentParser(description="the ear service's card adapter")
    parser.add_argument("verb", choices=["install", "uninstall", "start", "stop", "health", "placed"])
    parser.add_argument("--node")
    parser.add_argument("--placed", default="")
    args = parser.parse_args()

    nodes = [name.strip() for name in args.placed.split(",") if name.strip()]
    if args.verb == "placed":
        return say({"ok": True, "state": "running", "nodes": nodes})

    target = (args.node or "").strip()
    if not target:
        return say(
            {"ok": False, "node": args.node, "state": "failing", "detail": "the adapter was given no node"},
            1,
        )

    try:
        settings = read(machine_data_root())
    except SettingsError as why:
        return say({"ok": False, "node": target, "state": "failing", "detail": str(why)}, 1)

    try:
        if args.verb == "install":
            ok, detail = install(settings, target)
            if not ok:
                return say({"ok": False, "node": target, "state": "failing", "detail": detail}, 1)
            return say({"ok": True, "node": target, "state": "running", "detail": "installed",
                        "nodes": nodes})

        if args.verb in ("start", "health"):
            ok, detail = health(settings, target)
            return say(
                {"ok": ok, "node": target, "state": "running" if ok else "failing", "detail": detail},
                0 if ok else 1,
            )

        if args.verb == "stop":
            return say({"ok": True, "node": target, "state": "stopped", "detail": "no process stands"})

        return say({"ok": True, "node": target, "state": "stopped",
                    "detail": "the installation stays on the node"})
    except NodeError as why:
        return say({"ok": False, "node": target, "state": "failing", "detail": str(why)}, 1)


if __name__ == "__main__":
    sys.exit(main())
