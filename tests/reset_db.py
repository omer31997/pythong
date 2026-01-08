from pathlib import Path
from database import DB_PATH, init_db

# Remove DB file if it exists and re-run init_db to recreate schema
if DB_PATH.exists():
    print("Removing existing DB:", DB_PATH)
    DB_PATH.unlink()

print("Initializing DB...")
init_db()
print("Done")
