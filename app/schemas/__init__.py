from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

RoleType = Literal["admin"]
CandidateStatusType = Literal[
    "new", "shortlisted", "docs_pending", "processing", "deployed", "rejected"
]
DocType = Literal["cv", "cnic", "passport", "photo", "other"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: RoleType
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class JobBase(BaseModel):
    job_code: str
    company: str
    position: str
    country: str = "United Arab Emirates"
    slots: int = 1
    salary_range: Optional[str] = None
    active: bool = True
    description: Optional[str] = None
    education_trade: Optional[str] = None
    min_years: int = 0
    max_years: int = 10
    skills: list[str] = Field(default_factory=list)
    discipline: Optional[str] = None


class JobCreate(JobBase):
    pass


class JobUpdate(BaseModel):
    job_code: Optional[str] = None
    company: Optional[str] = None
    position: Optional[str] = None
    country: Optional[str] = None
    slots: Optional[int] = None
    salary_range: Optional[str] = None
    active: Optional[bool] = None
    description: Optional[str] = None
    education_trade: Optional[str] = None
    min_years: Optional[int] = None
    max_years: Optional[int] = None
    skills: Optional[list[str]] = None
    discipline: Optional[str] = None


class JobOut(JobBase):
    id: str
    matched_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CandidateBase(BaseModel):
    ref_number: Optional[str] = None
    wa_number: Optional[str] = None
    full_name: str
    fathers_name: Optional[str] = None
    dob: Optional[date] = None
    cnic: Optional[str] = None
    passport: Optional[str] = None
    gulf_experience: Optional[str] = None
    pakistan_experience: Optional[str] = None
    education: Optional[str] = None
    email: Optional[str] = None
    applied_job_id: Optional[str] = None
    status: CandidateStatusType = "new"
    drive_folder_url: Optional[str] = None
    zip_url: Optional[str] = None
    sheet_row: Optional[int] = None
    city: Optional[str] = None
    target_role: Optional[str] = None
    years_experience: Optional[float] = None
    skills: list[str] = Field(default_factory=list)
    source: Optional[str] = "Manual entry"
    discipline: Optional[str] = None
    passport_status: Optional[str] = "Pending"
    preferred_country: Optional[str] = None
    linkedin_url: Optional[str] = None
    availability: Optional[str] = None
    cv_summary: Optional[str] = None
    notes: Optional[str] = None
    pipeline_stage: Optional[str] = None


class CandidateCreate(CandidateBase):
    pass


class CandidateStatusUpdate(BaseModel):
    status: CandidateStatusType
    pipeline_stage: Optional[str] = None
    send_email: bool = True


class DocumentOut(BaseModel):
    id: str
    candidate_id: str
    file_name: str
    storage_path: Optional[str] = None
    drive_file_id: Optional[str] = None
    doc_type: str
    uploaded_at: datetime

    model_config = {"from_attributes": True}


class CandidateOut(CandidateBase):
    id: str
    created_at: datetime
    updated_at: datetime
    job_position: Optional[str] = None
    job_company: Optional[str] = None
    job_country: Optional[str] = None
    documents: list[DocumentOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class EmailSendRequest(BaseModel):
    candidate_id: str
    template_name: Optional[str] = None
    subject: Optional[str] = None
    body_text: Optional[str] = None
    body_html: Optional[str] = None


class EmailTemplateOut(BaseModel):
    id: str
    name: str
    subject: str
    body_html: str
    body_text: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class EmailTemplateUpdate(BaseModel):
    subject: str
    body_html: str
    body_text: str


class EmailLogOut(BaseModel):
    id: str
    candidate_id: str
    trigger: str
    template: str
    sent_at: datetime
    success: bool
    error: Optional[str] = None

    model_config = {"from_attributes": True}


class SyncLogOut(BaseModel):
    id: str
    ran_at: datetime
    direction: str
    rows_affected: int
    errors: Optional[str] = None

    model_config = {"from_attributes": True}


class SyncStatusOut(BaseModel):
    last_sync_at: Optional[datetime] = None
    sheets_connected: bool = False
    drive_connected: bool = False
    whatsapp_drive_connected: bool = False
    email_applications_connected: bool = False
    email_drive_connected: bool = False
    total_candidates: int = 0
    total_documents: int = 0
    recent_logs: list[SyncLogOut] = Field(default_factory=list)


class PortalSettingsOut(BaseModel):
    agency_name: str
    whatsapp_number: str
    sheet_id: str
    email_sheet_id: str
    email_applications_sheet_id: str
    drive_folder_id: str
    email_drive_folder_id: str
    countries: list[str] = Field(default_factory=list)
    penalize_cross_discipline: bool
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PortalSettingsUpdate(BaseModel):
    agency_name: Optional[str] = None
    whatsapp_number: Optional[str] = None
    sheet_id: Optional[str] = None
    email_sheet_id: Optional[str] = None
    email_applications_sheet_id: Optional[str] = None
    drive_folder_id: Optional[str] = None
    email_drive_folder_id: Optional[str] = None
    countries: Optional[list[str]] = None
    penalize_cross_discipline: Optional[bool] = None


class CandidateCsvRecord(BaseModel):
    line_number: int
    candidate: CandidateCreate
    job_code: Optional[str] = None
    attachments: list[str] = Field(default_factory=list)


class CandidateCsvPreviewOut(BaseModel):
    rows: list[CandidateCsvRecord] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class CandidateCsvImportRequest(BaseModel):
    rows: list[CandidateCsvRecord]


class CandidateCsvImportOut(BaseModel):
    created: int
    updated: int
    skipped: int