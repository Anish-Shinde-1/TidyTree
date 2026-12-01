from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from models import Entity
from organizer import (
    CODEBASE_DIR,
    DEFAULT_LOG_PATH,
    build_move_plan,
    execute_plan,
    read_log,
    resolve_conflict_path,
    validate_target_directory,
)


class TestModels(unittest.TestCase):
    def test_entity_roundtrip_dict(self) -> None:
        old_p = Path("/tmp/a/file1.txt")
        new_p = Path("/tmp/a/documents/file1.txt")
        entity = Entity(
            name="file1.txt",
            old_loc=old_p,
            new_loc=new_p,
            extension=".txt",
            category="documents",
        )
        as_dict = entity.to_dict()
        self.assertEqual(
            as_dict,
            {
                "name": "file1.txt",
                "old_loc": str(old_p),
                "new_loc": str(new_p),
            },
        )
        restored = Entity.from_dict(as_dict)
        self.assertEqual(restored.name, "file1.txt")
        self.assertEqual(restored.old_loc, old_p)
        self.assertEqual(restored.new_loc, new_p)
        self.assertEqual(restored.extension, ".txt")
        self.assertEqual(restored.category, "documents")

    def test_entity_from_dict_missing_field_raises(self) -> None:
        with self.assertRaises(ValueError):
            Entity.from_dict({"name": "a.txt", "old_loc": "x"})


class TestPhaseABOrganizer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "target"
        self.target.mkdir()
        self.log_path = self.root / "central_logs.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_default_log_path_is_centralized_in_codebase(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        self.assertEqual(DEFAULT_LOG_PATH, repo_root / "logs.json")

    def test_validate_target_directory_errors(self) -> None:
        missing = self.root / "does_not_exist"
        with self.assertRaises(FileNotFoundError):
            validate_target_directory(missing)

        file_path = self.target / "single.txt"
        file_path.write_text("hi", encoding="utf-8")
        with self.assertRaises(NotADirectoryError):
            validate_target_directory(file_path)

        with self.assertRaises(ValueError):
            validate_target_directory(CODEBASE_DIR)

    def test_plan_classification_case_insensitive_and_unknown_extension(self) -> None:
        (self.target / "PHOTO.JPG").write_bytes(b"img")
        (self.target / "notes.TXT").write_bytes(b"txt")
        (self.target / "README").write_bytes(b"noext")
        (self.target / "archive.unknownext").write_bytes(b"unk")
        (self.target / "subfolder").mkdir()

        plan = build_move_plan(self.target)
        by_name = {e.name: e for e in plan.entities}

        self.assertEqual(len(plan.entities), 4)
        self.assertEqual(by_name["PHOTO.JPG"].category, "images")
        self.assertEqual(by_name["notes.TXT"].category, "documents")
        self.assertEqual(by_name["README"].category, "other")
        self.assertEqual(by_name["archive.unknownext"].category, "other")
        self.assertEqual([d.name for d in plan.skipped_dirs], ["subfolder"])
        self.assertEqual([f.name for f in plan.folders], ["documents", "images", "other"])

    def test_hidden_files_skipped_by_default_and_included_when_opted_in(self) -> None:
        (self.target / ".gitignore").write_text("*.pyc", encoding="utf-8")
        (self.target / ".env").write_text("KEY=1", encoding="utf-8")
        (self.target / "app.py").write_text("print(1)", encoding="utf-8")

        default_plan = build_move_plan(self.target)
        self.assertEqual([e.name for e in default_plan.entities], ["app.py"])
        self.assertEqual(sorted(p.name for p in default_plan.skipped_hidden), [".env", ".gitignore"])

        included_plan = build_move_plan(self.target, include_hidden=True)
        self.assertEqual(sorted(e.name for e in included_plan.entities), [".env", ".gitignore", "app.py"])
        self.assertEqual(included_plan.skipped_hidden, [])

    def test_protected_paths_are_never_moved(self) -> None:
        central_log = self.target / "logs.json"
        central_log.write_text("[]", encoding="utf-8")
        (self.target / "data.json").write_text("{}", encoding="utf-8")

        plan = build_move_plan(self.target, protected_paths=[central_log])
        self.assertEqual([e.name for e in plan.entities], ["data.json"])
        self.assertEqual([p.name for p in plan.skipped_protected], ["logs.json"])

    def test_symlinks_are_skipped_safely(self) -> None:
        real_file = self.root / "outside.txt"
        real_file.write_text("secret", encoding="utf-8")
        link_path = self.target / "link.txt"
        try:
            os.symlink(real_file, link_path)
        except OSError:
            self.skipTest("Symlink creation requires elevated privileges on this OS")

        plan = build_move_plan(self.target)
        self.assertEqual(plan.entities, [])
        self.assertEqual([p.name for p in plan.skipped_symlinks], ["link.txt"])

    def test_auto_rename_on_filename_collision(self) -> None:
        docs_dir = self.target / "documents"
        docs_dir.mkdir()
        (docs_dir / "report.pdf").write_text("old version", encoding="utf-8")
        (docs_dir / "report (1).pdf").write_text("second version", encoding="utf-8")
        (self.target / "report.pdf").write_text("newest version", encoding="utf-8")

        plan = build_move_plan(self.target)
        summary = execute_plan(plan, on_conflict="rename", log_path=self.log_path)

        self.assertEqual(len(summary.moved), 1)
        moved = summary.moved[0]
        self.assertEqual(moved.new_loc.name, "report (2).pdf")
        self.assertEqual((docs_dir / "report.pdf").read_text(encoding="utf-8"), "old version")
        self.assertEqual((docs_dir / "report (1).pdf").read_text(encoding="utf-8"), "second version")
        self.assertEqual((docs_dir / "report (2).pdf").read_text(encoding="utf-8"), "newest version")

        logged = read_log(self.log_path)
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0].new_loc, docs_dir / "report (2).pdf")

    def test_skip_policy_on_filename_collision(self) -> None:
        docs_dir = self.target / "documents"
        docs_dir.mkdir()
        (docs_dir / "report.pdf").write_text("existing", encoding="utf-8")
        (self.target / "report.pdf").write_text("incoming", encoding="utf-8")

        plan = build_move_plan(self.target)
        summary = execute_plan(plan, on_conflict="skip", log_path=self.log_path)

        self.assertEqual(summary.moved, [])
        self.assertEqual(len(summary.skipped), 1)
        self.assertTrue((self.target / "report.pdf").exists())
        self.assertEqual((docs_dir / "report.pdf").read_text(encoding="utf-8"), "existing")
        self.assertFalse(self.log_path.exists())

    def test_file_vs_category_folder_name_collision_including_other(self) -> None:
        # Both 'code' and 'other' exist as extensionless files in target!
        (self.target / "code").write_text("file named code", encoding="utf-8")
        (self.target / "other").write_text("file named other", encoding="utf-8")
        (self.target / "app.py").write_text("print('ok')", encoding="utf-8")

        plan = build_move_plan(self.target)
        summary = execute_plan(plan, on_conflict="rename", log_path=self.log_path)

        self.assertEqual(summary.failed, [])
        self.assertEqual(summary.folder_errors, {})
        self.assertEqual(len(summary.moved), 3)
        self.assertEqual((self.target / "code" / "app.py").read_text(encoding="utf-8"), "print('ok')")
        self.assertEqual((self.target / "other" / "code").read_text(encoding="utf-8"), "file named code")
        self.assertEqual((self.target / "other" / "other").read_text(encoding="utf-8"), "file named other")

    def test_partial_failure_logs_only_succeeded_moves(self) -> None:
        (self.target / "a.txt").write_text("a", encoding="utf-8")
        (self.target / "b.txt").write_text("b", encoding="utf-8")

        plan = build_move_plan(self.target)
        real_move = __import__("shutil").move

        def flaky_move(src: str, dst: str):
            if Path(src).name == "b.txt":
                raise PermissionError("File is locked")
            return real_move(src, dst)

        with patch("organizer.shutil.move", side_effect=flaky_move):
            summary = execute_plan(plan, log_path=self.log_path)

        self.assertEqual([e.name for e in summary.moved], ["a.txt"])
        self.assertEqual(len(summary.failed), 1)
        self.assertEqual(summary.failed[0].entity.name, "b.txt")

        logged = json.loads(self.log_path.read_text(encoding="utf-8"))
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0]["name"], "a.txt")

    def test_empty_run_does_not_overwrite_existing_log(self) -> None:
        sentinel = [{"name": "prev.txt", "old_loc": "a", "new_loc": "b"}]
        self.log_path.write_text(json.dumps(sentinel), encoding="utf-8")

        plan = build_move_plan(self.target)
        summary = execute_plan(plan, log_path=self.log_path)

        self.assertEqual(summary.moved, [])
        self.assertEqual(json.loads(self.log_path.read_text(encoding="utf-8")), sentinel)

    def test_resolve_conflict_path_with_reserved_set(self) -> None:
        dest = self.target / "dup.txt"
        dest.write_text("0", encoding="utf-8")
        reserved = {self.target / "dup (1).txt"}
        resolved = resolve_conflict_path(dest, reserved=reserved)
        self.assertEqual(resolved, self.target / "dup (2).txt")


if __name__ == "__main__":
    unittest.main()
