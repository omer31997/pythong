import sqlite3
from database import DB_PATH

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

print("Checking schema and rebuilding audit_logs table to new schema...")

# Start a transaction
try:
    cur.execute("PRAGMA foreign_keys=OFF")
    cur.execute("BEGIN TRANSACTION")

    # Create new table with desired schema
    cur.execute('''
        CREATE TABLE IF NOT EXISTS audit_logs_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            employee_name TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Copy data from old table (use performed_by if employee_name is NULL)
    cur.execute('''
        INSERT INTO audit_logs_new (id, patient_id, action, employee_name, timestamp)
        SELECT id, patient_id, action,
               COALESCE(employee_name, performed_by, '') as employee_name,
               timestamp
        FROM audit_logs
    ''')

    # Drop old table and rename new
    cur.execute('''
        DROP TABLE audit_logs
    ''')
    cur.execute('''
        ALTER TABLE audit_logs_new RENAME TO audit_logs
    ''')

    cur.execute("COMMIT")
    print("Rebuilt audit_logs table successfully.")
except Exception as e:
    print("Migration failed:", e)
    cur.execute("ROLLBACK")
finally:
    cur.execute("PRAGMA foreign_keys=ON")
    conn.close()
