from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import main as cli
from organizer import build_move_plan, execute_plan, undo_from_log


class TestPhaseDUndo(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "workspace"
        self.target.mkdir()
        self.log_path = self.root / "logs.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_organize_then_undo_restores_files_and_cleans_empty_folders(self) -> None:
        (self.target / "a.txt").write_text("alpha", encoding="utf-8")
        (self.target / "b.png").write_text("beta", encoding="utf-8")
        (self.target / "c.mp3").write_text("gamma", encoding="utf-8")

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["-p", str(self.target)], log_path=self.log_path), 0)

        self.assertTrue((self.target / "documents" / "a.txt").is_file())
        self.assertTrue((self.target / "images" / "b.png").is_file())
        self.assertTrue((self.target / "audio" / "c.mp3").is_file())

        undo_out = io.StringIO()
        with redirect_stdout(undo_out):
            self.assertEqual(cli.main(["--undo"], log_path=self.log_path), 0)

        self.assertEqual((self.target / "a.txt").read_text(encoding="utf-8"), "alpha")
        self.assertEqual((self.target / "b.png").read_text(encoding="utf-8"), "beta")
        self.assertEqual((self.target / "c.mp3").read_text(encoding="utf-8"), "gamma")
        self.assertFalse((self.target / "documents").exists())
        self.assertFalse((self.target / "images").exists())
        self.assertFalse((self.target / "audio").exists())
        # Log cleared after full restore
        self.assertEqual(json.loads(self.log_path.read_text(encoding="utf-8")), [])

    def test_undo_dry_run_does_not_modify_files_or_log(self) -> None:
        (self.target / "note.txt").write_text("hello", encoding="utf-8")
        plan = build_move_plan(self.target)
        execute_plan(plan, log_path=self.log_path)

        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["--undo", "--dry-run"], log_path=self.log_path)

        self.assertEqual(code, 0)
        self.assertIn("[DRY-RUN] Would restore 1 file(s).", out.getvalue())
        self.assertTrue((self.target / "documents" / "note.txt").is_file())
        self.assertFalse((self.target / "note.txt").exists())
        self.assertEqual(len(json.loads(self.log_path.read_text(encoding="utf-8"))), 1)

    def test_undo_preserves_non_empty_category_folder(self) -> None:
        (self.target / "a.txt").write_text("moved", encoding="utf-8")
        plan = build_move_plan(self.target)
        execute_plan(plan, log_path=self.log_path)

        # User adds another file into documents/ after organizing
        (self.target / "documents" / "extra.txt").write_text("keep me", encoding="utf-8")

        summary = undo_from_log(log_path=self.log_path)
        self.assertEqual(len(summary.moved), 1)
        self.assertEqual(summary.removed_dirs, [])
        self.assertTrue((self.target / "a.txt").is_file())
        self.assertTrue((self.target / "documents" / "extra.txt").is_file())

    def test_undo_with_keep_empty_dirs_flag(self) -> None:
        (self.target / "a.txt").write_text("x", encoding="utf-8")
        execute_plan(build_move_plan(self.target), log_path=self.log_path)

        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["--undo", "--keep-empty-dirs"], log_path=self.log_path)

        self.assertEqual(code, 0)
        self.assertTrue((self.target / "a.txt").is_file())
        self.assertTrue((self.target / "documents").is_dir())

    def test_undo_handles_collision_at_original_location_via_auto_rename(self) -> None:
        (self.target / "report.txt").write_text("original", encoding="utf-8")
        execute_plan(build_move_plan(self.target), log_path=self.log_path)

        # A newer file now occupies the original path
        (self.target / "report.txt").write_text("newer", encoding="utf-8")

        summary = undo_from_log(log_path=self.log_path, on_conflict="rename")
        self.assertEqual(len(summary.moved), 1)
        self.assertEqual((self.target / "report.txt").read_text(encoding="utf-8"), "newer")
        self.assertEqual((self.target / "report (1).txt").read_text(encoding="utf-8"), "original")

    def test_undo_roundtrip_with_file_named_like_category_folder(self) -> None:
        (self.target / "code").write_text("plain file named code", encoding="utf-8")
        (self.target / "app.py").write_text("print(1)", encoding="utf-8")

        execute_plan(build_move_plan(self.target), log_path=self.log_path)
        summary = undo_from_log(log_path=self.log_path)

        self.assertEqual(summary.failed, [])
        self.assertEqual((self.target / "code").read_text(encoding="utf-8"), "plain file named code")
        self.assertEqual((self.target / "app.py").read_text(encoding="utf-8"), "print(1)")
        self.assertFalse((self.target / "other").exists())

    def test_undo_missing_log_returns_error(self) -> None:
        err = io.StringIO()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--undo"], log_path=self.log_path)
        self.assertEqual(code, 1)
        self.assertIn("[ERROR]", err.getvalue())

    def test_undo_skips_missing_logged_file(self) -> None:
        (self.target / "temp.txt").write_text("bye", encoding="utf-8")
        execute_plan(build_move_plan(self.target), log_path=self.log_path)
        (self.target / "documents" / "temp.txt").unlink()

        summary = undo_from_log(log_path=self.log_path)
        self.assertEqual(summary.moved, [])
        self.assertEqual(len(summary.skipped), 1)


if __name__ == "__main__":
    unittest.main()
