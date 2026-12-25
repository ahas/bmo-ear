"""The executable as the tool host calls it, finding the installation's data root."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import fill_cards, write_settings
from tests.test_demand import StandInMaster

ROOT = Path(__file__).resolve().parent.parent


class ToolTest(unittest.TestCase):
    def test_the_data_root_is_the_records_the_hosts_or_the_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            voice = root / "voice.ogg"
            voice.write_bytes(b"OggS a room's voice note")
            master = StandInMaster()
            self.addCleanup(master.close)
            # A starting service holds the read open, so the call pauses nowhere.
            master._waiting = lambda made: dict(
                made, state="waiting", cards=[], reason={"code": "starting", "text": "starting"}
            )
            write_settings(root / "record")
            write_settings(root / "hosts")
            write_settings(root / "home" / ".local/share/bmo/data")
            fill_cards(root / "home", master.address)
            fill_cards(root / "empty", master.address)
            empty = str(root / "empty")
            cases = [
                ("the call's record", {"dataRoot": str(root / "record")}, {"HOME": empty}),
                ("BMO_DATA_DIR", {}, {"HOME": empty, "BMO_DATA_DIR": str(root / "hosts")}),
                ("the default place", {}, {"HOME": str(root / "home")}),
            ]
            for named, session, env in cases:
                with self.subTest(named):
                    handed = {
                        "protocol": 1,
                        "kind": "call",
                        "entry": "ear/listen",
                        "arguments": {"path": str(voice)},
                        "session": session,
                    }
                    ran = subprocess.run(
                        [sys.executable, "ear-tool.py"],
                        cwd=ROOT,
                        input=json.dumps(handed),
                        capture_output=True,
                        text=True,
                        env=env,
                    )
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                    answer = json.loads(ran.stdout)
                    self.assertTrue(answer["isError"])
                    self.assertIn("hub console could not be run", answer["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
