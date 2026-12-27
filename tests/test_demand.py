"""The card master's demand, against a stand-in master on the loopback (docs/design.md, 「The card」)."""

import json
import os
import socket
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from ear import demand, master
from ear.call import CallError, transcribe
from ear.identity import Identity
from tests.support import fill_cards, write_settings


class StandInMaster:
    """A master that answers demands as a test scripts it, recording every request."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self.demands = {}
        self.next_id = 1000
        # How many reads of a demand answer it waiting before it is granted.
        self.waiting_reads = 0
        # How many requests of any kind are answered 503 before the master serves again.
        self.unready = 0
        # How many answers are cut off short of the length they declare.
        self.cut = 0
        # Whether the next ask is answered 503 though the demand was made.
        self.lose_next_answer = False
        self.no_place = False
        self.forget_after_reads = None
        self.granted_node = "node-b"
        self.reads = 0
        # The status a request under the key is answered with, where the key is refused.
        self.key_status = None
        self.bearers = []
        # How many reads that keep a lease have arrived, and a signal at each.
        self.keeps = 0
        self.kept = threading.Condition(self.lock)
        master = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, body=None):
                data = json.dumps(body).encode("utf-8") if body is not None else b""
                self.send_response(status)
                if data:
                    self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                with master.lock:
                    cut, master.cut = master.cut > 0, max(master.cut - 1, 0)
                if cut:
                    self.close_connection = True
                    data = data[: len(data) // 2]
                self.wfile.write(data)

            def refused(self):
                bearer = self.headers.get("authorization")
                master.bearers.append(bearer)
                if bearer is None or master.key_status is None:
                    return False
                self.answer(master.key_status, {"code": "refused", "error": "not under this key"})
                return True

            def do_POST(self):
                length = int(self.headers.get("content-length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                if not self.refused():
                    self.answer(*master.post(self.path, body))

            def do_GET(self):
                if not self.refused():
                    self.answer(*master.get(self.path))

            def do_DELETE(self):
                if not self.refused():
                    self.answer(*master.delete(self.path))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def _unready(self):
        if self.unready > 0:
            self.unready -= 1
            return True
        return False

    def _waiting(self, made):
        return dict(made, state="waiting", cards=[],
                    reason={"code": "in-use", "text": "every card is in use"})

    def post(self, path, body):
        with self.lock:
            self.requests.append(("POST", path, body))
            if self._unready():
                return 503, {"code": "not-ready", "error": "the master is starting"}
            if self.no_place:
                return 422, {"code": "no-place", "error": "ear is placed on no node"}
            self.next_id += 1
            made = {"id": self.next_id, "serviceName": body["serviceName"], "count": body["count"],
                    "workKey": body.get("workKey"), "ref": body.get("ref"), "taken": None, "within": None}
            self.demands[made["id"]] = made
            if self.lose_next_answer:
                self.lose_next_answer = False
                return 503, {"code": "failed", "error": "the answer was lost"}
            return 202, self._waiting(made)

    def wait_for_keeps(self, count):
        with self.lock:
            return self.kept.wait_for(lambda: self.keeps >= count, timeout=10)

    def get(self, path):
        with self.lock:
            self.requests.append(("GET", path, None))
            if self._unready():
                return 503, {"code": "not-ready", "error": "the master is starting"}
            parsed = urlparse(path)
            if parsed.path != "/demands" and not parsed.query:
                self.keeps += 1
                self.kept.notify_all()
            if parsed.path == "/demands":
                return 200, {"items": [self._waiting(one) for one in self.demands.values()], "more": False}
            demand_id = int(parsed.path.rsplit("/", 1)[1])
            made = self.demands.get(demand_id)
            if made is None:
                return 404, {"code": "not-found", "error": "no such demand"}
            self.reads += 1
            if self.forget_after_reads is not None and self.reads >= self.forget_after_reads:
                self.forget_after_reads = None
                self.demands.pop(demand_id)
                return 404, {"code": "not-found", "error": "no such demand"}
            if self.waiting_reads > 0:
                self.waiting_reads -= 1
                return 200, self._waiting(made)
            return 200, dict(made, state="granted", reason=None,
                             cards=[{"nodeName": self.granted_node, "address": None, "keyFile": None}])

    def delete(self, path):
        with self.lock:
            self.requests.append(("DELETE", path, None))
            if self._unready():
                return 503, {"code": "not-ready", "error": "the master is starting"}
            demand_id = int(urlparse(path).path.rsplit("/", 1)[1])
            if self.demands.pop(demand_id, None) is None:
                return 404, {"code": "not-found", "error": "no such demand"}
            return 204, None

    def asked(self, method):
        return [one for one in self.requests if one[0] == method]


class FakeClock:
    """A clock that moves only as the call pauses."""

    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds


class DemandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = demand.ledger_folder(self.root)
        self.master = StandInMaster()
        self.clock = FakeClock()
        self.said = []

    def tearDown(self):
        self.master.close()
        self.tmp.cleanup()

    def demands(self, pause_s=1.0, address=None, keep_s=3600):
        return demand.Demands(
            lambda: address or self.master.address,
            self.folder,
            identity=Identity(self.root, "the card master"),
            sleep=self.clock.sleep,
            said=self.said.append,
            hold_ms=10,
            pause_s=pause_s,
            keep_s=keep_s,
        )

    def ledger(self):
        return sorted(path.name for path in self.folder.glob("*.json")) if self.folder.is_dir() else []

    def test_the_wait_has_no_end_but_the_grant(self):
        # A day and more without a card: the master unready, then the demand held in line.
        self.master.unready = 2
        self.master.waiting_reads = 3
        held = self.demands(pause_s=12 * 3600).ask("ear", "ear listens to a file")
        self.assertEqual(held.wait(), "node-b")
        self.assertGreater(self.clock.now, 24 * 3600)
        self.assertEqual(self.master.reads, 4)
        self.assertEqual(len(self.ledger()), 1)
        held.give_back()
        self.assertEqual(self.ledger(), [])
        self.assertEqual(len(self.master.asked("DELETE")), 1)
        self.assertEqual(self.master.demands, {})

    def test_every_request_to_the_master_waits_for_its_answer_on_a_probed_connection(self):
        opened = []
        probe = master.keep_probing

        def probed(sock):
            probe(sock)
            opened.append((sock.gettimeout(), sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)))

        with mock.patch.object(master, "keep_probing", side_effect=probed):
            held = self.demands().ask("ear", "ear listens to a file")
            held.wait()
            held.give_back()
        self.assertGreaterEqual(len(opened), 3)
        for timeout, keepalive in opened:
            self.assertIsNone(timeout)
            self.assertTrue(keepalive)

    def test_the_demand_names_no_node(self):
        held = self.demands().ask("ear", "ear listens to a file")
        held.wait()
        held.give_back()
        (_, path, body), = self.master.asked("POST")
        self.assertEqual(path, "/demands")
        self.assertEqual(set(body), {"serviceName", "count", "workKey", "ref", "leaseMs"})
        self.assertEqual(body["leaseMs"], 30_000)
        self.assertEqual(body["serviceName"], "ear")
        self.assertEqual(body["count"], 1)
        self.assertTrue(body["workKey"].startswith("ear:listen:"))
        self.assertEqual(body["ref"], "ear listens to a file")

    def test_the_lease_is_kept_from_the_grant_until_the_demand_is_given_back(self):
        held = self.demands(keep_s=0.01).ask("ear", "ear listens to a file")
        self.addCleanup(held.given.set)
        held.wait()
        self.assertTrue(self.master.wait_for_keeps(self.master.keeps + 2))
        held.give_back()
        held.keeper.join(timeout=10)
        self.assertFalse(held.keeper.is_alive())

    def test_a_read_that_fails_does_not_end_the_keeping(self):
        held = self.demands(keep_s=0.01).ask("ear", "ear listens to a file")
        self.addCleanup(held.given.set)
        held.wait()
        with self.master.lock:
            self.master.unready = 1
            before = self.master.keeps
        self.assertTrue(self.master.wait_for_keeps(before + 2))
        self.assertEqual(self.master.unready, 0)
        with self.master.lock:
            self.master.cut = 1
            before = self.master.keeps
        self.assertTrue(self.master.wait_for_keeps(before + 2))
        self.assertEqual(self.master.cut, 0)
        held.give_back()

    def test_each_call_asks_with_a_work_key_of_its_own(self):
        demands = self.demands()
        for _ in range(2):
            held = demands.ask("ear", "ear listens to a file")
            held.wait()
            held.give_back()
        keys = [body["workKey"] for _, _, body in self.master.asked("POST")]
        self.assertEqual(len(set(keys)), 2)

    def test_a_demand_the_master_no_longer_holds_is_asked_again(self):
        self.master.waiting_reads = 5
        self.master.forget_after_reads = 2
        held = self.demands().ask("ear", "ear listens to a file")
        self.assertEqual(held.wait(), "node-b")
        posts = self.master.asked("POST")
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0][2]["workKey"], posts[1][2]["workKey"])
        entry = json.loads((self.folder / self.ledger()[0]).read_text())
        self.assertEqual(entry["id"], held.demand["id"])
        held.give_back()
        self.assertEqual(self.master.demands, {})

    def test_a_lost_answer_finds_the_demand_by_its_work_key(self):
        self.master.lose_next_answer = True
        held = self.demands().ask("ear", "ear listens to a file")
        self.assertEqual(len(self.master.asked("POST")), 1)
        self.assertEqual(held.wait(), "node-b")
        held.give_back()
        self.assertEqual(self.master.demands, {})

    def test_a_service_placed_on_no_node_is_refused_at_once(self):
        self.master.no_place = True
        with self.assertRaises(master.DemandError) as raised:
            self.demands().ask("ear", "ear listens to a file")
        self.assertIn("on no node", str(raised.exception))
        self.assertEqual(self.ledger(), [])

    def test_a_demand_left_by_a_call_that_died_is_given_back(self):
        held = self.demands().ask("ear", "ear listens to a file")
        left_id = held.demand["id"]
        # The call dies: its lock goes with its process, its entry stays.
        os.close(held.entry.fd)
        self.assertEqual(len(self.ledger()), 1)

        self.demands().sweep()
        self.assertEqual(self.ledger(), [])
        self.assertIn(("DELETE", f"/demands/{left_id}", None), self.master.requests)
        self.assertNotIn(left_id, self.master.demands)

    def test_a_demand_a_running_call_holds_is_left_alone(self):
        held = self.demands().ask("ear", "ear listens to a file")
        self.demands().sweep()
        self.assertEqual(len(self.ledger()), 1)
        self.assertEqual(self.master.asked("DELETE"), [])
        held.give_back()
        self.assertEqual(self.ledger(), [])

    def test_a_left_demand_whose_answer_was_lost_is_found_and_given_back(self):
        work_key = "ear:listen:" + "c" * 32
        entry = self.demands()._held_entry(work_key)
        # The ask reached the master but its answer never came back, and the call died.
        self.master.post("/demands", {"serviceName": "ear", "count": 1, "workKey": work_key})
        os.close(entry.fd)
        self.demands().sweep()
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.master.demands, {})

    def test_a_give_back_the_master_does_not_take_stays_in_the_ledger(self):
        held = self.demands().ask("ear", "ear listens to a file")
        held.wait()
        self.master.unready = 1
        held.give_back()
        self.assertEqual(len(self.ledger()), 1)
        self.demands().sweep()
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.master.demands, {})


class CardSlotTest(unittest.TestCase):
    """The card slot read anew before each request, and nothing waited for where nothing fills it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.folder = demand.ledger_folder(self.root)
        self.master = StandInMaster()
        self.addCleanup(self.master.close)
        self.slept = []
        self.said = []
        self.filled = self.master.address

    def demands(self):
        return demand.Demands(
            lambda: self.filled,
            self.folder,
            identity=Identity(self.root, "the card master"),
            sleep=self.slept.append,
            said=self.said.append,
            hold_ms=10,
        )

    def test_an_empty_slot_refuses_the_call_at_once(self):
        write_settings(self.root)
        fill_cards(self.root / "home", None)
        voice = self.root / "voice.ogg"
        voice.write_bytes(b"OggS a room's voice note")
        with mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}), \
                mock.patch("ear.demand.time.sleep", side_effect=AssertionError("waited")):
            with self.assertRaises(CallError) as raised:
                transcribe(str(voice), self.root)
        self.assertIn("nothing fills agency/cards", str(raised.exception))
        self.assertEqual(self.master.requests, [])

    def test_a_lost_answer_is_kept_for_a_later_sweep_when_the_slot_empties(self):
        self.master.lose_next_answer = True
        demands = self.demands()

        def emptied(seconds):
            self.filled = None

        demands.sleep = emptied
        with self.assertRaises(master.DemandError):
            demands.ask("ear", "ear listens to a file")
        self.assertEqual(len(list(self.folder.glob("*.json"))), 1)
        self.filled = self.master.address
        self.demands().sweep()
        self.assertEqual(self.master.demands, {})
        self.assertEqual(list(self.folder.glob("*.json")), [])

    def test_a_wait_ends_and_says_nothing_of_the_give_back_once_the_slot_empties(self):
        self.master.waiting_reads = 100
        held = self.demands().ask("ear", "ear listens to a file")
        self.filled = None
        with self.assertRaises(master.DemandError):
            held.wait()
        del self.said[:]
        held.give_back()
        self.demands().sweep()
        self.assertEqual(self.said, [])
        self.assertEqual(self.master.asked("DELETE"), [])
        self.assertEqual(len(list(self.folder.glob("*.json"))), 1)


class KeyAtTheMasterTest(unittest.TestCase):
    """The demand's requests under ear's key alone."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        key = self.root / "env" / "identity" / "ear.token"
        key.parent.mkdir(parents=True)
        key.write_text("the-key\n", encoding="utf-8")
        self.master = StandInMaster()
        self.addCleanup(self.master.close)
        self.said = []

    def heard_from_one_demand(self):
        demands = demand.Demands(
            lambda: self.master.address,
            demand.ledger_folder(self.root),
            sleep=lambda seconds: None,
            said=lambda line: None,
            hold_ms=10,
            identity=Identity(self.root, "the card master", said=self.said.append),
        )
        held = demands.ask("ear", "ear listens to a file")
        held.wait()
        held.give_back()
        self.assertEqual(self.master.demands, {})
        return self.master.bearers

    def test_a_refused_key_is_not_asked_another_way(self):
        for status in (401, 403):
            self.master.key_status = status
            self.master.bearers.clear()
            with self.assertRaises(master.DemandError):
                self.heard_from_one_demand()
            self.assertEqual(self.master.bearers, ["Bearer the-key"], status)

    def test_a_left_demand_is_given_back_under_the_key(self):
        def demands():
            return demand.Demands(
                lambda: self.master.address,
                demand.ledger_folder(self.root),
                said=lambda line: None,
                identity=Identity(self.root, "the card master"),
            )

        held = demands().ask("ear", "ear listens to a file")
        os.close(held.entry.fd)
        self.master.bearers.clear()
        demands().sweep()
        self.assertEqual(self.master.bearers, ["Bearer the-key"])
        self.assertEqual(self.master.demands, {})

    def test_a_call_asks_the_master_under_the_key_its_data_root_holds(self):
        write_settings(self.root)
        fill_cards(self.root / "home", self.master.address)
        voice = self.root / "voice.ogg"
        voice.write_bytes(b"OggS a room's voice note")
        # A starting service holds the read open, so the call pauses nowhere.
        self.master._waiting = lambda made: dict(
            made, state="waiting", cards=[], reason={"code": "starting", "text": "starting"}
        )
        heard = subprocess.CompletedProcess([], 0, stdout='{"transcript": "what was said"}\n', stderr="")
        with mock.patch("ear.node.make_room"), mock.patch("ear.node.upload"), \
                mock.patch("ear.node.remove_copy"), mock.patch("ear.node.exec_on_node", return_value=heard), \
                mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            transcribe(str(voice), self.root)
        self.assertEqual(set(self.master.bearers), {"Bearer the-key"})
        self.assertEqual(self.master.demands, {})


if __name__ == "__main__":
    unittest.main()
