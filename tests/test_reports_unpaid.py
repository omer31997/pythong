from database import get_session
from main import reports_unpaid
from models import Patient, Status

with get_session() as session:
    # Create a patient who qualifies for unpaid report
    p = Patient(opened_by="Tester", name="Jane Doe", passport_no="XY999999", status=Status.RETURNED, total_cost=1000.0, deposit_paid=200.0)
    session.add(p)
    session.flush()

    rows = reports_unpaid(db=session)
    print("Report rows:", rows)
    for r in rows:
        print(r.patient_name, r.passport_no, r.remaining_balance)
