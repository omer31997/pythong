from database import get_session, init_db
from main import manager_summary
from models import Sponsor, Patient, AuditLog, Status
from datetime import datetime

init_db()

with get_session() as session:
    # Create sponsors
    s1 = Sponsor(name="Sponsor A")
    s2 = Sponsor(name="Sponsor B")
    session.add_all([s1, s2])
    session.flush()

    # Patients with debts
    p1 = Patient(opened_by="Op1", name="P1", passport_no="M1", sponsor_id=s1.id, total_cost=1000.0, deposit_paid=200.0, status=Status.RETURNED)
    p2 = Patient(opened_by="Op2", name="P2", passport_no="M2", sponsor_id=s1.id, total_cost=500.0, deposit_paid=100.0, status=Status.RETURNED)
    p3 = Patient(opened_by="Op1", name="P3", passport_no="M3", sponsor_id=s2.id, total_cost=700.0, deposit_paid=700.0, status=Status.RETURNED)
    session.add_all([p1, p2, p3])
    session.flush()

    # Create audit logs across months
    # Jan: one Traveled for p1, one Returned for p2
    a1 = AuditLog(patient_id=p1.id, action="Eve changed status to Traveled", employee_name="Eve", timestamp=datetime(2026,1,15))
    a2 = AuditLog(patient_id=p2.id, action="Bob changed status to Returned", employee_name="Bob", timestamp=datetime(2026,1,20))

    # Feb: one Traveled for p2, one Payment Finalized by Op1
    a3 = AuditLog(patient_id=p2.id, action="Eve changed status to Traveled", employee_name="Eve", timestamp=datetime(2026,2,5))
    a4 = AuditLog(patient_id=p1.id, action="Op1 changed status to Payment Finalized", employee_name="Op1", timestamp=datetime(2026,2,10))

    session.add_all([a1, a2, a3, a4])
    session.flush()

    report = manager_summary(db=session)
    print("Financials:", report["financials"])
    print("Monthly trends:", report["monthly_trends"])
    print("Employee perf:", report["employee_performance"])
