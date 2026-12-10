import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import get_db
from app.models import Candidate, Job, User
from app.schemas import JobCreate, JobOut, JobUpdate

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _serialize_job(job: Job, db: Session) -> JobOut:
    skills_list: list[str] = []
    if job.skills:
        try:
            skills_list = json.loads(job.skills)
        except Exception:
            skills_list = [s.strip() for s in job.skills.split(",") if s.strip()]

    matched_count = (
        db.query(Candidate).filter(Candidate.applied_job_id == job.id).count()
    )
    return JobOut(
        id=job.id,
        job_code=job.job_code,
        company=job.company,
        position=job.position,
        country=job.country,
        slots=job.slots,
        salary_range=job.salary_range,
        active=job.active,
        description=job.description,
        education_trade=job.education_trade,
        min_years=job.min_years,
        max_years=job.max_years,
        skills=skills_list,
        discipline=job.discipline,
        matched_count=matched_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.get("", response_model=list[JobOut])
def list_jobs(
    active: Optional[bool] = Query(default=None),
    country: Optional[str] = Query(default=None),
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    query = db.query(Job)
    if active is not None:
        query = query.filter(Job.active == active)
    if country and country.lower() != "all countries":
        query = query.filter(Job.country.ilike(f"%{country}%"))
    jobs = query.order_by(Job.created_at.desc()).all()
    return [_serialize_job(j, db) for j in jobs]


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    if db.query(Job).filter(Job.job_code == payload.job_code).first():
        raise HTTPException(status_code=400, detail="Job code already exists")

    job = Job(
        job_code=payload.job_code,
        company=payload.company,
        position=payload.position,
        country=payload.country,
        slots=payload.slots,
        salary_range=payload.salary_range,
        active=payload.active,
        description=payload.description,
        education_trade=payload.education_trade,
        min_years=payload.min_years,
        max_years=payload.max_years,
        skills=json.dumps(payload.skills),
        discipline=payload.discipline,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    return _serialize_job(job, db)


@router.put("/{job_id}", response_model=JobOut)
def update_job(
    job_id: str,
    payload: JobUpdate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    update_data = payload.model_dump(exclude_unset=True)
    if "skills" in update_data and update_data["skills"] is not None:
        update_data["skills"] = json.dumps(update_data["skills"])
    for key, val in update_data.items():
        setattr(job, key, val)

    db.commit()
    db.refresh(job)
    return _serialize_job(job, db)


@router.delete("/{job_id}", response_model=JobOut)
def soft_delete_job(
    job_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.active = False
    db.commit()
    db.refresh(job)
    return _serialize_job(job, db)
