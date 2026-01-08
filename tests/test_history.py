from database import get_session, init_db
from main import update_patient_status, patient_history, StatusUpdate
from models import Patient, Status

# Ensure DB tables exist
init_db()

with get_session() as session:
    # Create patient
    p = Patient(opened_by="Tester", name="History User", passport_no="HH111111", status=Status.NEW, total_cost=100.0, deposit_paid=50.0)
    session.add(p)
    session.flush()

    # Make two status updates
    payload1 = StatusUpdate(new_status="In-Process", user_role="Admin", employee_name="Eve")
    update_patient_status(patient_id=p.id, payload=payload1, db=session)

    payload2 = StatusUpdate(new_status="Traveled", user_role="Admin", employee_name="Eve")
    # Ensure deposit exists to allow Traveled
    session.refresh(p)
    p.deposit_paid = 60.0
    session.add(p)
    session.flush()

    update_patient_status(patient_id=p.id, payload=payload2, db=session)

    # Fetch history
    logs = patient_history(patient_id=p.id, db=session)
    print("History count:", len(logs))
    for l in logs:
        print(l.id, l.action, l.employee_name, l.timestamp)
