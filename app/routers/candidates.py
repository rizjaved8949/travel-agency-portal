import csv
import io
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import get_db
from app.models import Candidate, Job, User
from app.schemas import (
    CandidateCreate,
    CandidateOut,
    CandidateStatusUpdate,
    DocumentOut,
)
from app.services.email import send_candidate_email

router = APIRouter(prefix="/candidates", tags=["Candidates"])


def _parse_skills(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except Exception:
        pass
    return [s.strip() for s in raw.split(",") if s.strip()]


def _serialize_candidate(c: Candidate, db: Session) -> CandidateOut:
    job = db.query(Job).filter(Job.id == c.applied_job_id).first() if c.applied_job_id else None
    return CandidateOut(
        id=c.id,
        ref_number=c.ref_number,
        wa_number=c.wa_number,
        full_name=c.full_name,
        fathers_name=c.fathers_name,
        dob=c.dob,
        cnic=c.cnic,
        passport=c.passport,
        gulf_experience=c.gulf_experience,
        pakistan_experience=c.pakistan_experience,
        education=c.education,
        email=c.email,
        applied_job_id=c.applied_job_id,
        status=c.status,
        drive_folder_url=c.drive_folder_url,
        zip_url=c.zip_url,
        sheet_row=c.sheet_row,
        city=c.city,
        target_role=c.target_role,
        years_experience=c.years_experience,
        skills=_parse_skills(c.skills),
        source=c.source,
        discipline=c.discipline,
        passport_status=c.passport_status,
        preferred_country=c.preferred_country,
        linkedin_url=c.linkedin_url,
        availability=c.availability,
        cv_summary=c.cv_summary,
        notes=c.notes,
        pipeline_stage=c.pipeline_stage,
        created_at=c.created_at,
        updated_at=c.updated_at,
        job_position=job.position if job else None,
        job_company=job.company if job else None,
        job_country=job.country if job else None,
        documents=[DocumentOut.model_validate(d) for d in c.documents],
    )


def _next_ref_number(db: Session) -> str:
    count = db.query(Candidate).count() + 1
    while db.query(Candidate).filter(Candidate.ref_number == f"{count:04d}").first():
        count += 1
    return f"{count:04d}"


@router.get("", response_model=list[CandidateOut])
def list_candidates(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    job_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    country: Optional[str] = Query(default=None),
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    query = db.query(Candidate)

    if status_filter and status_filter != "all":
        query = query.filter(Candidate.status == status_filter)
    if job_id:
        query = query.filter(Candidate.applied_job_id == job_id)
    if country and country.lower() != "all countries":
        query = query.filter(Candidate.preferred_country.ilike(f"%{country}%"))

    candidates = query.order_by(Candidate.created_at.desc()).all()
    serialized = [_serialize_candidate(c, db) for c in candidates]

    if search:
        q = search.lower().strip()
        serialized = [
            c
            for c in serialized
            if q in c.full_name.lower()
            or q in (c.ref_number or "").lower()
            or q in (c.target_role or "").lower()
            or q in (c.cnic or "").lower()
            or any(q in s.lower() for s in c.skills)
        ]

    return serialized


@router.get("/export")
def export_candidates_csv(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    query = db.query(Candidate)
    if status_filter and status_filter != "all":
        query = query.filter(Candidate.status == status_filter)
    candidates = query.order_by(Candidate.ref_number.asc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ref_number",
            "full_name",
            "fathers_name",
            "wa_number",
            "email",
            "cnic",
            "passport",
            "target_role",
            "years_experience",
            "education",
            "preferred_country",
            "status",
            "source",
            "skills",
        ]
    )
    for c in candidates:
        writer.writerow(
            [
                c.ref_number,
                c.full_name,
                c.fathers_name or "",
                c.wa_number or "",
                c.email or "",
                c.cnic or "",
                c.passport or "",
                c.target_role or "",
                c.years_experience or "",
                c.education or "",
                c.preferred_country or "",
                c.status,
                c.source or "",
                ", ".join(_parse_skills(c.skills)),
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=candidates_export.csv"},
    )


@router.get("/{candidate_id}", response_model=CandidateOut)
def get_candidate(
    candidate_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    return _serialize_candidate(candidate, db)


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def create_candidate(
    payload: CandidateCreate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    ref_num = payload.ref_number or _next_ref_number(db)
    if db.query(Candidate).filter(Candidate.ref_number == ref_num).first():
        raise HTTPException(status_code=400, detail="Reference number already exists")

    candidate = Candidate(
        ref_number=ref_num,
        wa_number=payload.wa_number,
        full_name=payload.full_name,
        fathers_name=payload.fathers_name,
        dob=payload.dob,
        cnic=payload.cnic,
        passport=payload.passport,
        gulf_experience=payload.gulf_experience,
        pakistan_experience=payload.pakistan_experience,
        education=payload.education,
        email=payload.email,
        applied_job_id=payload.applied_job_id,
        status=payload.status,
        drive_folder_url=payload.drive_folder_url,
        zip_url=payload.zip_url,
        sheet_row=payload.sheet_row,
        city=payload.city,
        target_role=payload.target_role,
        years_experience=payload.years_experience,
        skills=json.dumps(payload.skills),
        source=payload.source or "Manual entry",
        discipline=payload.discipline,
        passport_status=payload.passport_status or ("Ready" if payload.passport else "Pending"),
        preferred_country=payload.preferred_country,
        linkedin_url=payload.linkedin_url,
        availability=payload.availability,
        cv_summary=payload.cv_summary,
        notes=payload.notes,
        pipeline_stage=payload.pipeline_stage,
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)

    return _serialize_candidate(candidate, db)


@router.patch("/{candidate_id}/status", response_model=CandidateOut)
def update_candidate_status(
    candidate_id: str,
    payload: CandidateStatusUpdate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    candidate.status = payload.status
    if payload.pipeline_stage is not None:
        candidate.pipeline_stage = payload.pipeline_stage
    db.commit()
    db.refresh(candidate)

    if payload.send_email:
        send_candidate_email(db, candidate, trigger=payload.status)

    return _serialize_candidate(candidate, db)
