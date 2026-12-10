from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.config import DEFAULT_COUNTRIES, settings
from app.db import get_db
from app.models import PortalSettings, User
from app.schemas import PortalSettingsOut, PortalSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


def _get_or_create_settings(db: Session) -> PortalSettings:
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if not cfg:
        cfg = PortalSettings(
            id=1,
            agency_name=settings.AGENCY_NAME,
            whatsapp_number=settings.WHATSAPP_NUMBER,
            sheet_id=settings.SHEET_ID,
            email_sheet_id=settings.EMAIL_SHEET_ID,
            email_applications_sheet_id=settings.EMAIL_APPLICATIONS_SHEET_ID,
            drive_folder_id=settings.DRIVE_ROOT_FOLDER_ID,
            email_drive_folder_id=settings.EMAIL_DRIVE_ROOT_FOLDER_ID,
            countries=DEFAULT_COUNTRIES,
            penalize_cross_discipline=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


@router.get("", response_model=PortalSettingsOut)
def read_settings(
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    return PortalSettingsOut.model_validate(_get_or_create_settings(db))


@router.put("", response_model=PortalSettingsOut)
def update_settings(
    payload: PortalSettingsUpdate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_settings(db)
    updates = payload.model_dump(exclude_unset=True)
    if "countries" in updates:
        countries = list(dict.fromkeys(
            country.strip()
            for country in (updates["countries"] or [])
            if country and country.strip()
        ))
        if not countries:
            raise HTTPException(status_code=422, detail="Add at least one destination country.")
        updates["countries"] = countries
    for key, val in updates.items():
        setattr(cfg, key, val)
    db.commit()
    db.refresh(cfg)
    return PortalSettingsOut.model_validate(cfg)
