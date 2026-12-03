"""One call: the file judged and checked, carried, run on the node, and the answer read."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ear import demand, ground, node
from ear.call import CallError, transcribe
from ear.ground import OUTSIDE
from ear.settings import Arbiter, Engine, Hub, Place, Settings, SettingsError

SETTINGS = Settings(
    arbiter=Arbiter(address="http://127.0.0.1:7440"),
    hub=Hub(bun="/opt/example/bun", console="/opt/example/console.ts"),
    place=Place(
        root="/home/example/bmo-ear",
        turn="/home/example/bmo-card/turn.py",
        python="/home/example/bmo-ear/.venv/bin/python",
        service="ear",
        uv="/home/example/.local/bin/uv",
    ),
    engine=Engine(model="large-v3-turbo", language="ko", device="cuda", compute="float16"),
)


def completed(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


class StandInHeld:
    """A demand granted on one node, recording whether it was given back."""

    def __init__(self, node_name="granted-node", refusal=None):
        self.node_name = node_name
        self.refusal = refusal
        self.given_back = 0

    def wait(self):
        if self.refusal:
            raise demand.DemandError(self.refusal)
        return self.node_name

    def give_back(self):
        self.given_back += 1


class StandInDemands:
    def __init__(self, held=None, refusal=None):
        self.held = held or StandInHeld()
        self.refusal = refusal
        self.swept = 0
        self.asked = []

    def sweep(self):
        self.swept += 1

    def ask(self, service, ref):
        if self.refusal:
            raise demand.DemandError(self.refusal)
        self.asked.append((service, ref))
        return self.held


class CallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.voice = self.root / "voice.ogg"
        self.voice.write_bytes(b"OggS a room's voice note")
        self.patches = [
            mock.patch("ear.call.read", return_value=SETTINGS),
            mock.patch("ear.node.carried_name", return_value="a" * 64 + ".ogg"),
            mock.patch("ear.node.remote_copy", return_value="/home/example/bmo-ear/in/x.ogg"),
            mock.patch("ear.node.make_room"),
            mock.patch("ear.node.upload"),
            mock.patch("ear.node.remove_copy"),
        ]
        self.mocks = [one.start() for one in self.patches]
        self.exec_on_node = mock.patch("ear.node.exec_on_node")
        self.run_mock = self.exec_on_node.start()
        self.demands = StandInDemands()

    def heard(self, path=None):
        return transcribe(str(path or self.voice), self.root, demands=self.demands)

    def tearDown(self):
        self.exec_on_node.stop()
        for one in self.patches:
            one.stop()
        self.tmp.cleanup()

    def test_a_path_that_does_not_stand(self):
        with self.assertRaises(CallError) as raised:
            transcribe(str(self.root / "missing.ogg"), self.root)
        self.assertIn("does not stand", str(raised.exception))

    def test_a_relative_path_is_refused(self):
        with self.assertRaises(CallError) as raised:
            transcribe("voice.ogg", self.root)
        self.assertIn("not absolute", str(raised.exception))

    def test_a_directory_is_refused(self):
        with self.assertRaises(CallError) as raised:
            transcribe(str(self.root), self.root)
        self.assertIn("not a file", str(raised.exception))

    def turn_record(self) -> dict:
        """A call acting for an account, naming the receiver it is to ask, so the ground is read from the
        test alone and nothing of the machine the tests run on is reached."""
        return {
            "ownerAccount": "60",
            "variables": {
                "BMO_TURN_AGENT": "agent-a",
                "RECEIVER_ADDRESS": "http://127.0.0.1:7441",
                "RECEIVER_TOKEN": "a-token",
            },
        }

    def test_a_file_beyond_the_callers_ground_asks_no_card(self):
        """The ground is read and the path judged before anything else is opened or spent."""
        answer = {"account": 60, "administrator": False, "folders": [str(self.root / "own")]}
        outside = self.root / "someone-else"
        outside.mkdir()
        named = outside / "theirs.ogg"
        named.write_bytes(b"what the owner said")

        with mock.patch.dict(os.environ, {"BMO_TASK_LOCKED": ""}):
            with mock.patch("ear.ground.acting_account", return_value=answer):
                with self.assertRaises(CallError) as raised:
                    transcribe(str(named), self.root, self.turn_record(), demands=self.demands)

        self.assertEqual(str(raised.exception), OUTSIDE)
        self.assertEqual(self.demands.asked, [], "no demand was laid for a file the caller may not read")
        self.assertEqual(self.demands.swept, 0, "the ledger of demands was not even read")
        self.assertEqual(named.read_bytes(), b"what the owner said", "nothing of it was read")
        self.mocks[0].assert_not_called()
        node.make_room.assert_not_called()
        self.run_mock.assert_not_called()

    def test_a_file_of_the_callers_own_folder_is_carried_where_it_stands(self):
        """What the node is handed is the place the judged file stands at, not the word the call used."""
        answer = {"account": 60, "administrator": False, "folders": [str(self.root)]}
        self.run_mock.return_value = completed(stdout='{"transcript": "x"}\n')

        with mock.patch.dict(os.environ, {"BMO_TASK_LOCKED": ""}):
            with mock.patch("ear.ground.acting_account", return_value=answer):
                transcribe(str(self.voice), self.root, self.turn_record(), demands=self.demands)

        self.assertEqual(node.carried_name.call_args.args[0], self.voice.resolve())
        self.assertEqual(node.upload.call_args.args[2], self.voice.resolve())

    def test_a_call_that_hears_nothing_of_its_ground_is_refused(self):
        """A ground no unit could answer is refused before the settings are read, and asks no card."""
        with mock.patch.dict(os.environ, {"BMO_TASK_LOCKED": ""}):
            with mock.patch(
                "ear.ground.acting_account",
                side_effect=ground.GroundError(f"{ground.UNKNOWN}: the receiver did not answer"),
            ):
                with self.assertRaises(CallError) as raised:
                    transcribe(str(self.voice), self.root, self.turn_record(), demands=self.demands)

        self.assertIn(ground.UNKNOWN, str(raised.exception))
        self.assertEqual(self.demands.asked, [])
        self.mocks[0].assert_not_called()

    def test_settings_that_do_not_read(self):
        with mock.patch("ear.call.read", side_effect=SettingsError("no file")):
            with self.assertRaises(CallError) as raised:
                self.heard()
        self.assertIn("settings do not read", str(raised.exception))

    def test_the_transcript_comes_back(self):
        self.run_mock.return_value = completed(
            stdout='{"transcript": "what was said", "language": "ko", "duration": 12.5}\n'
        )
        answer = self.heard()
        self.assertEqual(
            answer,
            {"transcript": "what was said", "language": "ko", "duration": 12.5, "device": "cuda"},
        )

    def test_the_run_takes_the_card_through_the_turn_client(self):
        self.run_mock.return_value = completed(stdout='{"transcript": "x"}\n')
        self.heard()
        self.assertEqual(self.run_mock.call_args.args[1], "granted-node")
        words = self.run_mock.call_args.args[2]
        env = self.run_mock.call_args.kwargs["env"]
        self.assertEqual(env, {"BMO_CARD_SERVICE": "ear"})
        self.assertEqual(words[0], "/home/example/bmo-ear/.venv/bin/python")
        self.assertEqual(words[1], "/home/example/bmo-card/turn.py")
        self.assertEqual(words[2:4], ["--service", "ear"])
        self.assertIn("--", words)
        self.assertIn("/home/example/bmo-ear/ear-transcribe.py", words)
        self.assertIn("--language", words)
        self.assertIn("ko", words)
        self.assertIn("--model", words)
        self.assertIn("large-v3-turbo", words)

    def test_a_cpu_installation_asks_no_card(self):
        cpu = Settings(
            arbiter=SETTINGS.arbiter,
            hub=SETTINGS.hub,
            place=SETTINGS.place,
            engine=Engine(model="large-v3-turbo", language="ko", device="cpu", compute="int8"),
        )
        with mock.patch("ear.call.read", return_value=cpu):
            self.run_mock.return_value = completed(stdout='{"transcript": "x"}\n')
            answer = self.heard()
        words = self.run_mock.call_args.args[2]
        self.assertIsNone(self.run_mock.call_args.kwargs["env"])
        self.assertNotIn("/home/example/bmo-card/turn.py", words)
        self.assertEqual(answer["device"], "cpu")

    def test_a_node_error_is_the_answer(self):
        self.run_mock.return_value = completed(
            stdout='{"error": "the card is not available"}\n', stderr=""
        )
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("the card is not available", str(raised.exception))

    def test_no_place_on_the_card_is_named(self):
        self.run_mock.return_value = completed(code=3, stderr="turn: no place on this node\n")
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("no place", str(raised.exception))
        self.assertIn("no place on this node", str(raised.exception))

    def test_a_failed_run_carries_its_last_lines(self):
        self.run_mock.return_value = completed(code=1, stderr="Traceback\nCUDA out of memory\n")
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("ended with 1", str(raised.exception))
        self.assertIn("CUDA out of memory", str(raised.exception))

    def test_an_answer_that_does_not_read_is_refused(self):
        self.run_mock.return_value = completed(stdout="Segmentation fault\n")
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("nothing that reads", str(raised.exception))

    def test_the_copy_is_removed_when_the_run_fails(self):
        self.run_mock.return_value = completed(code=1, stderr="boom\n")
        with self.assertRaises(CallError):
            self.heard()
        node.remove_copy.assert_called_once()
        self.assertEqual(self.demands.held.given_back, 1)

    def test_an_unreachable_node_is_the_answer(self):
        node.make_room.side_effect = node.NodeError("the hub console could not be run")
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("hub console", str(raised.exception))
        self.assertIn("granted-node", str(raised.exception))
        self.run_mock.assert_not_called()
        self.assertEqual(self.demands.held.given_back, 1)

    def test_the_card_is_asked_for_the_service_and_given_back(self):
        self.run_mock.return_value = completed(stdout='{"transcript": "x"}\n')
        self.heard()
        self.assertEqual(self.demands.swept, 1)
        self.assertEqual(len(self.demands.asked), 1)
        service, ref = self.demands.asked[0]
        self.assertEqual(service, "ear")
        self.assertIn("a" * 64 + ".ogg", ref)
        self.assertEqual(self.demands.held.given_back, 1)
        for one in (node.make_room, node.upload, node.remove_copy):
            self.assertEqual(one.call_args.args[1], "granted-node")

    def test_a_refused_demand_is_the_answer_and_nothing_runs(self):
        self.demands = StandInDemands(refusal="the card master places the service ear on no node")
        with self.assertRaises(CallError) as raised:
            self.heard()
        self.assertIn("no node", str(raised.exception))
        node.upload.assert_not_called()
        self.run_mock.assert_not_called()

    def test_a_demand_refused_while_waiting_is_given_back(self):
        self.demands = StandInDemands(held=StandInHeld(refusal="the card master answered 400"))
        with self.assertRaises(CallError):
            self.heard()
        self.assertEqual(self.demands.held.given_back, 1)
        self.run_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
