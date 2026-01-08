from database import get_session, init_db
from main import admin_unlock
from models import Patient, Status
from fastapi import HTTPException

init_db()

with get_session() as session:
    p = Patient(opened_by="Admin", name="LockedUser", passport_no="LU1", status=Status.NEW, total_cost=0.0, deposit_paid=0.0, is_locked=True)
    session.add(p)
    session.flush()

    # Admin can unlock
    res = admin_unlock(patient_id=p.id, user_role="Admin", db=session)
    print("Unlocked:", res.is_locked)

    # Non-admin cannot unlock
    try:
        admin_unlock(patient_id=p.id, user_role="Staff", db=session)
    except HTTPException as e:
        print("Non-admin status code:", e.status_code)
