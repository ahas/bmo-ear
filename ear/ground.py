"""Whom one call of the listening tool may open a path of this machine beneath (docs/design.md,
「Whose file it hears」).

A call acting for an account that is not the platform administrator's hears a voice file only from that
account's own folders: the path it names is opened beneath one of the folders the receiver answers for it, so
nothing outward is followed, a link laid inside a folder leads nowhere out and `..` climbs nothing. What the
call carries to the node is the place that opened file stands at, so the file judged and the file heard are
one. A path beyond that ground is refused in one sentence that says nothing of whether the file stands.

A call keeps the machine whole, and names a path the tool reads as it always did, where the record acts for no
account, where it carries the job runner's marker, and where the receiver answers the platform administrator's
account.

The rule is the one every tool that takes a path of this machine stands on. This repository reaches no other
repository's code, so the opening itself is read again here, on the standard library alone: the ground folder is
opened and held and the rest of the way walked from it, every step refusing a link. The folders are never taken
from the call, and a ground that cannot be read refuses the call rather than reaching the machine.
"""

from __future__ import annotations

import errno
import http.client
import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .identity import Identity

# The turn variable naming the supervisor the turn is, which the receiver answers a ground for.
AGENT_VARIABLE = "BMO_RUN_AGENT"

# The job runner's marker: a run carrying it is the deployment's own hand and keeps the machine whole.
JOB_VARIABLE = "BMO_TASK_LOCKED"

# Where a call finds the receiver when its record and environment name nothing: this file under the data root,
# which the receiver writes as it is deployed.
RECEIVER_FILE = "env/receiver.env"
RECEIVER_ADDRESS = "RECEIVER_ADDRESS"
RECEIVER_TOKEN = "RECEIVER_TOKEN"

# The one sentence answering every path the caller's ground does not reach. It says nothing of the file, so a
# file that stands and one that does not are answered alike, and so is a path led out by a link.
OUTSIDE = "path-outside: the path is not one of the caller's own"

# What a call whose ground cannot be read is refused with. It names nothing of any file.
UNKNOWN = "ground-unknown"

# Why a step of the way is refused, by what the kernel said: a link followed out of the ground or a crossing of
# one of the machine's own borders is a path beyond it, answered so that nothing of the file shows through.
_BEYOND = {errno.ELOOP, errno.EXDEV}


class GroundError(Exception):
    """The call's ground could not be read, or the file it named stands beyond it."""


def account_of(session: dict) -> str | None:
    """The account the record acts for, as the tool host hands it: a number above zero, and none where the
    record names none, names one that is no number, or hands no record at all."""
    held = session.get("ownerAccount") if isinstance(session, dict) else None
    if isinstance(held, bool) or held is None:
        return None
    text = str(held).strip()
    if text.isdigit() and int(text) > 0:
        return text
    return None


def variable_of(session: dict, name: str) -> str | None:
    """One variable of the call: the record's own variables name it first, then the environment the host
    handed it."""
    held = session.get("variables") if isinstance(session, dict) else None
    from_record = held.get(name) if isinstance(held, dict) else None
    for candidate in (from_record, os.environ.get(name)):
        text = str(candidate).strip() if candidate is not None else ""
        if text:
            return text
    return None


def turn_variable(session: dict, name: str) -> str | None:
    """One variable of the turn: the run the resident program's place names, none for a person's turn, then
    the record's own variables and the environment."""
    labels = session.get("labels")
    place = labels.get("place") if isinstance(labels, dict) else None
    if isinstance(place, str) and place:
        try:
            run = json.loads((Path(place) / "run.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            run = None
        if isinstance(run, dict) and run.get("person") is not True:
            env = run.get("env")
            named = env.get(name) if isinstance(env, dict) else None
            if isinstance(named, str) and named.strip():
                return named.strip()
    return variable_of(session, name)


def env_file(path: Path) -> dict[str, str]:
    """The values of a `KEY=value` file, each line's key taken before its first `=` and its value after it as
    it stands: a value holding a `#`, a quote or a `$` is a token, not a directive, so nothing that interprets
    it is put over it. A file that does not stand names nothing."""
    try:
        read = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    kept = {}
    for line in read.splitlines():
        key, equals, value = line.partition("=")
        key = key.strip()
        if equals and key:
            kept[key] = value.strip()
    return kept


def receiver_of(session: dict, data_root: str | Path) -> tuple[str, str | None] | None:
    """The receiver's boundary, as a placed tool finds it: the record's variables, then the environment, then
    this file under the call's data root."""
    kept = env_file(Path(data_root) / RECEIVER_FILE)

    def named(name: str) -> str | None:
        from_call = variable_of(session, name)
        if from_call:
            return from_call
        from_file = str(kept.get(name) or "").strip()
        return from_file or None

    address = named(RECEIVER_ADDRESS)
    if address:
        return address, named(RECEIVER_TOKEN)
    return None


def acting_account(address: str, token: str | None, agent: str, identity: Identity) -> dict:
    """The receiver's answer for one supervisor: whose account it acts as and which folders are that account's
    own."""
    base = address.rstrip("/")
    asked = f"{base}/acting-account?supervisor={urllib.parse.quote(agent, safe='')}"

    def send(bearer: str | None) -> tuple[int, bytes]:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
        try:
            with urllib.request.urlopen(urllib.request.Request(asked, headers=headers)) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as why:
            return why.code, why.read()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as why:
            raise GroundError(f"{UNKNOWN}: the receiver did not answer: {why}") from why

    status, read = identity.ask(send, token)

    try:
        answered = json.loads(read.decode())
    except (ValueError, UnicodeDecodeError) as why:
        raise GroundError(f"{UNKNOWN}: the receiver answered no answer that reads: {why}") from why

    if 200 <= int(status) < 300:
        if not isinstance(answered, dict):
            raise GroundError(f"{UNKNOWN}: the receiver answered no answer that reads")
        return answered

    reason = answered.get("error") if isinstance(answered, dict) else None
    raise GroundError(f"{UNKNOWN}: the receiver answered {status}: {reason or 'no sentence'}")


def _fold(path_text: str) -> Path:
    """A path of this machine as far as its own words carry it, with every `.` dropped and every `..` taken off
    the name before it, never past the top. Nothing of the disk is asked, so no link is followed here and the
    words say the whole way the walk takes."""
    named = Path(path_text)
    parts: list[str] = []
    for part in named.parts[1:]:
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return Path(named.root, *parts)


def _open_beneath(held: int, steps: list[str]) -> int:
    """The file at the end of `steps`, opened from the held folder: each folder of the way is held in turn and
    every step refuses a link, so the walk never leaves the ground it started in. Every folder it came through
    is closed as it ends, whether the way came to a file or did not."""
    if not steps:
        raise OSError(errno.ENOENT, "nothing was named below the folder")
    held_on_the_way: list[int] = []
    try:
        at = held
        for step in steps[:-1]:
            at = os.open(step, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=at)
            held_on_the_way.append(at)
        return os.open(steps[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=at)
    finally:
        for one in reversed(held_on_the_way):
            os.close(one)


class Ground:
    """Whom one call reaches on this machine."""

    def __init__(self, folders: list[Path] | None):
        self._folders = folders

    @classmethod
    def whole_machine(cls) -> "Ground":
        """The standing of a call whose caller keeps the machine whole: a path is read where it stands, links
        and all, as it always was."""
        return cls(None)

    @classmethod
    def own(cls, folders: list[Path]) -> "Ground":
        """The standing of a call that reaches these folders and nothing else. A folder is answered whether or
        not it stands yet; the walk decides by holding it."""
        return cls(list(folders))

    @classmethod
    def of(cls, session: dict | None, data_root: str | Path) -> "Ground":
        """The standing of the call the record stands for, read for the call that names a file. The turn's
        supervisor and the job marker are read from the run the record's place names, then from the record's
        variables and the environment; the receiver is asked once, for that supervisor."""
        session = session if isinstance(session, dict) else {}
        if account_of(session) is None or turn_variable(session, JOB_VARIABLE):
            return cls.whole_machine()

        agent = turn_variable(session, AGENT_VARIABLE)
        if not agent:
            raise GroundError(
                f"{UNKNOWN}: the call acts for an account but names no supervisor's turn, so whose folders are "
                "its own cannot be read"
            )

        boundary = receiver_of(session, data_root)
        identity = Identity(data_root, "the receiver")
        if boundary is None or not (boundary[1] or identity.key):
            raise GroundError(
                f"{UNKNOWN}: the receiver is named nowhere this call reads, so whose folders are the caller's "
                f"own cannot be read; it stands in {RECEIVER_FILE} under the data root, or in "
                f"{RECEIVER_ADDRESS} and {RECEIVER_TOKEN}"
            )

        return cls.standing(acting_account(boundary[0], boundary[1], agent, identity), agent)

    @classmethod
    def standing(cls, answered: dict, agent: str) -> "Ground":
        """The standing the receiver's answer gives a call: the machine whole where the account answered is the
        one that keeps it, these folders where the answer holds folders of its own, and a refusal otherwise."""
        if answered.get("administrator") is True:
            return cls.whole_machine()

        folders = answered.get("folders")
        held = [str(one).strip() for one in folders if str(one).strip()] if isinstance(folders, list) else []
        if not held:
            raise GroundError(
                f"{UNKNOWN}: the receiver answered no folder of {agent}'s own, so no file is heard rather than "
                "reaching the whole machine"
            )
        return cls.own([Path(one) for one in held])

    def checked(self, path_text: str) -> Path:
        """The voice file a call named, judged against this ground.

        A call keeping the machine whole names a file the tool reads with its own reach, so the words are taken
        as they came and answered as they always were. A call that reaches its own folders alone has the path
        opened beneath them by holding every step of the way, and what it is given back is the place that opened
        file stands at, so the file carried to a node is the file that was judged.
        """
        if not isinstance(path_text, str) or not path_text.strip():
            raise GroundError("the call names no voice file path")
        try:
            written = Path(path_text).expanduser()
            if not written.is_absolute():
                raise GroundError(f"the voice file's path {path_text!r} is not absolute")
            if self._folders is None:
                return _as_named(written)
            return _beneath_ground(_fold(written), self._folders)
        except ValueError as why:
            raise GroundError(f"the voice file's path {path_text!r} does not read as a path") from why


def _as_named(named: Path) -> Path:
    """The file a hand keeping the machine whole named, answered as this tool always answered it."""
    if not named.exists():
        raise GroundError(f"the voice file {named} does not stand")
    if not named.is_file():
        raise GroundError(f"the path {named} is not a file")
    try:
        held = os.open(named, os.O_RDONLY | os.O_CLOEXEC)
    except OSError as why:
        raise GroundError(f"the voice file {named} cannot be read: {why}") from why
    os.close(held)
    return named


def _beneath_ground(named: Path, folders: list[Path]) -> Path:
    """The file at `named`, opened beneath one of `folders` and nowhere else, answered as the place it stands
    at. Every folder the path stands under is tried, the longest first, and only the names below the folder
    walked, so the walk starts in the ground and never leaves it: every folder of the way is held and no step
    takes a link. A way the kernel refuses for the ground's own sake answers the one sentence, as does a folder
    that is gone; a file simply missing inside a folder the caller owns answers the file's own reason."""
    beneath = sorted(
        (folder for folder in folders if named.parts[: len(folder.parts)] == folder.parts),
        key=lambda folder: len(folder.parts),
        reverse=True,
    )
    if not beneath:
        raise GroundError(OUTSIDE)

    for folder in beneath:
        steps = list(named.parts[len(folder.parts) :])
        if not steps:
            raise GroundError(f"the path {named} is not a file")
        held = _hold(folder)
        if held is None:
            continue
        try:
            found = _open_beneath(held, steps)
        except OSError as why:
            os.close(held)
            if why.errno in _BEYOND:
                raise GroundError(OUTSIDE) from why
            raise GroundError(_reason(named, why)) from why
        os.close(held)
        return _resolved(named, folders, found)

    raise GroundError(OUTSIDE)


def _reason(named: Path, why: OSError) -> str:
    """Why a file the caller's own ground reaches would not open, said of the file and not of the ground."""
    if why.errno == errno.ENOENT:
        return f"the voice file {named} does not stand"
    if why.errno == errno.ENOTDIR:
        return f"the path {named} is not a file"
    return f"the voice file {named} could not be read: {why}"


def _hold(folder: Path) -> int | None:
    """A descriptor for one answered folder, or none where it does not stand or is no folder: an answered
    folder that is gone reaches nothing, and says nothing of the file asked for. The folder itself is taken as
    the machine means it, a link of the machine's own included; every step below it is what is held to."""
    try:
        return os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return None


def _resolved(named: Path, folders: list[Path], held: int) -> Path:
    """The opened file's own reason where it is no file, and the place it stands at, which is still beneath one
    of the answered folders, each of them read to where it stands of its own."""
    try:
        meta = os.fstat(held)
    except OSError as why:
        raise GroundError(f"the voice file {named} could not be read: {why}") from why
    finally:
        os.close(held)

    if not stat.S_ISREG(meta.st_mode):
        raise GroundError(f"the path {named} is not a file")

    stands = Path(os.path.realpath(named))
    for folder in folders:
        place = Path(os.path.realpath(folder))
        if stands == place or str(stands).startswith(f"{place}{os.sep}"):
            return stands

    raise GroundError(OUTSIDE)
