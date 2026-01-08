"""SQLAlchemy 2.0 models for Rahtuk Medical Services

Defines:
- Patient
- Document

Status values (exact strings):
  - New
  - In-Process
  - Paid Deposit
  - Traveled
  - Start Treatment
  - Returned
  - Payment Finalized
"""

from __future__ import annotations

import enum
from typing import Optional
from datetime import datetime
from sqlalchemy import Integer, String, Float, Boolean, ForeignKey, DateTime, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for declarative models."""


class Status(enum.Enum):
    NEW = "New"
    IN_PROCESS = "In-Process"
    PAID_DEPOSIT = "Paid Deposit"
    TRAVELED = "Traveled"
    START_TREATMENT = "Start Treatment"
    RETURNED = "Returned"
    PAYMENT_FINALIZED = "Payment Finalized"


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opened_by: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    passport_no: Mapped[str] = mapped_column(String(100), nullable=True)

    sponsor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sponsors.id"), nullable=True)

    status: Mapped[Status] = mapped_column(
        SAEnum(Status, name="status_enum", native_enum=False),
        nullable=False,
        default=Status.NEW,
    )

    estimated_cost: Mapped[float] = mapped_column(Float, nullable=True)
    deposit_paid: Mapped[float] = mapped_column(Float, nullable=True)

    total_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    sponsor: Mapped[Optional["Sponsor"]] = relationship("Sponsor", back_populates="patients")

    documents: Mapped[list["Document"]] = relationship(
        "Document", back_populates="patient", cascade="all, delete-orphan"
    )

    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="patient", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover - simple repr
        return (
            f"<Patient(id={self.id!r}, name={self.name!r}, status={self.status.value!r}, "
            f"sponsor_id={self.sponsor_id!r})>"
        )


class Sponsor(Base):
    __tablename__ = "sponsors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_debt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    patients: Mapped[list["Patient"]] = relationship("Patient", back_populates="sponsor", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover - simple repr
        return f"<Sponsor(id={self.id!r}, name={self.name!r}, total_debt={self.total_debt!r})>"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)

    patient: Mapped[Patient] = relationship("Patient", back_populates="documents")

    def __repr__(self) -> str:  # pragma: no cover - simple repr
        return f"<Document(id={self.id!r}, file_path={self.file_path!r}, category={self.category!r})>"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(255), nullable=False)
    employee_name: Mapped[str] = mapped_column(String(255), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    patient: Mapped[Patient] = relationship("Patient", back_populates="audit_logs")

    def __repr__(self) -> str:  # pragma: no cover - simple repr
        return f"<AuditLog(id={self.id!r}, patient_id={self.patient_id!r}, action={self.action!r}, employee_name={self.employee_name!r})>"
