import argparse
from pathlib import Path
from extmap import EXTENSION_MAP
import json
import shutil
from models import Entity
from organizer import create_folders, move_entities

print("\n=== File Organizer ===\n")

arg_parser = argparse.ArgumentParser(
            prog="dirscan",
            description="Scan and view details about directories\n",
            epilog="This tool is built by Anish Shinde.")

arg_parser.add_argument(
    "-p", "--path",
    metavar="PATH",
    default=".",
    help = "Path of the directory to be scanned"
)

arg_parser.add_argument(
    "--dry-run",
    action="store_true",
    help="Show what would happen without moving files"
)

args = arg_parser.parse_args()

path = Path(args.path)
resolved_path = path.resolve()

print(f"[INFO] Target directory: {resolved_path}\n")

ext_map = EXTENSION_MAP
move_plan = []
move_plan_str = []
folder_path = [] 

print("[SCAN] Scanning directory...\n")

for entity in path.iterdir():
    
    if entity.is_dir():
        print(f"[SKIP] Directory detected: {entity.name}")
    
    elif entity.is_file():
        suffix = entity.suffix.lower()
        category = ext_map.get(suffix, "other")

        fol_path = resolved_path / category
        if fol_path not in folder_path:
            folder_path.append(fol_path)

        old_loc = resolved_path / entity.name
        new_loc = resolved_path / category / entity.name
        
        print(f"[PLAN] {entity.name}")
        print(f"       extension : {suffix}")
        print(f"       category  : {category}")
        print(f"       move      : {old_loc} → {new_loc}\n")
        
        e = Entity(entity.name, old_loc, new_loc)
        move_plan.append(e)
        move_plan_str.append(e.to_dict())
        
    else:
        print(f"[WARN] Unknown entry: {entity.name}")


if args.dry_run:
    print("\n[DRY-RUN] No files will be moved.")
    print("[DRY-RUN] Planned operations only.\n")
else:
    print("\n[LOG] Writing move plan to logs.json...\n")
    with open("logs.json", "w") as file:  
        json.dump(move_plan_str, file, indent=4)
        
    print("[ACTION] Creating destination folders...")
    create_folders(folder_path)

    print("[ACTION] Moving files...")
    move_entities(move_plan)

    print("\n[SUCCESS] File organization complete.\n")