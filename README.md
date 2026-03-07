# TidyTree : CLI File Organizer

A simple and fast **command-line tool to organize files in a directory** by automatically grouping them into categorized folders based on file extensions.

It scans a directory, determines file types, and moves them into folders like:

```
documents/
images/
audio/
video/
system/
```
---
## Features

* Organize files by **extension-based categories**
* Automatically **create folders when needed**
* **Dry-run mode** to preview actions safely
* Generates a **JSON move log** for transparency
* Clean **CLI output with operation stages**
* Modular architecture for easy extension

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
│
├── images/
│   ├── file5.png
│   └── file6.jpeg
│
├── audio/
│   ├── file8.mp3
│   └── file9.wav
│
├── video/
│   └── file7.mp4
│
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

No external dependencies are required.
The tool uses only Python standard library modules.

Python version:

```
Python 3.10+
```

---

## Usage

Basic usage:

```bash
py main.py -p <path_to_directory>
```
Current iteration of the tool only supports paths relative to the current working directory.

Example:

```bash
py main.py -p Downloads
```

```bash
py main.py -p ./Anish/Documents/
```

---

## Dry Run Mode

Preview what the tool will do without modifying any files.

```bash
py main.py -p Downloads --dry-run
```

Example output:

```
[PLAN] file1.txt (.txt) → documents/
[PLAN] file5.png (.png) → images/
[PLAN] file8.mp3 (.mp3) → audio/

[DRY-RUN] No files were moved.
```

---

## Logging

Each run generates a **logs.json** file containing the move plan.

Example log entry:

```json
{
  "name": "file5.png",
  "old_loc": "tc/file5.png",
  "new_loc": "tc/images/file5.png"
}
```

This log will later be used to implement **undo functionality**.

---

## Project Structure

```
TidyTree/
│
├── main.py        # CLI entry point
├── models.py      # Entity model representing file operations
├── organizer.py   # Folder creation and file movement logic
├── extmap.py      # Extension → category mapping
├── logs.json      # Generated move log
```

---

## Architecture

The program follows a simple pipeline:

```
Scan directory
      ↓
Classify files by extension
      ↓
Generate move plan
      ↓
Create folders
      ↓
Move files
      ↓
Write log
```

---

## Future Improvements

Potential features that could be added:

* Undo using the JSON log
* Recursive directory scanning
* Duplicate file detection
* Interactive mode

---