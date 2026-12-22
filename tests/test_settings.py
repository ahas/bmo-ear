"""The installation's settings file (docs/setup.md)."""

import tempfile
import unittest
from pathlib import Path

from ear.settings import DEFAULT_ARBITER, SettingsError, read
from tests.support import EXAMPLE, write_settings


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_reads_every_table(self):
        write_settings(self.root)
        settings = read(self.root)
        self.assertEqual(settings.arbiter.address, "http://127.0.0.1:7440")
        self.assertEqual(settings.hub.console, "/opt/example/console.ts")
        self.assertEqual(settings.place.service, "ear")
        self.assertEqual(settings.engine.model, "large-v3-turbo")
        self.assertEqual(settings.engine.language, "ko")

    def test_the_master_on_the_loopback_where_none_is_named(self):
        write_settings(self.root, EXAMPLE.replace('[arbiter]\naddress = "http://127.0.0.1:7440"\n', ""))
        self.assertEqual(read(self.root).arbiter.address, DEFAULT_ARBITER)

    def test_settings_that_are_refused_say_why(self):
        cases = [
            (None, ["does not stand"]),
            ("[hub\nbun = 1", ["does not read"]),
            ('[node]\nagent = "example-node"\n' + EXAMPLE, ["[node]", "card master names the node"]),
            (EXAMPLE.replace('"http://127.0.0.1:7440"', '"127.0.0.1:7440"'), ["[arbiter] address"]),
            (EXAMPLE.replace("[engine]\n", "[other]\n"), ["[engine]"]),
            (EXAMPLE.replace('service = "ear"\n', ""), ["[place]", "service"]),
            (EXAMPLE.replace('device = "cuda"', 'device = "tpu"'), ["cuda or cpu"]),
            (EXAMPLE.replace('root = "/home/example/bmo-ear"', 'root = "bmo-ear"'), ["absolute"]),
        ]
        for number, (text, said) in enumerate(cases):
            with self.subTest(said[0]):
                root = self.root / str(number)
                if text is not None:
                    write_settings(root, text)
                with self.assertRaises(SettingsError) as raised:
                    read(root)
                for words in said:
                    self.assertIn(words, str(raised.exception))

if __name__ == "__main__":
    unittest.main()
