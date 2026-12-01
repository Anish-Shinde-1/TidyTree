# TidyTree

A simple, fast, and safe **command-line tool to organize files in a directory** by automatically grouping them into categorized folders based on file extensions.

It scans a directory, classifies files by extension, builds an in-memory move plan, and moves them into folders like:

```
documents/
images/
audio/
video/
archives/
code/
system/
other/
```

---

## Features

* Organize files by **extension-based categories** (case-insensitive)
* Supports **relative, absolute, and `~` (home) paths**
* **Dry-run mode** (`--dry-run`) to preview actions safely
* **Auto-rename on filename collisions** (`file (1).ext`), with optional `--on-conflict skip`
* **Safe handling** of hidden dotfiles (skipped by default, opt-in via `--include-hidden`), symlinks, and file-vs-folder name collisions
* **Centralized JSON move log** (`logs.json` stored in the TidyTree codebase directory) written after verified moves
* **Undo support** (`--undo`) to revert the last organized batch and clean up empty folders
* Zero external runtime dependencies (Python 3.10+ standard library only)

---

## Example

Initial directory:

```
Test/
├── file0.ini
├── file1.txt
├── file2.pdf
├── file3.docx
├── file4.xlsx
├── file5.png
├── file6.jpeg
├── file7.mp4
├── file8.mp3
└── file9.wav
```

Run:

```bash
py main.py -p Test
```

Result:

```
Test/
├── documents/
│   ├── file1.txt
│   ├── file2.pdf
│   ├── file3.docx
│   └── file4.xlsx
├── images/
│   ├── file5.png
│   └── file6.jpeg
├── audio/
│   ├── file8.mp3
│   └── file9.wav
├── video/
│   └── file7.mp4
└── system/
    └── file0.ini
```

---

## Installation

Clone the repository:

```bash
git clone https://github.com/Anish-Shinde-1/TidyTree.git
cd TidyTree
```

No external dependencies are required. Python **3.10+** is required.

Optionally install as a local CLI command (`tidytree`) via `pyproject.toml`:

```bash
pip install -e .
```

---

## Usage

```bash
py main.py -p <path_to_directory> [options]
```

### Common Commands

Organize a directory (relative, absolute, or `~` path):

```bash
py main.py -p Downloads
py main.py -p ~/Downloads
py main.py -p "C:\Users\Anish\Downloads"
```

Preview without moving any files:

```bash
py main.py -p Downloads --dry-run
```

Skip conflicting filenames instead of auto-renaming:

```bash
py main.py -p Downloads --on-conflict skip
```

Include hidden dotfiles (such as `.env` or `.gitignore`):

```bash
py main.py -p Downloads --include-hidden
```

Suppress per-file progress output:

```bash
py main.py -p Downloads --quiet
```

---

## Undo Mode

Revert the last organized run using the centralized `logs.json` stored inside the TidyTree codebase:

```bash
py main.py --undo
```

Preview an undo without modifying files:

```bash
py main.py --undo --dry-run
```

Keep empty category folders after restoring files:

```bash
py main.py --undo --keep-empty-dirs
```

---

## Logging

Each non-empty run updates the centralized **`logs.json`** file in the TidyTree codebase directory with the exact moves that succeeded:

```json
[
    {
        "name": "file5.png",
        "old_loc": "C:\\path\\to\\Test\\file5.png",
        "new_loc": "C:\\path\\to\\Test\\images\\file5.png"
    }
]
```

---

## Project Structure

```
TidyTree/
├── main.py          # CLI entry point (tidytree)
├── models.py        # Typed dataclasses for move plans and execution results
├── organizer.py     # Scanning, conflict resolution, file moves, logging, and undo
├── extmap.py        # Extension -> category mapping
├── pyproject.toml   # Package and console-script metadata
├── tests/           # Automated stdlib unittest suite
└── logs.json        # Centralized move log (generated at runtime)
```

---

## Architecture

```
Validate & Scan directory
          ↓
Classify files by extension (skip dirs, symlinks, hidden, protected)
          ↓
Generate in-memory ScanPlan
          ↓
Stage any file/folder name collisions & create folders
          ↓
Move files (auto-rename or skip on conflict, per-file error handling)
          ↓
Write succeeded moves to centralized logs.json
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```
