"""The road to a node: the hub console's upload and exec (docs/design.md, 「Where it listens」).

The console carries a whole file and runs one command on a node of the hub kind, named as the card
master granted it. No shell is built from a caller's words: the tool hands the console an argv list,
and the only path it makes up is the name of the copy it carries, taken from the file's content.
Every transfer and every command runs until the console ends it: nothing here ends one on time.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from .said import with_detail
from .settings import Settings

# How much of a failed run's standard error an answer carries.
TAIL_LINES = 8


class NodeError(Exception):
    """The node could not be reached, a file could not be carried, or a command could not be run."""


def tail(said: str) -> str:
    """The last lines of what a program wrote, for an answer that names its failure."""
    kept = [line for line in said.strip().splitlines() if line.strip()]
    return "\n".join(kept[-TAIL_LINES:])


def _console(settings: Settings) -> list[str]:
    return [settings.hub.bun, settings.hub.console]


def _named(node_name: str) -> str:
    if not isinstance(node_name, str) or not node_name.strip():
        raise NodeError("no node was named to reach")
    return node_name.strip()


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except OSError as why:
        raise NodeError(f"the hub console could not be run: {why}") from why


def _failed(sentence: str, ran: subprocess.CompletedProcess) -> NodeError:
    """A command that ran and failed, named by its last words, or by its exit where it said none."""
    said = tail(ran.stderr) or tail(ran.stdout)
    return NodeError(with_detail(sentence, said) if said else f"{sentence} (exit {ran.returncode})")


def inbox(settings: Settings) -> str:
    """The node's folder for carried files."""
    return f"{settings.place.root}/in"


def exec_on_node(
    settings: Settings,
    node_name: str,
    words: list[str],
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    """One command on the named node, run as long as it takes, its output kept off the tool's own
    streams."""
    argv = _console(settings) + ["exec", "-a", _named(node_name)]
    for key, value in (env or {}).items():
        argv += ["--env", f"{key}={value}"]
    argv += ["--", *words]
    return _run(argv)


def upload(settings: Settings, node_name: str, local: Path, remote: str) -> None:
    """Carry one file whole to the named node, and fail with its reason where it did not go."""
    argv = _console(settings) + ["upload", str(local), remote, "-a", _named(node_name)]
    ran = _run(argv)
    if ran.returncode != 0:
        raise _failed("the voice file could not be carried to the node", ran)


def carried_name(local: Path) -> str:
    """The name the copy takes on the node: the file's content, and a safe extension."""
    digest = hashlib.sha256()
    try:
        with local.open("rb") as file:
            for block in iter(lambda: file.read(1 << 20), b""):
                digest.update(block)
    except OSError as why:
        raise NodeError(f"the voice file {local} could not be read: {why}") from why
    suffix = local.suffix[1:].lower()
    extension = suffix if re.fullmatch(r"[a-z0-9]{1,8}", suffix) else "ogg"
    return f"{digest.hexdigest()}.{extension}"


def remote_copy(settings: Settings, name: str) -> str:
    """Where the copy stands on the node."""
    if not re.fullmatch(r"[0-9a-f]{64}\.[a-z0-9]{1,8}", name):
        raise NodeError(f"{name!r} is not a name this tool carries")
    return f"{inbox(settings)}/{name}"


def make_room(settings: Settings, node_name: str) -> None:
    """Make the node's folder for carried files, where it does not stand yet."""
    folder = inbox(settings)
    ran = exec_on_node(settings, node_name, ["mkdir", "-p", folder])
    if ran.returncode != 0:
        raise _failed(f"the node's folder {folder} could not be made", ran)


def remove_copy(settings: Settings, node_name: str, remote: str) -> None:
    """Take the copy off the node; a removal that fails leaves nothing of the answer undone."""
    try:
        exec_on_node(settings, node_name, ["rm", "-f", remote])
    except NodeError:
        pass
