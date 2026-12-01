from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main as cli


class TestPhaseCCLI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "workspace"
        self.target.mkdir()
        self.log_path = self.root / "logs.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_makes_no_changes_and_writes_no_log(self) -> None:
        (self.target / "doc.pdf").write_text("pdf", encoding="utf-8")
        (self.target / "song.mp3").write_text("mp3", encoding="utf-8")

        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["-p", str(self.target), "--dry-run"], log_path=self.log_path)

        self.assertEqual(code, 0)
        self.assertIn("[DRY-RUN] No files were moved.", out.getvalue())
        self.assertTrue((self.target / "doc.pdf").exists())
        self.assertTrue((self.target / "song.mp3").exists())
        self.assertFalse((self.target / "documents").exists())
        self.assertFalse(self.log_path.exists())

    def test_invalid_path_returns_nonzero_without_traceback(self) -> None:
        missing = self.root / "nonexistent_dir"
        err = io.StringIO()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["-p", str(missing)], log_path=self.log_path)

        self.assertEqual(code, 1)
        self.assertIn("[ERROR]", err.getvalue())

    def test_refuses_to_organize_own_codebase_directory(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        err = io.StringIO()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["-p", str(repo_root)], log_path=self.log_path)

        self.assertEqual(code, 1)
        self.assertIn("Refusing to organize TidyTree's own codebase directory", err.getvalue())

    def test_end_to_end_matches_sample_categories(self) -> None:
        sample_files = [
            "file0.ini",
            "file1.txt",
            "file2.pdf",
            "file3.docx",
            "file4.xlsx",
            "file5.png",
            "file6.jpeg",
            "file7.mp4",
            "file8.mp3",
            "file9.wav",
        ]
        for fname in sample_files:
            (self.target / fname).write_bytes(b"")

        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["-p", str(self.target)], log_path=self.log_path)

        self.assertEqual(code, 0)
        self.assertTrue((self.target / "system" / "file0.ini").is_file())
        self.assertTrue((self.target / "documents" / "file1.txt").is_file())
        self.assertTrue((self.target / "documents" / "file2.pdf").is_file())
        self.assertTrue((self.target / "documents" / "file3.docx").is_file())
        self.assertTrue((self.target / "documents" / "file4.xlsx").is_file())
        self.assertTrue((self.target / "images" / "file5.png").is_file())
        self.assertTrue((self.target / "images" / "file6.jpeg").is_file())
        self.assertTrue((self.target / "video" / "file7.mp4").is_file())
        self.assertTrue((self.target / "audio" / "file8.mp3").is_file())
        self.assertTrue((self.target / "audio" / "file9.wav").is_file())

        log_entries = json.loads(self.log_path.read_text(encoding="utf-8"))
        self.assertEqual(len(log_entries), 10)

    def test_include_hidden_flag_controls_dotfiles(self) -> None:
        (self.target / ".env").write_text("A=1", encoding="utf-8")

        out1 = io.StringIO()
        with redirect_stdout(out1):
            code1 = cli.main(["-p", str(self.target)], log_path=self.log_path)
        self.assertEqual(code1, 0)
        self.assertTrue((self.target / ".env").is_file())

        out2 = io.StringIO()
        with redirect_stdout(out2):
            code2 = cli.main(["-p", str(self.target), "--include-hidden"], log_path=self.log_path)
        self.assertEqual(code2, 0)
        self.assertTrue((self.target / "other" / ".env").is_file())

    def test_ascii_arrow_fallback_for_cp1252_console(self) -> None:
        class FakeStdout:
            encoding = "cp1252"

        with patch("sys.stdout", FakeStdout()):
            self.assertEqual(cli._arrow(), "->")

    def test_quiet_mode_suppresses_banner_and_plan(self) -> None:
        (self.target / "a.txt").write_text("hello", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["-p", str(self.target), "--quiet"], log_path=self.log_path)

        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertNotIn("=== TidyTree", text)
        self.assertNotIn("[PLAN]", text)
        self.assertIn("[SUMMARY]", text)


if __name__ == "__main__":
    unittest.main()
