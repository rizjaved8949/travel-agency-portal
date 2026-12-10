from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.config import settings
from app.db import get_db, get_supabase_client
from app.models import Candidate, Document, User
from app.schemas import DocumentOut
from app.services.drive import download_file_from_drive, upload_file_to_drive

router = APIRouter(prefix="/documents", tags=["Documents"])

LOCAL_UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    candidate_id: str = Form(...),
    doc_type: str = Form("other"),
    file: UploadFile = File(...),
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    if doc_type not in {"cv", "cnic", "passport", "photo", "other"}:
        doc_type = "other"

    content = await file.read()
    safe_name = Path(file.filename or "document").name
    storage_path = f"{candidate.ref_number}/{uuid4().hex}_{safe_name}"

    supabase = get_supabase_client()
    if settings.ENVIRONMENT == "production" and not supabase:
        raise HTTPException(status_code=503, detail="Document storage is not configured")
    if supabase:
        try:
            supabase.storage.from_(settings.SUPABASE_STORAGE_BUCKET).upload(
                storage_path,
                content,
                {"content-type": file.content_type or "application/octet-stream"},
            )
        except Exception as exc:
            if settings.ENVIRONMENT == "production":
                raise HTTPException(status_code=502, detail="Document upload failed") from exc
            LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            dest = LOCAL_UPLOAD_DIR / storage_path.replace("/", "_")
            dest.write_bytes(content)
    else:
        LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        dest = LOCAL_UPLOAD_DIR / storage_path.replace("/", "_")
        dest.write_bytes(content)

    # Optional mirror into candidate's Drive folder
    drive_file_id = upload_file_to_drive(
        candidate.drive_folder_url,
        safe_name,
        content,
        file.content_type or "application/octet-stream",
    )

    doc = Document(
        candidate_id=candidate.id,
        file_name=safe_name,
        storage_path=storage_path,
        drive_file_id=drive_file_id,
        doc_type=doc_type,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.get("/{candidate_id}", response_model=list[DocumentOut])
def list_candidate_documents(
    candidate_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    docs = (
        db.query(Document)
        .filter(Document.candidate_id == candidate_id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    return [DocumentOut.model_validate(d) for d in docs]


@router.get("/download/{doc_id}")
def download_document(
    doc_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    supabase = get_supabase_client()
    if supabase and doc.storage_path:
        try:
            signed = supabase.storage.from_(settings.SUPABASE_STORAGE_BUCKET).create_signed_url(
                doc.storage_path, 3600
            )
            if signed and signed.get("signedURL"):
                return {"url": signed["signedURL"], "file_name": doc.file_name}
        except Exception:
            pass

    if doc.storage_path:
        local_file = LOCAL_UPLOAD_DIR / doc.storage_path.replace("/", "_")
        if local_file.exists():
            return Response(
                content=local_file.read_bytes(),
                media_type="application/octet-stream",
                headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
            )

    if doc.drive_file_id:
        drive_bytes = download_file_from_drive(doc.drive_file_id)
        if drive_bytes:
            return Response(
                content=drive_bytes,
                media_type="application/octet-stream",
                headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
            )
        raise HTTPException(
            status_code=502,
            detail="The linked Google Drive document could not be downloaded. Check Drive access and try again.",
        )

    # Seeded sample documents may not have a backing file.
    demo_bytes = (
        f"GlobalHire Document Preview\nFile: {doc.file_name}\nType: {doc.doc_type}\n".encode(
            "utf-8"
        )
    )
    return Response(
        content=demo_bytes,
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
    )


@router.delete("/{doc_id}")
def delete_document(
    doc_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(doc)
    db.commit()
    return {"ok": True}
