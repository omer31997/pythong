from database import get_session, init_db
from main import embassy_status
from models import Patient, Status, AuditLog
from datetime import datetime, timedelta

init_db()

with get_session() as session:
    # Create patients
    p1 = Patient(opened_by="Consul", name="Arrived", passport_no="A1", status=Status.TRAVELED)
    p2 = Patient(opened_by="Consul", name="ReturnedUser", passport_no="R1", status=Status.RETURNED)
    p3 = Patient(opened_by="Consul", name="LongStay", passport_no="L1", status=Status.START_TREATMENT)
    session.add_all([p1, p2, p3])
    session.flush()

    now = datetime.utcnow()
    # Arrival within 10 days
    a1 = AuditLog(patient_id=p1.id, action="User changed status to Traveled", employee_name="X", timestamp=now - timedelta(days=10))
    # Return within 5 days
    a2 = AuditLog(patient_id=p2.id, action="User changed status to Returned", employee_name="X", timestamp=now - timedelta(days=5))
    # Long stay start entry 40 days ago
    a3 = AuditLog(patient_id=p3.id, action="User changed status to Start Treatment", employee_name="X", timestamp=now - timedelta(days=40))

    session.add_all([a1, a2, a3])
    session.flush()

    report = embassy_status(db=session)
    print(report)
