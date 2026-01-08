from database import get_session, init_db
from main import search_patient_by_passport
from models import Patient, Document, Status

init_db()

with get_session() as session:
    # Create patient and documents
    p = Patient(opened_by="Tester", name="Doc User", passport_no="D123456", status=Status.NEW, total_cost=0.0, deposit_paid=0.0)
    session.add(p)
    session.flush()

    doc1 = Document(file_path="/tmp/doc1.pdf", category="ID", patient_id=p.id)
    doc2 = Document(file_path="/tmp/doc2.pdf", category="Medical", patient_id=p.id)
    session.add_all([doc1, doc2])
    session.flush()

    res = search_patient_by_passport(passport_no="D123456", db=session)
    print("Patient:", res.patient.name, res.patient.passport_no)
    print("Docs:", [(d.id, d.file_path, d.category) for d in res.documents])
