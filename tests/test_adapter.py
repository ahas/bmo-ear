"""The card master's adapter: the last line it reads, and the answers it gives."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import adapter
from tests.support import write_settings


def run_adapter(*args, data_root):
    said = io.StringIO()
    with mock.patch.object(sys, "argv", ["adapter.py", *args]), \
            mock.patch.dict(os.environ, {"BMO_DATA_DIR": data_root}), \
            contextlib.redirect_stdout(said):
        code = adapter.main()
    return code, json.loads(said.getvalue().strip().splitlines()[-1])


class AdapterTest(unittest.TestCase):
    def test_placed_names_the_placed_nodes(self):
        with tempfile.TemporaryDirectory() as empty:
            code, answer = run_adapter("placed", "--placed", "example-node", data_root=empty)
        self.assertEqual(code, 0)
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["nodes"], ["example-node"])

    def test_a_missing_settings_file_is_a_failing_answer(self):
        with tempfile.TemporaryDirectory() as empty:
            code, answer = run_adapter("health", "--node", "example-node", "--placed", "example-node",
                                       data_root=empty)
        self.assertEqual(code, 1)
        self.assertFalse(answer["ok"])
        self.assertEqual(answer["state"], "failing")
        self.assertIn("settings", answer["detail"])

    def test_the_verb_acts_on_the_node_the_master_names(self):
        with tempfile.TemporaryDirectory() as empty:
            write_settings(empty)
            code, answer = run_adapter("health", "--node", "another-node",
                                       "--placed", "example-node,another-node", data_root=empty)
        # The example console does not stand, so the health check fails on the road to that node.
        self.assertEqual(code, 1)
        self.assertEqual(answer["node"], "another-node")
        self.assertIn("hub console", answer["detail"])

    def test_stop_starts_nothing(self):
        with tempfile.TemporaryDirectory() as empty:
            write_settings(empty)
            code, answer = run_adapter("stop", "--node", "example-node", "--placed", "example-node",
                                       data_root=empty)
        self.assertEqual(code, 0)
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["state"], "stopped")


if __name__ == "__main__":
    unittest.main()
