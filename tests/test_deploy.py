"""The tool's key and capability, as the deployment and the manifest declare them."""

import os
import shlex
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from ear.identity import Identity

ROOT = Path(__file__).resolve().parent.parent


def deploy_command(step: str) -> str:
    declaration = tomllib.loads((ROOT / "testbed.toml").read_text(encoding="utf-8"))
    return next(one["command"] for one in declaration["deploy"]["step"] if one["id"] == step)


class DeployTest(unittest.TestCase):
    def test_the_key_is_made_once_and_a_standing_one_is_left(self):
        with tempfile.TemporaryDirectory() as root:
            made = []
            for _ in range(2):
                subprocess.run(
                    ["sh", "-c", deploy_command("identity")], env=dict(os.environ, BMO_DATA_DIR=root), check=True
                )
                made.append(Identity(root, "a unit").key)
        self.assertTrue(made[0].startswith("sk-bmo-"), made)
        self.assertEqual(made[0], made[1], "a key that stands is left as it is")

    def test_the_entry_is_reached_by_room_tools_alone(self):
        entry, = tomllib.loads((ROOT / "tool.toml").read_text(encoding="utf-8"))["entry"]
        words = shlex.split(deploy_command("place-tool"))
        self.assertEqual(entry["capabilities"], ["room.tools"])
        self.assertEqual(entry["fills"], ["receiver/hearing"])
        self.assertEqual(words[words.index("--allow") + 1:], ["room.tools"])


if __name__ == "__main__":
    unittest.main()
