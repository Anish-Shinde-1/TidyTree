from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Mapping

MoveStatus = Literal["moved", "skipped", "failed"]


@dataclass(frozen=True, slots=True)
class Entity:
    """Represents a planned or completed single-file move operation."""

    name: str
    old_loc: Path
    new_loc: Path
    extension: str = ""
    category: str = "other"

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "old_loc": str(self.old_loc),
            "new_loc": str(self.new_loc),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, str]) -> Entity:
        try:
            name = str(data["name"])
            old_loc = Path(data["old_loc"])
            new_loc = Path(data["new_loc"])
        except KeyError as exc:
            raise ValueError(f"Missing required log field: {exc}") from exc

        return cls(
            name=name,
            old_loc=old_loc,
            new_loc=new_loc,
            extension=old_loc.suffix.lower(),
            category=new_loc.parent.name,
        )


@dataclass(frozen=True, slots=True)
class MoveResult:
    """Outcome of attempting to move a single file."""

    entity: Entity
    status: MoveStatus
    actual_new_loc: Path | None = None
    reason: str | None = None


@dataclass(slots=True)
class ExecutionSummary:
    """Aggregated results of executing a move or undo batch."""

    moved: list[Entity] = field(default_factory=list)
    skipped: list[MoveResult] = field(default_factory=list)
    failed: list[MoveResult] = field(default_factory=list)
    folder_errors: dict[Path, str] = field(default_factory=dict)
    removed_dirs: list[Path] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ScanPlan:
    """Pure in-memory plan produced by scanning a target directory."""

    target_dir: Path
    entities: list[Entity]
    folders: list[Path]
    skipped_dirs: list[Path] = field(default_factory=list)
    skipped_hidden: list[Path] = field(default_factory=list)
    skipped_symlinks: list[Path] = field(default_factory=list)
    skipped_protected: list[Path] = field(default_factory=list)
    unknown_entries: list[Path] = field(default_factory=list)
