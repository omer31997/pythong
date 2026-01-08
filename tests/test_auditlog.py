from database import get_session, init_db
from main import update_patient_status
from models import Patient, Status, AuditLog
from main import StatusUpdate

# Ensure DB has the new table
init_db()

with get_session() as session:
    # Create a patient
    p = Patient(opened_by="Tester", name="Bob", passport_no="ZZ123456", status=Status.NEW, total_cost=1000.0, deposit_paid=200.0)
    session.add(p)
    session.flush()

    payload = StatusUpdate(new_status="Traveled", user_role="Admin", employee_name="Alice")
    updated = update_patient_status(patient_id=p.id, payload=payload, db=session)
    print("Updated status:", updated.status)

    logs = session.query(AuditLog).filter_by(patient_id=p.id).all()
    print("Audit logs count:", len(logs))
    for l in logs:
        print(l.action, l.employee_name)
