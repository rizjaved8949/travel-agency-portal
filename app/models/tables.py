import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    job_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    company: Mapped[str] = mapped_column(Text)
    position: Mapped[str] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text, default="United Arab Emirates")
    slots: Mapped[int] = mapped_column(Integer, default=1)
    salary_range: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Extended JD matcher metadata (optional/nullable for WA bot compatibility)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    education_trade: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    min_years: Mapped[int] = mapped_column(Integer, default=0)
    max_years: Mapped[int] = mapped_column(Integer, default=10)
    skills: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list
    discipline: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    candidates: Mapped[list["Candidate"]] = relationship(
        "Candidate", back_populates="applied_job"
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role = 'admin'", name="users_role_admin_only"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(Text)
    role: Mapped[Optional[str]] = mapped_column(String(32), default="admin", nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    ref_number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    wa_number: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    full_name: Mapped[str] = mapped_column(Text)
    fathers_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dob: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    cnic: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    passport: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gulf_experience: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pakistan_experience: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    education: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    applied_job_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("jobs.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="new"
    )  # new / shortlisted / docs_pending / processing / deployed / rejected
    drive_folder_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    zip_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sheet_row: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # ATS / Parsed CV fields (from Figma design, nullable for WA bot compatibility)
    city: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_role: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    years_experience: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    skills: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list
    source: Mapped[Optional[str]] = mapped_column(Text, default="Manual entry")
    discipline: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    passport_status: Mapped[Optional[str]] = mapped_column(Text, default="Pending")
    preferred_country: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    availability: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cv_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pipeline_stage: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    applied_job: Mapped[Optional["Job"]] = relationship(
        "Job", back_populates="candidates"
    )
    documents: Mapped[list["Document"]] = relationship(
        "Document", back_populates="candidate", cascade="all, delete-orphan"
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidates.id", ondelete="CASCADE")
    )
    file_name: Mapped[str] = mapped_column(Text)
    storage_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    drive_file_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    doc_type: Mapped[str] = mapped_column(String(32), default="other")  # cv/cnic/passport/photo/other
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="documents")


class EmailLog(Base):
    __tablename__ = "email_logs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidates.id", ondelete="CASCADE")
    )
    trigger: Mapped[str] = mapped_column(String(64))
    template: Mapped[str] = mapped_column(String(128))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class EmailTemplate(Base):
    __tablename__ = "email_templates"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    subject: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str] = mapped_column(Text)
    body_text: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class SyncLog(Base):
    __tablename__ = "sync_log"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    direction: Mapped[str] = mapped_column(String(64))  # sheets->db / db->sheets / drive->db
    rows_affected: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PortalSettings(Base):
    __tablename__ = "portal_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    agency_name: Mapped[str] = mapped_column(Text, default="Geneva Overseas Agency")
    whatsapp_number: Mapped[str] = mapped_column(Text, default="+92 300 1234567")
    sheet_id: Mapped[str] = mapped_column(Text, default="")
    email_sheet_id: Mapped[str] = mapped_column(Text, default="")
    email_applications_sheet_id: Mapped[str] = mapped_column(Text, default="")
    drive_folder_id: Mapped[str] = mapped_column(Text, default="")
    email_drive_folder_id: Mapped[str] = mapped_column(Text, default="")
    countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    penalize_cross_discipline: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
