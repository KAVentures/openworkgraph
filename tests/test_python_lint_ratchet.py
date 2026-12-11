"""Unit tests for the incremental lint comparison; no Ruff installation needed."""
from collections import Counter
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_python_lint_ratchet as ratchet


class PythonLintRatchetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def finding(self, filename="server/example.py", code="F821", message="undefined name", row=1):
        return {"filename": str(self.root / filename), "code": code,
                "message": message, "location": {"row": row, "column": 1}}

    def test_line_movement_does_not_create_new_debt(self):
        old = ratchet.diagnostic_counts([self.finding(row=1)], self.root)
        new = ratchet.diagnostic_counts([self.finding(row=20)], self.root)
        self.assertEqual(ratchet.increases(old, new), Counter())

    def test_multiplicity_is_preserved(self):
        item = self.finding()
        old = ratchet.diagnostic_counts([item], self.root)
        new = ratchet.diagnostic_counts([item, item], self.root)
        self.assertEqual(ratchet.increases(old, new), Counter({("server/example.py", "F821", "undefined name"): 1}))

    def test_improvement_in_one_file_does_not_offset_another(self):
        old = ratchet.diagnostic_counts([self.finding("server/a.py")], self.root)
        new = ratchet.diagnostic_counts([self.finding("server/b.py")], self.root)
        self.assertEqual(ratchet.increases(old, new), new)

    def test_relative_paths_are_normalized(self):
        row = self.finding()
        row["filename"] = "server/example.py"
        self.assertEqual(ratchet.diagnostic_counts([row], self.root),
                         ratchet.diagnostic_counts([self.finding()], self.root))

    def test_outside_tree_is_rejected(self):
        with self.assertRaises(ValueError):
            ratchet.diagnostic_counts([self.finding("../outside.py")], self.root)

    def test_malformed_diagnostics_fail_closed(self):
        for value in (None, {}, [None], [{"filename": "x.py", "code": "F821"}]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ratchet.diagnostic_counts(value, self.root)

    def test_tool_failure_is_not_a_clean_scan(self):
        with patch.object(ratchet.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 2, "[]", "tool error")):
            with self.assertRaises(RuntimeError):
                ratchet.scan(self.root)

    def test_inconsistent_exit_status_is_rejected(self):
        with patch.object(ratchet.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 1, "[]", "")):
            with self.assertRaises(RuntimeError):
                ratchet.scan(self.root)

    def test_same_checkout_is_rejected(self):
        self.assertEqual(ratchet.main(["--base", str(self.root), "--head", str(self.root)]), 2)


if __name__ == "__main__":
    unittest.main()
