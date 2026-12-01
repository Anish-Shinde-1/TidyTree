from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from models import ExecutionSummary, ScanPlan
from organizer import DEFAULT_LOG_PATH, build_move_plan, execute_plan, undo_from_log


def _arrow() -> str:
    """Return a Unicode arrow when stdout supports it, else an ASCII fallback."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        "→".encode(encoding)
        return "→"
    except (UnicodeEncodeError, LookupError):
        return "->"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tidytree",
        description="Organize files in a directory into category folders by extension.",
        epilog="Built by Anish Shinde.",
    )
    parser.add_argument(
        "-p",
        "--path",
        metavar="PATH",
        default=".",
        help="Path of the directory to organize (default: current directory)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned operations without modifying any files",
    )
    parser.add_argument(
        "--undo",
        action="store_true",
        help="Revert file moves recorded in the centralized logs.json",
    )
    parser.add_argument(
        "--keep-empty-dirs",
        action="store_true",
        help="When used with --undo, keep empty category folders instead of removing them",
    )
    parser.add_argument(
        "--on-conflict",
        choices=("rename", "skip"),
        default="rename",
        help="How to handle destination filename collisions (default: rename)",
    )
    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="Include hidden dotfiles (e.g., .env, .gitignore) when organizing",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress per-file progress output and show only errors/summary",
    )
    return parser


def _print_plan(plan: ScanPlan, *, quiet: bool) -> None:
    if quiet:
        return

    arrow = _arrow()
    print(f"[INFO] Target directory: {plan.target_dir}\n")
    print("[SCAN] Scanning directory...\n")

    for directory in plan.skipped_dirs:
        print(f"[SKIP] Directory detected: {directory.name}")
    for link in plan.skipped_symlinks:
        print(f"[SKIP] Symlink detected: {link.name}")
    for hidden in plan.skipped_hidden:
        print(f"[SKIP] Hidden file detected: {hidden.name}")
    for protected in plan.skipped_protected:
        print(f"[SKIP] Protected file detected: {protected.name}")
    for unknown in plan.unknown_entries:
        print(f"[WARN] Unknown entry: {unknown.name}")

    for entity in plan.entities:
        ext_label = entity.extension or "(none)"
        print(f"[PLAN] {entity.name} ({ext_label}) {arrow} {entity.category}/")


def _print_summary(summary: ExecutionSummary, *, log_path: Path, quiet: bool) -> None:
    arrow = _arrow()
    if not quiet:
        for folder, err in summary.folder_errors.items():
            print(f"[ERROR] Failed to prepare folder '{folder}': {err}", file=sys.stderr)
        for moved in summary.moved:
            print(f"[MOVE] {moved.old_loc} {arrow} {moved.new_loc}")
        for skipped in summary.skipped:
            print(f"[SKIP] {skipped.entity.name}: {skipped.reason}")

    for failed in summary.failed:
        print(f"[ERROR] {failed.entity.name}: {failed.reason}", file=sys.stderr)

    print(
        f"\n[SUMMARY] Moved: {len(summary.moved)} | "
        f"Skipped: {len(summary.skipped)} | "
        f"Failed: {len(summary.failed)}"
    )
    if summary.moved:
        print(f"[LOG] Move log updated: {log_path}")


def _run_undo(
    *,
    log_path: Path,
    dry_run: bool,
    on_conflict: str,
    cleanup_empty_dirs: bool,
    quiet: bool,
) -> int:
    arrow = _arrow()
    try:
        summary = undo_from_log(
            log_path=log_path,
            dry_run=dry_run,
            on_conflict=on_conflict,  # type: ignore[arg-type]
            cleanup_empty_dirs=cleanup_empty_dirs,
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if not summary.moved and not summary.skipped and not summary.failed:
        if not quiet:
            print("[INFO] No logged moves to undo.\n")
        return 0

    tag = "[PLAN-UNDO]" if dry_run else "[UNDO]"
    if not quiet:
        for entry in summary.moved:
            print(f"{tag} {entry.old_loc} {arrow} {entry.new_loc}")
        for skipped in summary.skipped:
            print(f"[SKIP] {skipped.entity.name}: {skipped.reason}")
        for removed in summary.removed_dirs:
            print(f"[RMDIR] Removed empty folder: {removed}")

    for failed in summary.failed:
        print(f"[ERROR] {failed.entity.name}: {failed.reason}", file=sys.stderr)

    if dry_run:
        if not quiet:
            print(
                f"\n[DRY-RUN] Would restore {len(summary.moved)} file(s). "
                "No files were modified.\n"
            )
        return 0

    print(
        f"\n[SUMMARY] Restored: {len(summary.moved)} | "
        f"Skipped: {len(summary.skipped)} | "
        f"Failed: {len(summary.failed)} | "
        f"Removed folders: {len(summary.removed_dirs)}"
    )
    if summary.failed:
        print("[WARN] Undo completed with errors.\n", file=sys.stderr)
        return 1

    if not quiet:
        print("[SUCCESS] Undo complete.\n")
    return 0


def main(argv: Sequence[str] | None = None, *, log_path: Path = DEFAULT_LOG_PATH) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.quiet:
        print("\n=== TidyTree File Organizer ===\n")

    if args.undo:
        return _run_undo(
            log_path=log_path,
            dry_run=args.dry_run,
            on_conflict=args.on_conflict,
            cleanup_empty_dirs=not args.keep_empty_dirs,
            quiet=args.quiet,
        )

    try:
        plan = build_move_plan(
            Path(args.path),
            include_hidden=args.include_hidden,
            protected_paths=[log_path],
        )
    except (FileNotFoundError, NotADirectoryError, PermissionError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    _print_plan(plan, quiet=args.quiet)

    if not plan.entities:
        if not args.quiet:
            print("\n[INFO] No files to organize.\n")
        return 0

    if args.dry_run:
        if not args.quiet:
            print("\n[DRY-RUN] No files were moved.\n")
        return 0

    summary = execute_plan(
        plan,
        on_conflict=args.on_conflict,
        log_path=log_path,
    )
    _print_summary(summary, log_path=log_path, quiet=args.quiet)

    if summary.failed or summary.folder_errors:
        print("[WARN] Completed with errors.\n", file=sys.stderr)
        return 1

    if not args.quiet:
        print("[SUCCESS] File organization complete.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
