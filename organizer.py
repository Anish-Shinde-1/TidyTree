from pathlib import Path

def create_folders(folder_path):
    for fol_path in folder_path:
        print(f"[MKDIR] Creating folder: {fol_path}")
        fol_path.mkdir(exist_ok=True) 


def move_entities(move_plan):
    for e in move_plan:
        print(f"[MOVE] {e.old_loc} → {e.new_loc}")
        Path(e.old_loc).rename(e.new_loc)