"""Whom one call reaches on this machine, and how the voice file its `path` names is opened
(docs/design.md, 「Whose file it hears」): the folders the receiver answers as the account's own, the machine
whole for the hand that keeps it, and the one sentence for a path beyond that ground."""

import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from ear.ground import OUTSIDE, UNKNOWN, Ground, GroundError

ACCOUNT = "60"
AGENT = "agent-a"
KEY = "the-key"

# Nothing of the machine the tests run on is let into a call: every name the ground reads is set to nothing
# here, so each test names its own ground and its own receiver.
QUIET_ENVIRONMENT = {
    "RECEIVER_ADDRESS": "",
    "RECEIVER_TOKEN": "",
    "BMO_RUN_AGENT": "",
    "BMO_TASK_LOCKED": "",
}


class StandInReceiver(BaseHTTPRequestHandler):
    """The receiver standing at an address of the test's own: it answers one acting-account body at one
    status, and keeps every path it was asked for."""

    answered: dict = {}
    status = 200
    asked: list[str] = []
    # The status a request under the key is answered with, where the key is refused.
    key_status: int | None = None
    bearers: list[str | None] = []

    def do_GET(self):
        type(self).asked.append(self.path)
        bearer = self.headers.get("Authorization")
        type(self).bearers.append(bearer)
        refused = type(self).key_status if bearer == f"Bearer {KEY}" else None
        body = json.dumps(type(self).answered).encode()
        self.send_response(refused or type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def close(server: HTTPServer) -> None:
    """Ends a stand-in receiver and takes its listening socket down with it."""
    server.shutdown()
    server.server_close()


def receiver_answering(answer: dict, status: int = 200) -> tuple[str, HTTPServer, list[str]]:
    StandInReceiver.answered = answer
    StandInReceiver.status = status
    StandInReceiver.asked = []
    StandInReceiver.key_status = None
    StandInReceiver.bearers = []
    server = HTTPServer(("127.0.0.1", 0), StandInReceiver)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", server, StandInReceiver.asked


class Folders:
    """One account's own folder with its files, a folder of somebody else's with a file of its own, a link
    laid inside the own folder leading to that other file, and an own folder the machine reaches through a
    link of its own."""

    def __init__(self, keeper: str):
        self.root = Path(keeper)
        self.own = self.root / "own"
        self.deep = self.own / "deep"
        self.theirs = self.root / "someone-else"
        self.real_home = self.root / "real-home"
        self.linked_home = self.root / "home-link"
        self.deep.mkdir(parents=True)
        self.theirs.mkdir()
        self.real_home.mkdir()
        os.symlink(self.real_home, self.linked_home)
        self.mine = self.own / "note.ogg"
        self.mine.write_bytes(b"what the account said")
        (self.deep / "far.ogg").write_bytes(b"a deeper file")
        self.private = self.theirs / "secret.ogg"
        self.private.write_bytes(b"what the owner said")
        (self.real_home / "tucked.ogg").write_bytes(b"an own file, reached through a link")
        self.out_link = self.own / "looks-own.ogg"
        os.symlink(self.private, self.out_link)

    def answer(self) -> dict:
        return {"account": int(ACCOUNT), "administrator": False, "folders": [str(self.own)]}


class GroundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folders = Folders(self.tmp.name)
        self.environment = mock.patch.dict(os.environ, QUIET_ENVIRONMENT)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_a_file_of_the_callers_own_folder_is_answered_where_it_stands(self):
        opened = Ground.own([self.folders.own])
        self.assertEqual(opened.checked(str(self.folders.mine)), self.folders.mine.resolve())
        self.assertEqual(
            opened.checked(f"{self.folders.own}/deep/../deep/far.ogg"),
            (self.folders.deep / "far.ogg").resolve(),
            "a word that climbs back into the same folder names the same place",
        )

    def test_an_own_folder_reached_through_a_link_still_warrants_its_own_files(self):
        opened = Ground.own([self.folders.linked_home])
        self.assertEqual(
            opened.checked(str(self.folders.linked_home / "tucked.ogg")),
            (self.folders.real_home / "tucked.ogg").resolve(),
        )

    def test_a_file_of_somebody_else_is_refused_without_saying_whether_it_stands(self):
        opened = Ground.own([self.folders.own])
        beyond = [
            str(self.folders.private),
            str(self.folders.out_link),
            f"{self.folders.own}/../someone-else/secret.ogg",
            "/nowhere/at/all.ogg",
            str(self.folders.theirs / "absent.ogg"),
        ]
        for named in beyond:
            with self.assertRaises(GroundError) as raised:
                opened.checked(named)
            self.assertEqual(str(raised.exception), OUTSIDE, named)

        self.assertEqual(self.folders.private.read_bytes(), b"what the owner said", "nothing of it was read")

    def test_a_file_missing_in_the_callers_own_folder_answers_its_own_reason(self):
        with self.assertRaises(GroundError) as raised:
            Ground.own([self.folders.own]).checked(str(self.folders.own / "absent.ogg"))
        self.assertIn("does not stand", str(raised.exception))
        self.assertFalse(str(raised.exception).startswith(OUTSIDE), "the ground reaches this one")

    def test_a_folder_is_no_file(self):
        opened = Ground.own([self.folders.own])
        for named in [str(self.folders.own), str(self.folders.deep)]:
            with self.assertRaises(GroundError) as raised:
                opened.checked(named)
            self.assertIn("not a file", str(raised.exception), named)

    def test_a_word_that_names_no_file_is_refused(self):
        opened = Ground.own([self.folders.own])
        for named, said in [
            ("", "no voice file path"),
            ("   ", "no voice file path"),
            (None, "no voice file path"),
            ("note.ogg", "not absolute"),
        ]:
            with self.assertRaises(GroundError) as raised:
                opened.checked(named)
            self.assertIn(said, str(raised.exception), repr(named))

    def test_a_word_from_the_home_is_read_where_the_hand_reaches(self):
        """A `~` word names the home the tool runs from, which is not the caller's own ground."""
        with mock.patch.dict(os.environ, {"HOME": str(self.folders.own)}):
            self.assertEqual(
                Ground.whole_machine().checked("~/note.ogg"),
                self.folders.own / "note.ogg",
                "a hand keeping the machine whole is answered where its words point, as it always was",
            )
            with self.assertRaises(GroundError) as raised:
                Ground.own([self.folders.theirs]).checked("~/note.ogg")
            self.assertEqual(str(raised.exception), OUTSIDE)

    def test_a_hand_keeping_the_machine_whole_answers_as_it_always_did(self):
        whole = Ground.whole_machine()
        self.assertEqual(whole.checked(str(self.folders.private)), self.folders.private)
        for named, said in [
            (str(self.folders.root / "gone.ogg"), "does not stand"),
            (str(self.folders.root), "not a file"),
        ]:
            with self.assertRaises(GroundError) as raised:
                whole.checked(named)
            self.assertIn(said, str(raised.exception), named)

    def test_the_answer_says_whom_the_call_reaches(self):
        administrator = Ground.standing({"account": 1, "administrator": True}, AGENT)
        self.assertEqual(administrator.checked(str(self.folders.private)), self.folders.private)

        own = Ground.standing(self.folders.answer(), AGENT)
        self.assertEqual(own.checked(str(self.folders.mine)), self.folders.mine.resolve())

        with self.assertRaises(GroundError) as raised:
            Ground.standing({"account": int(ACCOUNT), "folders": []}, AGENT)
        self.assertTrue(str(raised.exception).startswith(UNKNOWN), str(raised.exception))
        self.assertIn("no folder", str(raised.exception))

    def test_the_receiver_is_asked_once_for_the_turns_supervisor(self):
        address, server, asked = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)
        record = {"ownerAccount": ACCOUNT, "variables": {"BMO_RUN_AGENT": AGENT}}

        opened = Ground.of(record, self.data_root(address))

        self.assertEqual(opened.checked(str(self.folders.mine)), self.folders.mine.resolve())
        self.assertEqual(asked, [f"/acting-account?supervisor={AGENT}"])

    def placed_record(self, run: dict) -> dict:
        """A record as a resident program's session holds it: the turn stands in its place's `run.json` alone."""
        place = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, place, True)
        (place / "run.json").write_text(json.dumps(run), encoding="utf-8")
        return {"ownerAccount": ACCOUNT, "variables": {}, "labels": {"place": str(place)}}

    def test_the_turn_is_read_from_the_run_the_place_names(self):
        address, server, asked = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)
        root = self.data_root(address)

        turn = self.placed_record({"person": False, "env": {"BMO_RUN_AGENT": AGENT}})
        self.assertEqual(Ground.of(turn, root).checked(str(self.folders.mine)), self.folders.mine.resolve())
        self.assertEqual(asked, [f"/acting-account?supervisor={AGENT}"])

        job = self.placed_record({"env": {"BMO_RUN_AGENT": AGENT, "BMO_TASK_LOCKED": "1"}})
        self.assertEqual(Ground.of(job, root).checked(str(self.folders.private)), self.folders.private)
        self.assertEqual(len(asked), 1)

    def test_a_persons_turn_takes_nothing_from_the_run_of_its_place(self):
        address, server, asked = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)
        person = self.placed_record(
            {"person": True, "env": {"BMO_RUN_AGENT": AGENT, "BMO_TASK_LOCKED": "1"}}
        )

        with self.assertRaises(GroundError) as raised:
            Ground.of(person, self.data_root(address))
        self.assertIn("no supervisor", str(raised.exception))
        self.assertEqual(asked, [])

    def test_a_hand_that_needs_no_asking_reaches_no_receiver(self):
        address, server, asked = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)
        root = self.data_root(address)

        self.assertEqual(
            Ground.of({"variables": {}}, root).checked(str(self.folders.private)), self.folders.private
        )
        job = {
            "ownerAccount": ACCOUNT,
            "variables": {"BMO_RUN_AGENT": AGENT, "BMO_TASK_LOCKED": "1"},
        }
        self.assertEqual(Ground.of(job, root).checked(str(self.folders.private)), self.folders.private)
        self.assertEqual(asked, [], "a hand that keeps the machine whole asks nothing of anyone")

    def test_a_receiver_that_refuses_is_refused_without_reaching_the_machine(self):
        address, server, asked = receiver_answering({"error": "no such supervisor"}, status=403)
        self.addCleanup(close, server)

        with self.assertRaises(GroundError) as raised:
            Ground.of({"ownerAccount": ACCOUNT, "variables": {"BMO_RUN_AGENT": AGENT}}, self.data_root(address))
        self.assertTrue(str(raised.exception).startswith(UNKNOWN), str(raised.exception))
        self.assertIn("403", str(raised.exception))
        self.assertEqual(asked, [f"/acting-account?supervisor={AGENT}"])

    def test_a_turn_that_names_no_supervisor_is_refused_without_asking(self):
        address, server, asked = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)

        with self.assertRaises(GroundError) as raised:
            Ground.of({"ownerAccount": ACCOUNT, "variables": {}}, self.data_root(address))
        self.assertTrue(str(raised.exception).startswith(UNKNOWN), str(raised.exception))
        self.assertIn("no supervisor", str(raised.exception))
        self.assertEqual(asked, [])

    def test_a_receiver_named_nowhere_is_refused(self):
        nowhere = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, nowhere, True)

        with self.assertRaises(GroundError) as raised:
            Ground.of({"ownerAccount": ACCOUNT, "variables": {"BMO_RUN_AGENT": AGENT}}, nowhere)
        self.assertTrue(str(raised.exception).startswith(UNKNOWN), str(raised.exception))
        self.assertIn("receiver", str(raised.exception))

    def asked_under_a_key(self, key_status: int | None, token: bool = True) -> list[str | None]:
        """The bearers the receiver heard from one call whose data root holds ear's key."""
        address, server, _ = receiver_answering(self.folders.answer())
        self.addCleanup(close, server)
        StandInReceiver.key_status = key_status
        root = self.data_root(address)
        if not token:
            (root / "env" / "receiver.env").write_text(f"RECEIVER_ADDRESS={address}\n", encoding="utf-8")
        (root / "env" / "identity").mkdir()
        (root / "env" / "identity" / "ear.token").write_text(f"{KEY}\n", encoding="utf-8")
        record = {"ownerAccount": ACCOUNT, "variables": {"BMO_RUN_AGENT": AGENT}}
        try:
            Ground.of(record, root)
        except GroundError as why:
            self.assertTrue(str(why).startswith(UNKNOWN), str(why))
        return StandInReceiver.bearers

    def test_the_receiver_is_asked_under_ears_key_first(self):
        self.assertEqual(self.asked_under_a_key(None), [f"Bearer {KEY}"])

    def test_a_refused_key_is_asked_once_more_under_the_receivers_token(self):
        for status in (401, 403):
            self.assertEqual(self.asked_under_a_key(status), [f"Bearer {KEY}", "Bearer a#token$value"], status)
        self.assertEqual(self.asked_under_a_key(403, token=False), [f"Bearer {KEY}", None])

    def test_any_other_answer_to_the_key_is_final(self):
        for status in (404, 500):
            self.assertEqual(self.asked_under_a_key(status), [f"Bearer {KEY}"], status)

    def data_root(self, address: str) -> Path:
        """A data root naming the stand-in receiver in its own env file, the way a placed tool finds one."""
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        (root / "env").mkdir()
        (root / "env" / "receiver.env").write_text(
            f"RECEIVER_ADDRESS={address}\nRECEIVER_TOKEN=a#token$value\n", encoding="utf-8"
        )
        return root


if __name__ == "__main__":
    unittest.main()
