import sqlite3
from database import DB_PATH

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# Add employee_name column if it doesn't exist
try:
    cur.execute("ALTER TABLE audit_logs ADD COLUMN employee_name TEXT")
    print("Added column employee_name")
except Exception as e:
    print("Could not add column (may already exist):", e)

# If performed_by column exists, copy values
try:
    cur.execute("UPDATE audit_logs SET employee_name = performed_by WHERE employee_name IS NULL")
    print("Copied performed_by -> employee_name")
except Exception as e:
    print("Could not migrate data (performed_by may not exist):", e)

conn.commit()
conn.close()
print("Migration complete")
