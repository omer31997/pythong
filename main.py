"""FastAPI application for Rahtuk Medical Services.

Endpoints:
- POST /patients : create a new patient (records `opened_by`)
- PATCH /patients/{patient_id}/status : update a patient's status with locking rules

The app initializes the SQLite DB (`office.db`) at startup via `init_db()`.
"""
from __future__ import annotations

from typing import Generator, Optional, List

import uvicorn
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy import func, extract, case
from datetime import timedelta
from sqlalchemy.orm import Session

from database import init_db, get_session
from models import Patient, Status, Document, Sponsor, AuditLog
from pathlib import Path
from uuid import uuid4
import shutil
from datetime import datetime

app = FastAPI(title="Rahtuk Medical Services API")


def get_db() -> Generator[Session, None, None]:
    """Dependency that yields a SQLAlchemy `Session` using the project `get_session` context manager."""
    with get_session() as session:
        yield session


class PatientCreate(BaseModel):
    opened_by: str = Field(..., example="Alice")
    name: str = Field(..., example="John Doe")
    passport_no: Optional[str] = Field(None, example="AB123456")
    estimated_cost: Optional[float] = Field(None, example=12000.0)
    deposit_paid: Optional[float] = Field(None, example=2000.0)


class StatusUpdate(BaseModel):
    new_status: str = Field(..., example="Payment Finalized")
    user_role: str = Field(..., example="Staff")
    employee_name: str = Field(..., example="Alice")


class PatientRead(BaseModel):
    id: int
    opened_by: str
    name: str
    passport_no: Optional[str]
    status: str
    estimated_cost: Optional[float]
    deposit_paid: Optional[float]
    is_locked: bool

    class Config:
        from_attributes = True


class DocumentRead(BaseModel):
    id: int
    file_path: str
    category: Optional[str] = None

    class Config:
        from_attributes = True


class PatientWithDocuments(BaseModel):
    patient: PatientRead
    documents: List[DocumentRead]

    class Config:
        from_attributes = True


class SponsorCreate(BaseModel):
    name: str = Field(..., example="Ministry of Health")
    total_debt: Optional[float] = Field(0.0, example=0.0)


class SponsorRead(BaseModel):
    id: int
    name: str
    total_debt: float

    class Config:
        from_attributes = True


class UnpaidReport(BaseModel):
    patient_name: str
    passport_no: Optional[str]
    remaining_balance: float

    class Config:
        from_attributes = True


class AuditLogRead(BaseModel):
    id: int
    patient_id: int
    action: str
    employee_name: str
    timestamp: Optional[datetime]

    class Config:
        from_attributes = True


@app.on_event("startup")
def on_startup() -> None:
    """Create DB tables on application startup."""
    init_db()


@app.post("/patients", response_model=PatientRead, status_code=status.HTTP_201_CREATED)
def create_patient(payload: PatientCreate, db: Session = Depends(get_db)) -> PatientRead:
    """Create a new patient and record who opened the file."""
    patient = Patient(
        opened_by=payload.opened_by,
        name=payload.name,
        passport_no=payload.passport_no,
        estimated_cost=payload.estimated_cost,
        deposit_paid=payload.deposit_paid,
        status=Status.NEW,
    )
    db.add(patient)
    db.flush()
    db.refresh(patient)

    return PatientRead(
        id=patient.id,
        opened_by=patient.opened_by,
        name=patient.name,
        passport_no=patient.passport_no,
        status=patient.status.value,
        estimated_cost=patient.estimated_cost,
        deposit_paid=patient.deposit_paid,
        is_locked=patient.is_locked,
    )


@app.patch("/patients/{patient_id}/status", response_model=PatientRead)
def update_patient_status(
    patient_id: int, payload: StatusUpdate, db: Session = Depends(get_db)
) -> PatientRead:
    """Update a patient's status with locking and authorization rules.

    Rules:
    - If current status == 'Payment Finalized' and user_role == 'Staff' -> 403 Unauthorized: This file is locked.
    - If new status == 'Payment Finalized' -> set `is_locked` = True automatically.
    """
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    # If the file is currently finalized, only allow non-staff to modify it
    if patient.status == Status.PAYMENT_FINALIZED and payload.user_role == "Staff":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized: This file is locked.")

    # Validate new status string -> convert to Status enum (values are the exact strings)
    try:
        new_status_enum = Status(payload.new_status)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status value")

    # If attempting to set status to Traveled, ensure a deposit exists
    if new_status_enum == Status.TRAVELED:
        if not (patient.deposit_paid and patient.deposit_paid > 0):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Deposit required for travel.")

    patient.status = new_status_enum

    # If new status is Payment Finalized, lock the file and add remaining balance to Sponsor.total_debt
    if new_status_enum == Status.PAYMENT_FINALIZED:
        patient.is_locked = True

        # Compute balance = total_cost - deposit_paid and add only positive balance
        total_cost = patient.total_cost or 0.0
        deposit = patient.deposit_paid or 0.0
        balance = total_cost - deposit
        balance_to_add = max(0.0, balance)

        if patient.sponsor_id is not None:
            sponsor = db.get(Sponsor, patient.sponsor_id)
            if sponsor is not None:
                sponsor.total_debt = sponsor.total_debt + balance_to_add
                db.add(sponsor)

    db.add(patient)
    db.flush()
    db.refresh(patient)

    # Record audit log for the status change
    action = f"{payload.employee_name} changed status to {patient.status.value}"
    audit = AuditLog(patient_id=patient.id, action=action, employee_name=payload.employee_name)
    db.add(audit)
    db.flush()

    return PatientRead(
        id=patient.id,
        opened_by=patient.opened_by,
        name=patient.name,
        passport_no=patient.passport_no,
        status=patient.status.value,
        estimated_cost=patient.estimated_cost,
        deposit_paid=patient.deposit_paid,
        is_locked=patient.is_locked,
    )


@app.post("/patients/{patient_id}/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    patient_id: int,
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    user_role: str = Form(...),
    db: Session = Depends(get_db),
) -> DocumentRead:
    """Upload a document for a patient and persist it in the database.

    - Reject upload if `is_locked` is True and `user_role` is 'Staff'.
    - Save file under `./uploads/` with a unique filename.
    - Create a `Document` row linked to the patient.
    """
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    if patient.is_locked and user_role == "Staff":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized: This file is locked.")

    uploads_dir = Path("uploads")
    uploads_dir.mkdir(parents=True, exist_ok=True)

    original_filename = Path(file.filename).name
    unique_filename = f"{uuid4().hex}_{original_filename}"
    dest_path = uploads_dir / unique_filename

    # Save uploaded file to disk
    with dest_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    document = Document(file_path=str(dest_path), category=category, patient_id=patient.id)
    db.add(document)
    db.flush()
    db.refresh(document)

    return DocumentRead.from_orm(document)


@app.get("/patients/{patient_id}/documents", response_model=List[DocumentRead])
def list_documents(patient_id: int, db: Session = Depends(get_db)) -> List[DocumentRead]:
    """List all documents attached to a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    documents = db.query(Document).filter_by(patient_id=patient_id).all()
    return [DocumentRead.from_orm(d) for d in documents]


@app.post("/sponsors", response_model=SponsorRead, status_code=status.HTTP_201_CREATED)
def create_sponsor(payload: SponsorCreate, db: Session = Depends(get_db)) -> SponsorRead:
    """Create a new sponsor."""
    sponsor = Sponsor(name=payload.name, total_debt=payload.total_debt or 0.0)
    db.add(sponsor)
    db.flush()
    db.refresh(sponsor)
    return SponsorRead.from_orm(sponsor)


@app.get("/sponsors", response_model=List[SponsorRead])
def list_sponsors(db: Session = Depends(get_db)) -> List[SponsorRead]:
    """List all sponsors and their total debt."""
    sponsors = db.query(Sponsor).all()
    return [SponsorRead.from_orm(s) for s in sponsors]


@app.get("/reports/unpaid", response_model=List[UnpaidReport])
def reports_unpaid(db: Session = Depends(get_db)) -> List[UnpaidReport]:
    """Return patients with status 'Returned' and total_cost > deposit_paid.

    Returns patient name, passport number (if any), and remaining balance (total_cost - deposit_paid).
    """
    rows = (
        db.query(Patient)
        .filter(
            Patient.status == Status.RETURNED,
            func.coalesce(Patient.deposit_paid, 0.0) < Patient.total_cost,
        )
        .all()
    )

    result: List[UnpaidReport] = []
    for p in rows:
        deposit = p.deposit_paid or 0.0
        remaining = max(0.0, p.total_cost - deposit)
        result.append(UnpaidReport(patient_name=p.name, passport_no=p.passport_no, remaining_balance=remaining))

    return result


@app.get("/reports/manager-summary")
def manager_summary(db: Session = Depends(get_db)) -> dict:
    """Return a manager summary report with financials, monthly trends, and employee performance."""
    # Financials: total outstanding per sponsor
    fin_rows = (
        db.query(
            Sponsor.name.label("sponsor_name"),
            func.coalesce(func.sum((Patient.total_cost - func.coalesce(Patient.deposit_paid, 0.0))), 0.0).label("total_outstanding"),
        )
        .outerjoin(Patient, Patient.sponsor_id == Sponsor.id)
        .group_by(Sponsor.name)
        .all()
    )

    financials = [
        {"sponsor_name": r.sponsor_name, "total_outstanding": float(r.total_outstanding or 0.0)} for r in fin_rows
    ]

    # Monthly Trends: counts of status changes to Traveled and Returned per year/month
    trends_rows = (
        db.query(
            extract("year", AuditLog.timestamp).label("year"),
            extract("month", AuditLog.timestamp).label("month"),
            func.sum(case((AuditLog.action.like("%changed status to Traveled%"), 1), else_=0)).label("traveled_count"),
            func.sum(case((AuditLog.action.like("%changed status to Returned%"), 1), else_=0)).label("returned_count"),
        )
        .group_by(extract("year", AuditLog.timestamp), extract("month", AuditLog.timestamp))
        .order_by(extract("year", AuditLog.timestamp), extract("month", AuditLog.timestamp))
        .all()
    )

    monthly_trends = [
        {"year": int(r.year), "month": int(r.month), "traveled_count": int(r.traveled_count or 0), "returned_count": int(r.returned_count or 0)}
        for r in trends_rows
    ]

    # Employee Performance: count of times each opened_by moved a file to 'Payment Finalized' per year/month
    perf_rows = (
        db.query(
            extract("year", AuditLog.timestamp).label("year"),
            extract("month", AuditLog.timestamp).label("month"),
            Patient.opened_by.label("opened_by"),
            func.count().label("finalized_count"),
        )
        .join(Patient, Patient.id == AuditLog.patient_id)
        .filter(AuditLog.action.like("%changed status to Payment Finalized%"))
        .group_by(extract("year", AuditLog.timestamp), extract("month", AuditLog.timestamp), Patient.opened_by)
        .order_by(extract("year", AuditLog.timestamp), extract("month", AuditLog.timestamp), Patient.opened_by)
        .all()
    )

    employee_performance = [
        {"year": int(r.year), "month": int(r.month), "opened_by": r.opened_by, "finalized_count": int(r.finalized_count or 0)} for r in perf_rows
    ]

    return {"financials": financials, "monthly_trends": monthly_trends, "employee_performance": employee_performance}


class EmbassyReportEntry(BaseModel):
    patient_name: str
    passport_no: Optional[str]
    destination: Optional[str] = None
    days_abroad: int

    class Config:
        from_attributes = True


@app.get("/reports/embassy-status")
def embassy_status(db: Session = Depends(get_db)) -> dict:
    """Return consular monitoring data: arrivals, returns, and overstay alerts (flagged).

    - Arrivals: AuditLog entries for 'Traveled' in the last 30 days.
    - Returns: AuditLog entries for 'Returned' in the last 30 days.
    - Flagged: Patients currently in 'Start Treatment' where their 'Start Treatment' entry is >30 days old.

    Note: 'destination' is not recorded in the current model; it will be returned as None.
    """
    now = datetime.utcnow()
    cutoff = now - timedelta(days=30)

    # Arrivals
    arrivals_q = (
        db.query(AuditLog)
        .filter(AuditLog.action.like("%changed status to Traveled%"), AuditLog.timestamp >= cutoff)
        .all()
    )

    arrivals = []
    for a in arrivals_q:
        p = db.get(Patient, a.patient_id)
        if p is None:
            continue
        days_abroad = max(0, (now - a.timestamp).days)
        arrivals.append(EmbassyReportEntry(patient_name=p.name, passport_no=p.passport_no, destination=None, days_abroad=days_abroad))

    # Returns
    returns_q = (
        db.query(AuditLog)
        .filter(AuditLog.action.like("%changed status to Returned%"), AuditLog.timestamp >= cutoff)
        .all()
    )

    returns = []
    for r in returns_q:
        p = db.get(Patient, r.patient_id)
        if p is None:
            continue
        # Find most recent Traveled entry before this return
        traveled = (
            db.query(AuditLog)
            .filter(AuditLog.patient_id == p.id, AuditLog.action.like("%changed status to Traveled%"), AuditLog.timestamp <= r.timestamp)
            .order_by(AuditLog.timestamp.desc())
            .first()
        )
        if traveled is not None:
            days_abroad = max(0, int((r.timestamp - traveled.timestamp).days))
        else:
            days_abroad = 0
        returns.append(EmbassyReportEntry(patient_name=p.name, passport_no=p.passport_no, destination=None, days_abroad=days_abroad))

    # Flagged: patients currently in Start Treatment for >30 days since their Start Treatment entry
    flagged = []
    patients_in_start = db.query(Patient).filter(Patient.status == Status.START_TREATMENT).all()
    for p in patients_in_start:
        start_log = (
            db.query(AuditLog)
            .filter(AuditLog.patient_id == p.id, AuditLog.action.like("%changed status to Start Treatment%"))
            .order_by(AuditLog.timestamp.desc())
            .first()
        )
        if start_log is None:
            continue
        days_since_start = max(0, (now - start_log.timestamp).days)
        if days_since_start > 30:
            flagged.append(EmbassyReportEntry(patient_name=p.name, passport_no=p.passport_no, destination=None, days_abroad=days_since_start))

    return {"arrivals": [r.model_dump() for r in arrivals], "returns": [r.model_dump() for r in returns], "flagged": [r.model_dump() for r in flagged]}


@app.get("/reports/embassy-manifest")
def embassy_manifest(db: Session = Depends(get_db)) -> List[dict]:
    """Return a manifest of all patients who are currently 'Traveled' or in 'Start Treatment'.

    For each patient, determine their last 'Traveled' AuditLog timestamp and compute days abroad; flag if >= 30 days.
    """
    now = datetime.utcnow()

    results: List[dict] = []

    patients = db.query(Patient).filter((Patient.status == Status.TRAVELED) | (Patient.status == Status.START_TREATMENT)).all()

    for p in patients:
        # Find most recent Traveled entry for this patient
        traveled_log = (
            db.query(AuditLog)
            .filter(AuditLog.patient_id == p.id, AuditLog.action.like("%changed status to Traveled%"))
            .order_by(AuditLog.timestamp.desc())
            .first()
        )

        if traveled_log is None:
            days_abroad = 0
        else:
            days_abroad = max(0, (now - traveled_log.timestamp).days)

        flagged = days_abroad >= 30

        results.append({
            "patient_name": p.name,
            "passport_no": p.passport_no,
            "current_location": None,
            "days_abroad": int(days_abroad),
            "flagged": flagged,
        })

    return results

@app.get("/patients/{patient_id}/history", response_model=List[AuditLogRead])
def patient_history(patient_id: int, db: Session = Depends(get_db)) -> List[AuditLogRead]:
    """Return the audit history for a specific patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    logs = db.query(AuditLog).filter(AuditLog.patient_id == patient_id).order_by(AuditLog.timestamp).all()
    return [AuditLogRead.from_orm(l) for l in logs]


@app.patch("/admin/unlock/{patient_id}", response_model=PatientRead)
def admin_unlock(patient_id: int, user_role: str, db: Session = Depends(get_db)) -> PatientRead:
    """Admin-only endpoint to set `is_locked=False` on a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    if user_role != "Admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden: Admins only")

    patient.is_locked = False
    db.add(patient)
    db.flush()
    db.refresh(patient)

    return PatientRead.from_orm(patient)


@app.get("/search", response_model=PatientRead)
def search_by_passport(passport: str, db: Session = Depends(get_db)) -> PatientRead:
    """Search for a patient by passport query parameter."""
    patient = db.query(Patient).filter(Patient.passport_no == passport).first()
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    return PatientRead(
        id=patient.id,
        opened_by=patient.opened_by,
        name=patient.name,
        passport_no=patient.passport_no,
        status=patient.status.value,
        estimated_cost=patient.estimated_cost,
        deposit_paid=patient.deposit_paid,
        is_locked=patient.is_locked,
    )


@app.get("/patients/search/", response_model=PatientRead)
def search_patient(passport_no: str, db: Session = Depends(get_db)) -> PatientRead:
    """Search for a patient by passport number."""
    patient = db.query(Patient).filter(Patient.passport_no == passport_no).first()
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    return PatientRead(
        id=patient.id,
        opened_by=patient.opened_by,
        name=patient.name,
        passport_no=patient.passport_no,
        status=patient.status.value,
        estimated_cost=patient.estimated_cost,
        deposit_paid=patient.deposit_paid,
        is_locked=patient.is_locked,
    )


@app.get("/patients/search/{passport_no}", response_model=PatientWithDocuments)
def search_patient_by_passport(passport_no: str, db: Session = Depends(get_db)) -> PatientWithDocuments:
    """Path-based search that returns the patient and their documents."""
    patient = db.query(Patient).filter(Patient.passport_no == passport_no).first()
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    documents = db.query(Document).filter_by(patient_id=patient.id).all()

    return PatientWithDocuments(
        patient=PatientRead.from_orm(patient),
        documents=[DocumentRead.from_orm(d) for d in documents],
    )


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
