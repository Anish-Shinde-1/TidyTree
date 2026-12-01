from __future__ import annotations

import json
import shutil
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Literal

from extmap import DEFAULT_CATEGORY, EXTENSION_MAP
from models import Entity, ExecutionSummary, MoveResult, ScanPlan

ConflictPolicy = Literal["rename", "skip"]

# Centralized log file stored in the codebase directory.
CODEBASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_LOG_PATH: Path = CODEBASE_DIR / "logs.json"


def validate_target_directory(
    raw_path: str | Path,
    *,
    allow_codebase_dir: bool = False,
) -> Path:
    """Resolve and validate that the target path exists, is a directory, and is safe."""
    resolved = Path(raw_path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Target directory does not exist: {resolved}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Target path is not a directory: {resolved}")
    if not allow_codebase_dir and resolved == CODEBASE_DIR:
        raise ValueError(
            f"Refusing to organize TidyTree's own codebase directory: {resolved}. "
            "Pass a different target with -p/--path."
        )
    return resolved


def resolve_conflict_path(
    destination: Path,
    reserved: set[Path] | None = None,
) -> Path:
    """Return a non-colliding destination path using 'stem (N)suffix' numbering."""
    taken = reserved or set()
    if not destination.exists() and destination not in taken:
        return destination

    stem = destination.stem
    suffix = destination.suffix
    parent = destination.parent
    counter = 1

    while True:
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists() and candidate not in taken:
            return candidate
        counter += 1


def build_move_plan(
    target_dir: Path,
    ext_map: Mapping[str, str] = EXTENSION_MAP,
    *,
    include_hidden: bool = False,
    protected_paths: Collection[Path] = (),
) -> ScanPlan:
    """Scan a single directory level and return a pure, deterministic ScanPlan."""
    resolved_dir = validate_target_directory(target_dir)
    protected_resolved = {Path(p).expanduser().resolve() for p in protected_paths}

    entities: list[Entity] = []
    folders: set[Path] = set()
    skipped_dirs: list[Path] = []
    skipped_hidden: list[Path] = []
    skipped_symlinks: list[Path] = []
    skipped_protected: list[Path] = []
    unknown_entries: list[Path] = []

    for entry in sorted(resolved_dir.iterdir(), key=lambda p: p.name.lower()):
        if entry.is_symlink():
            skipped_symlinks.append(entry)
            continue

        if entry.is_dir():
            skipped_dirs.append(entry)
            continue

        if entry.resolve() in protected_resolved:
            skipped_protected.append(entry)
            continue

        if not include_hidden and entry.name.startswith("."):
            skipped_hidden.append(entry)
            continue

        if entry.is_file():
            suffix = entry.suffix.lower()
            category = ext_map.get(suffix, DEFAULT_CATEGORY)
            dest_folder = resolved_dir / category
            folders.add(dest_folder)

            entities.append(
                Entity(
                    name=entry.name,
                    old_loc=entry,
                    new_loc=dest_folder / entry.name,
                    extension=suffix,
                    category=category,
                )
            )
        else:
            unknown_entries.append(entry)

    return ScanPlan(
        target_dir=resolved_dir,
        entities=entities,
        folders=sorted(folders, key=lambda p: p.name.lower()),
        skipped_dirs=skipped_dirs,
        skipped_hidden=skipped_hidden,
        skipped_symlinks=skipped_symlinks,
        skipped_protected=skipped_protected,
        unknown_entries=unknown_entries,
    )


def create_folders(folder_paths: Iterable[Path]) -> dict[Path, str]:
    """Create destination category folders, returning any per-folder OSError messages."""
    errors: dict[Path, str] = {}
    for folder in folder_paths:
        try:
            folder.mkdir(exist_ok=True)
        except OSError as exc:
            errors[folder] = str(exc)
    return errors


def _stage_conflicting_files(
    plan: ScanPlan,
) -> tuple[dict[Path, Path], dict[Path, str]]:
    """
    Temporarily stage any planned source file whose path matches a destination
    category folder name (e.g., an extensionless file named 'code' or 'other')
    so mkdir() can succeed without FileExistsError.
    """
    planned_sources = {e.old_loc for e in plan.entities}
    staged: dict[Path, Path] = {}
    stage_errors: dict[Path, str] = {}

    for folder in plan.folders:
        if folder.exists() and not folder.is_dir() and folder in planned_sources:
            temp_path = folder.with_name(f".tidytree_stage_{uuid.uuid4().hex}_{folder.name}")
            try:
                shutil.move(str(folder), str(temp_path))
                staged[folder] = temp_path
            except OSError as exc:
                stage_errors[folder] = str(exc)

    return staged, stage_errors


def move_entities(
    move_plan: Iterable[Entity],
    *,
    on_conflict: ConflictPolicy = "rename",
    staged_sources: Mapping[Path, Path] | None = None,
) -> ExecutionSummary:
    """Move planned entities safely with collision handling and per-file error capture."""
    summary = ExecutionSummary()
    staged_map = staged_sources or {}
    reserved: set[Path] = set()

    for entity in move_plan:
        actual_source = staged_map.get(entity.old_loc, entity.old_loc)
        destination = entity.new_loc

        if not actual_source.exists():
            summary.failed.append(
                MoveResult(
                    entity=entity,
                    status="failed",
                    reason=f"Source file not found: {entity.old_loc}",
                )
            )
            continue

        if destination.exists() or destination in reserved:
            if on_conflict == "skip":
                summary.skipped.append(
                    MoveResult(
                        entity=entity,
                        status="skipped",
                        reason=f"Destination already exists: {destination}",
                    )
                )
                continue
            destination = resolve_conflict_path(destination, reserved=reserved)

        try:
            shutil.move(str(actual_source), str(destination))
            reserved.add(destination)
            completed_entity = Entity(
                name=entity.name,
                old_loc=entity.old_loc,
                new_loc=destination,
                extension=entity.extension,
                category=entity.category,
            )
            summary.moved.append(completed_entity)
        except OSError as exc:
            summary.failed.append(
                MoveResult(
                    entity=entity,
                    status="failed",
                    reason=str(exc),
                )
            )

    return summary


def write_log(
    entities: Sequence[Entity],
    log_path: Path = DEFAULT_LOG_PATH,
) -> Path:
    """Persist completed move records as UTF-8 JSON to the centralized log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [entity.to_dict() for entity in entities]
    with log_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=4, ensure_ascii=False)
    return log_path


def read_log(log_path: Path = DEFAULT_LOG_PATH) -> list[Entity]:
    """Read and validate move records from the centralized JSON log."""
    if not log_path.exists():
        raise FileNotFoundError(f"Log file not found: {log_path}")

    with log_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    if not isinstance(raw, list):
        raise ValueError("Invalid log format: expected a JSON list of move records.")

    entities: list[Entity] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise ValueError("Invalid log entry: expected a JSON object.")
        entities.append(Entity.from_dict(item))
    return entities


def execute_plan(
    plan: ScanPlan,
    *,
    on_conflict: ConflictPolicy = "rename",
    log_path: Path = DEFAULT_LOG_PATH,
) -> ExecutionSummary:
    """Execute a ScanPlan: stage colliding names, create folders, move files, then log."""
    staged_sources, stage_errors = _stage_conflicting_files(plan)
    folder_errors = create_folders(plan.folders)
    folder_errors.update(stage_errors)

    summary = move_entities(
        plan.entities,
        on_conflict=on_conflict,
        staged_sources=staged_sources,
    )
    summary.folder_errors.update(folder_errors)

    # Only write/update the centralized log when at least one file actually moved.
    if summary.moved:
        write_log(summary.moved, log_path=log_path)

    return summary


def _cleanup_empty_dirs(directories: Iterable[Path]) -> list[Path]:
    """Remove directories only if they exist and are empty."""
    removed: list[Path] = []
    # Sort deepest paths first in case of nested directories.
    for directory in sorted(set(directories), key=lambda p: len(p.parts), reverse=True):
        if directory.exists() and directory.is_dir():
            try:
                if not any(directory.iterdir()):
                    directory.rmdir()
                    removed.append(directory)
            except OSError:
                continue
    return removed


def undo_from_log(
    log_path: Path = DEFAULT_LOG_PATH,
    *,
    dry_run: bool = False,
    on_conflict: ConflictPolicy = "rename",
    cleanup_empty_dirs: bool = True,
) -> ExecutionSummary:
    """
    Revert file moves recorded in the centralized JSON log.

    Moves each entry back from new_loc -> old_loc in reverse order, optionally
    removing category directories that become empty. When dry_run is True, no
    filesystem or log modifications are performed.
    """
    entries = read_log(log_path)
    summary = ExecutionSummary()
    if not entries:
        return summary

    reversed_entries = list(reversed(entries))
    # Defer entries whose original path is currently a directory (e.g., an
    # extensionless file named 'code' that collided with the 'code/' category)
    # so files inside that directory are restored and the empty folder removed first.
    primary: list[Entity] = []
    deferred: list[Entity] = []
    for entry in reversed_entries:
        if entry.old_loc.exists() and entry.old_loc.is_dir():
            deferred.append(entry)
        else:
            primary.append(entry)

    reserved: set[Path] = set()
    candidate_dirs: set[Path] = set()
    remaining_entries: list[Entity] = []

    def _restore_entry(entry: Entity) -> None:
        src = entry.new_loc
        dst = entry.old_loc

        if not src.exists():
            summary.skipped.append(
                MoveResult(
                    entity=entry,
                    status="skipped",
                    reason=f"Logged file no longer exists: {src}",
                )
            )
            return

        if dst.exists() or dst in reserved:
            if on_conflict == "skip":
                summary.skipped.append(
                    MoveResult(
                        entity=entry,
                        status="skipped",
                        reason=f"Original location already occupied: {dst}",
                    )
                )
                remaining_entries.append(entry)
                return
            dst = resolve_conflict_path(dst, reserved=reserved)

        restored_entity = Entity(
            name=entry.name,
            old_loc=src,
            new_loc=dst,
            extension=entry.extension,
            category=entry.category,
        )

        if dry_run:
            reserved.add(dst)
            summary.moved.append(restored_entity)
            return

        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            reserved.add(dst)
            candidate_dirs.add(src.parent)
            summary.moved.append(restored_entity)
        except OSError as exc:
            summary.failed.append(
                MoveResult(
                    entity=entry,
                    status="failed",
                    reason=str(exc),
                )
            )
            remaining_entries.append(entry)

    for entry in primary:
        _restore_entry(entry)

    if not dry_run and cleanup_empty_dirs and candidate_dirs:
        summary.removed_dirs.extend(_cleanup_empty_dirs(candidate_dirs))
        candidate_dirs.clear()

    for entry in deferred:
        _restore_entry(entry)

    if not dry_run:
        if cleanup_empty_dirs and candidate_dirs:
            summary.removed_dirs.extend(_cleanup_empty_dirs(candidate_dirs))
        # Preserve only entries that were not restored (in original chronological order).
        write_log(list(reversed(remaining_entries)), log_path=log_path)

    return summary
