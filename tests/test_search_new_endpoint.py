from database import get_session, init_db
from main import search_by_passport
from models import Patient, Status

init_db()
with get_session() as session:
    p = Patient(opened_by="Tester", name="Passport User", passport_no="PP777777", status=Status.NEW, total_cost=0.0, deposit_paid=0.0)
    session.add(p)
    session.flush()

    result = search_by_passport(passport="PP777777", db=session)
    print("Found:", result.name, result.passport_no)
