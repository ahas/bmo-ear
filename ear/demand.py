"""One card of the service held for a call (docs/design.md, 「The card」).

A call asks the card master for a card, naming no node, waits on the demand with no bound, runs on the
node the granted card names, and gives the demand back when it ends. The demand carries a lease, which
the call keeps by reading the demand until it gives it back. Every demand a call holds stands in
a ledger under the data root from before it is asked until it is given back; the call holds a lock on
its entry while it runs, so an entry nobody holds is one a call that died left, and the next call gives
it back.

Nothing here ends a wait on time: a master that holds the demand in line, one that cannot be reached,
or one that answers it at once without a card is asked again, however long that takes. Only the
master's refusal, or nothing filling the card slot any more, ends a wait, and it is raised as
`DemandError`. Who the master is, is read anew before each request.
"""

from __future__ import annotations

import fcntl
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .identity import Identity
from .master import DemandError, Master, Unreached, granted_node, held_open, waiting_reason
from .said import to_log

# How long the master is asked to hold a waiting demand's answer open before the call asks again. It
# paces the asking and ends nothing.
HOLD_MS = 60_000
# The pause before asking again, where the master was not reached or answered a demand with no card.
PAUSE_S = 2.0
# The pause between the reads that keep a demand's lease, well inside the lease asked for.
KEEP_S = 10.0
# The work key's prefix; each call adds a fresh identifier.
WORK_PREFIX = "ear:listen:"


class NoCards(DemandError):
    """Nothing fills the card slot; a demand already asked may still stand at whatever filled it."""

    def __init__(self):
        super().__init__("nothing fills agency/cards, so no card can be asked for")


def _master(locate: Callable[[], str | None], identity: Identity) -> Master:
    """The master filling the card slot now; `DemandError` where nothing does."""
    address = locate()
    if address is None:
        raise NoCards()
    return Master(address, identity)


def ledger_folder(data_root: str | Path) -> Path:
    """Where one installation keeps the demands its calls hold."""
    return Path(data_root) / "ear" / "demands"


@dataclass
class _Entry:
    """One ledger file, locked by the call that holds its demand."""

    path: Path
    fd: int
    fields: dict = field(default_factory=dict)

    def write(self) -> None:
        text = json.dumps(self.fields, sort_keys=True).encode("utf-8")
        os.ftruncate(self.fd, 0)
        os.pwrite(self.fd, text, 0)
        os.fsync(self.fd)

    def close(self, remove: bool) -> None:
        if remove:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
        os.close(self.fd)


class Held:
    """A demand one call holds, from its asking until it is given back."""

    def __init__(
        self,
        master: Callable[[], Master],
        entry: _Entry,
        service: str,
        ref: str,
        sleep: Callable[[float], None],
        said: Callable[[str], None],
        hold_ms: int,
        pause_s: float,
        keep_s: float,
    ):
        self.master = master
        self.entry = entry
        self.service = service
        self.ref = ref
        self.sleep = sleep
        self.said = said
        self.hold_ms = hold_ms
        self.pause_s = pause_s
        self.keep_s = keep_s
        self.given = threading.Event()
        self.keeper = threading.Thread(target=self._keep_lease, daemon=True)
        self.demand: dict | None = None
        # Whether an ask has gone out whose answer never came back.
        self.unanswered = False

    @property
    def work_key(self) -> str:
        return self.entry.fields["workKey"]

    def ask(self) -> None:
        """Ask the master for the demand, or take the one a lost answer left there; waits while unreached."""
        told = None
        while True:
            try:
                master = self.master()
                standing = master.find(self.work_key) if self.unanswered else None
                demand = standing or master.ask(self.service, self.work_key, self.ref)
                self.entry.fields.pop("lost", None)
                self.entry.fields["id"] = demand["id"]
                self.entry.write()
                self.demand = demand
                return
            except Unreached as why:
                # The ask may have reached the master though its answer did not come back.
                self.unanswered = True
                self.entry.fields["lost"] = True
                self.entry.write()
                if str(why) != told:
                    self.said(f"waiting for the card master: {why}")
                    told = str(why)
                self.sleep(self.pause_s)

    def _keep_lease(self) -> None:
        """Read the demand until it is given back; a read that fails is made again at the next turn."""
        while not self.given.wait(self.keep_s):
            try:
                self.master().keep(self.demand["id"])
            except (DemandError, Unreached):
                pass

    def wait(self) -> str:
        """The node of the card granted, however long the grant takes."""
        told = None
        while True:
            node = granted_node(self.demand)
            if node:
                return node
            reason = waiting_reason(self.demand)
            if reason != told:
                self.said(f"waiting for a card of {self.service}: {reason}")
                told = reason
            if not held_open(self.demand):
                self.sleep(self.pause_s)
            try:
                read = self.master().read(self.demand["id"], self.hold_ms)
            except Unreached as why:
                if str(why) != told:
                    self.said(f"waiting for the card master: {why}")
                    told = str(why)
                self.sleep(self.pause_s)
                continue
            if read is None:
                self.said(f"the card master no longer holds the demand {self.demand['id']}; asking again")
                self.ask()
            else:
                self.demand = read

    def give_back(self) -> None:
        """Give the demand back; where the master is not reached, or nothing fills the card slot, the
        ledger keeps it for a later call."""
        self.given.set()
        demand_id = self.entry.fields["id"]
        given = True
        try:
            master = self.master()
            master.give_back(demand_id)
        except DemandError:
            given = False
        except Unreached as why:
            self.said(f"the demand {demand_id} stays in the ledger: {why}")
            given = False
        self.entry.close(remove=given)


class Demands:
    """The demands one installation's calls hold, at its card master, with their ledger."""

    def __init__(
        self,
        locate: Callable[[], str | None],
        folder: Path,
        identity: Identity,
        sleep: Callable[[float], None] = time.sleep,
        said: Callable[[str], None] = to_log,
        hold_ms: int = HOLD_MS,
        pause_s: float = PAUSE_S,
        keep_s: float = KEEP_S,
    ):
        self.locate = locate
        self.identity = identity
        self.folder = Path(folder)
        self.sleep = sleep
        self.said = said
        self.hold_ms = hold_ms
        self.pause_s = pause_s
        self.keep_s = keep_s

    def _held_entry(self, work_key: str) -> _Entry:
        """A new ledger entry, locked before it takes its name so no sweep reads it as left behind."""
        self.folder.mkdir(parents=True, exist_ok=True)
        name = work_key.removeprefix(WORK_PREFIX)
        making = self.folder / f".{name}.making"
        fd = os.open(making, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        entry = _Entry(
            path=self.folder / f"{name}.json",
            fd=fd,
            fields={"workKey": work_key, "lost": True},
        )
        entry.write()
        os.replace(making, entry.path)
        return entry

    def sweep(self) -> None:
        """Give back every demand a call that died left in the ledger; with nothing filling the card slot
        they stay."""
        if not self.folder.is_dir() or not any(self.folder.glob("*.json")):
            return
        try:
            master = _master(self.locate, self.identity)
        except DemandError:
            return
        except Unreached as why:
            self.said(f"demands left in the ledger stay there: {why}")
            return
        for path in sorted(self.folder.glob("*.json")):
            try:
                fd = os.open(path, os.O_RDWR)
            except FileNotFoundError:
                continue
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            entry = _Entry(path=path, fd=fd)
            given = False
            try:
                with os.fdopen(os.dup(fd), "rb") as file:
                    entry.fields = json.loads(file.read() or b"{}")
                given = self._give_back_left(master, entry.fields)
            except ValueError:
                given = True
            finally:
                entry.close(remove=given)

    def _give_back_left(self, master: Master, fields: dict) -> bool:
        try:
            demand_id = fields.get("id")
            if fields.get("lost") or not demand_id:
                standing = master.find(str(fields.get("workKey") or ""))
                demand_id = standing["id"] if standing else None
            if demand_id:
                master.give_back(demand_id)
                self.said(f"gave back the demand {demand_id} a call left in the ledger")
            return True
        except Unreached as why:
            self.said(f"a demand left in the ledger stays there: {why}")
            return False

    def _filled(self) -> None:
        """Raise `DemandError` where nothing fills the card slot; waits while who does cannot be read."""
        told = None
        while True:
            try:
                _master(self.locate, self.identity)
                return
            except Unreached as why:
                if str(why) != told:
                    self.said(f"waiting for the card master: {why}")
                    told = str(why)
                self.sleep(self.pause_s)

    def ask(self, service: str, ref: str) -> Held:
        """A demand for one card of the service, asked of the master and entered in the ledger."""
        self._filled()
        entry = self._held_entry(WORK_PREFIX + uuid.uuid4().hex)
        held = Held(
            lambda: _master(self.locate, self.identity),
            entry,
            service,
            ref,
            sleep=self.sleep,
            said=self.said,
            hold_ms=self.hold_ms,
            pause_s=self.pause_s,
            keep_s=self.keep_s,
        )
        try:
            held.ask()
        except NoCards:
            # An ask whose answer was lost may stand at the master; the entry stays for a later sweep.
            entry.close(remove=not held.unanswered)
            raise
        except DemandError:
            entry.close(remove=True)
            raise
        except BaseException:
            # A demand may stand under the work key; the entry stays for the next call's sweep.
            entry.close(remove=False)
            raise
        held.keeper.start()
        return held
