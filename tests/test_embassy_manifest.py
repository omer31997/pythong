from database import get_session, init_db
from main import embassy_manifest
from models import Patient, Status, AuditLog
from datetime import datetime, timedelta

init_db()

with get_session() as session:
    now = datetime.utcnow()

    # Patient currently traveled, traveled 10 days ago
    p1 = Patient(opened_by="Consul", name="Traveling", passport_no="T1", status=Status.TRAVELED)
    # Patient traveled 40 days ago (flagged)
    p2 = Patient(opened_by="Consul", name="Flagged", passport_no="F1", status=Status.TRAVELED)
    # Patient in Start Treatment, with start 35 days ago (flagged)
    p3 = Patient(opened_by="Consul", name="StartLong", passport_no="S1", status=Status.START_TREATMENT)
    session.add_all([p1, p2, p3])
    session.flush()

    a1 = AuditLog(patient_id=p1.id, action="X changed status to Traveled", employee_name="X", timestamp=now - timedelta(days=10))
    a2 = AuditLog(patient_id=p2.id, action="X changed status to Traveled", employee_name="X", timestamp=now - timedelta(days=40))
    a3 = AuditLog(patient_id=p3.id, action="X changed status to Start Treatment", employee_name="X", timestamp=now - timedelta(days=35))

    session.add_all([a1, a2, a3])
    session.flush()

    manifest = embassy_manifest(db=session)
    print("Manifest:", manifest)
    flagged = [m for m in manifest if m["flagged"]]
    print("Flagged count:", len(flagged))
