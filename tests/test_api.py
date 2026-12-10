import os

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_portal.db"
os.environ["WHATSAPP_DATABASE_URL"] = "sqlite:///./test_portal.db"

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

from docx import Document as WordDocument
from fastapi.testclient import TestClient
from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password
from app.db import Base, SessionLocal, engine
from app.main import app
from app.models import Candidate, Document, Job, User


def get_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_whatsapp_webhook_is_available_in_merged_app(monkeypatch):
    import hashlib
    import hmac
    import json

    from app.whatsapp import config as whatsapp_config
    from app.whatsapp import flow as whatsapp_flow

    secret = "test-webhook-secret"
    message = {
        "from": "923001234567",
        "id": "test-message-id",
        "type": "text",
        "text": {"body": "Hello"},
    }
    dispatched = []

    async def record_message(received, profile_name):
        dispatched.append((received, profile_name))

    monkeypatch.setattr(whatsapp_config, "WA_VERIFY_TOKEN", "test-verify-token")
    monkeypatch.setattr(whatsapp_config, "WA_APP_SECRET", secret)
    monkeypatch.setattr(whatsapp_flow, "handle_message", record_message)

    try:
        with TestClient(app) as client:
            verify = client.get(
                "/webhook",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "test-verify-token",
                    "hub.challenge": "test-challenge",
                },
            )
            assert verify.status_code == 200
            assert verify.text == "test-challenge"

            payload = json.dumps(
                {
                    "entry": [
                        {
                            "changes": [
                                {
                                    "field": "messages",
                                    "value": {
                                        "contacts": [
                                            {
                                                "wa_id": message["from"],
                                                "profile": {"name": "Test User"},
                                            }
                                        ],
                                        "messages": [message],
                                    },
                                }
                            ]
                        }
                    ]
                },
                separators=(",", ":"),
            ).encode()
            signature = "sha256=" + hmac.new(
                secret.encode(), payload, hashlib.sha256
            ).hexdigest()
            response = client.post(
                "/webhook",
                content=payload,
                headers={"X-Hub-Signature-256": signature},
            )
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
            assert dispatched == [(message, "Test User")]
    finally:
        engine.dispose()


def test_agency_portal_workflow():
    if os.path.exists("test_portal.db"):
        os.remove("test_portal.db")

    with TestClient(app) as client:
        # 1. Health check (both root & /api/v1)
        h1 = client.get("/health")
        h2 = client.get("/api/v1/health")
        assert h1.status_code == 200 and h1.json()["ok"] is True
        assert h2.status_code == 200 and h2.json()["db"] is True

        # 2. Login as Agency User
        admin_token = get_token(client, "admin@globalhire.pk", "admin123")
        admin_hdr = {"Authorization": f"Bearer {admin_token}"}

        # 3. Jobs CRUD
        jobs_resp = client.get("/api/v1/jobs", headers=admin_hdr)
        assert jobs_resp.status_code == 200
        assert len(jobs_resp.json()) == 3

        create_job = client.post(
            "/api/v1/jobs",
            json={
                "job_code": "J004",
                "company": "Qatar Energy Services",
                "position": "Electrical Technician",
                "country": "Qatar",
                "slots": 15,
                "salary_range": "QAR 4,000 - 5,000",
                "skills": ["HV Switchgear", "PLC"],
                "min_years": 2,
                "max_years": 6,
            },
            headers=admin_hdr,
        )
        assert create_job.status_code == 201
        job_id = create_job.json()["id"]

        # 4. Create candidate + status update -> triggers email log
        cand_resp = client.post(
            "/api/v1/candidates",
            json={
                "full_name": "Imran Siddiqui",
                "email": "imran@example.com",
                "wa_number": "+92 300 9876543",
                "cnic": "35201-1234567-9",
                "applied_job_id": job_id,
                "target_role": "Electrical Technician",
                "years_experience": 4,
                "skills": ["HV Switchgear", "PLC"],
                "preferred_country": "Qatar",
            },
            headers=admin_hdr,
        )
        assert cand_resp.status_code == 201
        cand_id = cand_resp.json()["id"]

        patch_resp = client.patch(
            f"/api/v1/candidates/{cand_id}/status",
            json={"status": "shortlisted", "pipeline_stage": "Shortlisted", "send_email": True},
            headers=admin_hdr,
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["status"] == "shortlisted"

        logs_resp = client.get(f"/api/v1/email/logs/{cand_id}", headers=admin_hdr)
        assert logs_resp.status_code == 200
        assert len(logs_resp.json()) == 1
        assert logs_resp.json()[0]["template"] == "shortlisted"

        # 5. Upload document
        upload_resp = client.post(
            "/api/v1/documents/upload",
            data={"candidate_id": cand_id, "doc_type": "passport"},
            files={"file": ("passport_scan.pdf", b"%PDF-1.4 sample", "application/pdf")},
            headers=admin_hdr,
        )
        assert upload_resp.status_code == 201
        assert upload_resp.json()["doc_type"] == "passport"

        # 6. Sync, Settings, Email Templates & CSV export
        assert client.post("/api/v1/sync/sheets", headers=admin_hdr).status_code == 200
        assert client.post("/api/v1/sync/drive", headers=admin_hdr).status_code == 200
        assert client.get("/api/v1/sync/status", headers=admin_hdr).status_code == 200
        assert client.get("/api/v1/settings", headers=admin_hdr).status_code == 200
        assert client.get("/api/v1/email/templates", headers=admin_hdr).status_code == 200
        export_resp = client.get("/api/v1/candidates/export", headers=admin_hdr)
        assert export_resp.status_code == 200
        assert "Imran Siddiqui" in export_resp.text

        # 7. Soft delete job
        del_resp = client.delete(f"/api/v1/jobs/{job_id}", headers=admin_hdr)
        assert del_resp.status_code == 200
        assert del_resp.json()["active"] is False

    engine.dispose()
    if os.path.exists("test_portal.db"):
        os.remove("test_portal.db")


def test_only_admin_accounts_can_sign_in():
    if os.path.exists("test_portal.db"):
        os.remove("test_portal.db")

    with TestClient(app) as client:
        db = SessionLocal()
        try:
            db.connection().exec_driver_sql("PRAGMA ignore_check_constraints = ON")
            db.add(
                User(
                    email="legacy-staff@example.com",
                    full_name="Legacy Staff",
                    role="staff",
                    password_hash=hash_password("staff123"),
                )
            )
            db.commit()
        finally:
            db.close()

        assert client.post(
            "/api/v1/auth/login",
            json={"email": "legacy-staff@example.com", "password": "staff123"},
        ).status_code == 403
        assert client.post(
            "/api/v1/auth/register",
            json={
                "email": "candidate@example.com",
                "password": "candidate123",
                "full_name": "Candidate",
                "role": "candidate",
            },
        ).status_code == 404

    engine.dispose()
    if os.path.exists("test_portal.db"):
        os.remove("test_portal.db")


def test_read_candidate_rows_maps_partial_whatsapp_headers(monkeypatch):
    from app.services import sheets

    service = Mock()
    service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
        "values": [
            ["Sr No", "Name", "Father Name", "Gulf/Foreign Experience", "CV Link", "Job ID"],
            ["72", "", "", "", "https://drive.google.com/file/d/cv-file-72/view", "JOB-72"],
        ]
    }
    monkeypatch.setattr(sheets, "get_sheets_service", lambda: service)

    rows = sheets.read_candidate_rows("test-sheet-id")

    assert rows == [
        {
            "sheet_row": 2,
            "sr_no": "72",
            "job_code": "JOB-72",
            "cv_url": "https://drive.google.com/file/d/cv-file-72/view",
            "ref_number": "WA-72",
        }
    ]


def test_read_job_rows_maps_whatsapp_headers(monkeypatch):
    from app.services import sheets

    service = Mock()
    service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
        "values": [
            ["Job ID", "Company", "Position", "Country", "Active"],
            ["JOB-72", "Test Company", "Welder", "Qatar", "TRUE"],
        ]
    }
    monkeypatch.setattr(sheets, "get_sheets_service", lambda: service)

    assert sheets.read_job_rows("test-sheet-id") == [
        {
            "sheet_row": 2,
            "job_code": "JOB-72",
            "company": "Test Company",
            "position": "Welder",
            "country": "Qatar",
            "active": "TRUE",
        }
    ]


def test_cv_parser_extracts_explicit_candidate_fields():
    from app.services.cv_parser import extract_candidate_fields

    fields = extract_candidate_fields(
        "Amina Khan\n"
        "Father Name: Nasir Khan\n"
        "Email: amina@example.test\n"
        "Phone: +92 300 1234567\n"
        "CNIC: 12345-1234567-1\n"
        "Date of Birth: 12/05/1990\n"
        "Education: Bachelor of Commerce\n"
        "Gulf/Foreign Experience: 3 years\n"
        "Pakistan Experience: 2 years\n"
        "Total Experience: 5 years\n"
        "Skills: Excel, Bookkeeping, Payroll\n"
    )

    assert fields["full_name"] == "Amina Khan"
    assert fields["fathers_name"] == "Nasir Khan"
    assert fields["email"] == "amina@example.test"
    assert fields["wa_number"] == "+92 300 1234567"
    assert fields["cnic"] == "12345-1234567-1"
    assert fields["dob"].isoformat() == "1990-05-12"
    assert fields["education"] == "Bachelor of Commerce"
    assert fields["gulf_experience"] == "3 years"
    assert fields["pakistan_experience"] == "2 years"
    assert fields["years_experience"] == 5.0
    assert fields["skills"] == ["Excel", "Bookkeeping", "Payroll"]


def test_docx_cv_text_extraction():
    from app.services.cv_parser import extract_cv_text

    document = WordDocument()
    document.add_paragraph("Full Name: Amina Khan")
    output = BytesIO()
    document.save(output)

    assert extract_cv_text(output.getvalue(), "candidate.docx").startswith("Full Name")


def test_sheet_sync_enriches_partial_candidate_and_deduplicates_cv(monkeypatch):
    from app.services import sync as sync_service

    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=test_engine)
    test_session_factory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(
        sync_service,
        "settings",
        SimpleNamespace(is_google_configured=True, SHEET_ID="test-sheet-id"),
    )
    monkeypatch.setattr(
        sync_service,
        "read_job_rows",
        lambda sheet_id: [
            {
                "sheet_row": 2,
                "job_code": "JOB-72",
                "company": "Test Company",
                "position": "Welder",
                "country": "Qatar",
                "active": "TRUE",
            }
        ],
    )
    monkeypatch.setattr(
        sync_service,
        "read_candidate_rows",
        lambda sheet_id: [
            {
                "sheet_row": 2,
                "ref_number": "WA-72",
                "sr_no": "72",
                "job_code": "JOB-72",
                "drive_folder_url": "https://drive.google.com/drive/folders/folder-id-72",
                "cv_url": "https://drive.google.com/file/d/cv-file-72/view",
            }
        ],
    )
    monkeypatch.setattr(
        sync_service,
        "list_folder_files",
        lambda folder_link, **kwargs: (_ for _ in ()).throw(PermissionError()),
    )
    monkeypatch.setattr(
        sync_service,
        "get_drive_file_metadata",
        lambda file_id: {
            "id": file_id,
            "name": "candidate-cv.pdf",
            "mimeType": "application/pdf",
        },
    )
    monkeypatch.setattr(
        sync_service,
        "_extract_fields_from_cv",
        lambda cv_file, row_number, issues: {
            "full_name": "Amina Khan",
            "email": "amina@example.test",
            "education": "Bachelor of Commerce",
            "skills": ["Excel", "Bookkeeping"],
        },
    )

    try:
        with test_session_factory() as db:
            first_sync = sync_service.sync_sheets_to_db(db)
            assert "Drive folder could not be listed" in first_sync.errors

            candidate = db.query(Candidate).filter_by(ref_number="WA-72").one()
            job = db.query(Job).filter_by(job_code="JOB-72").one()
            document = db.query(Document).filter_by(candidate_id=candidate.id).one()
            assert candidate.full_name == "Amina Khan"
            assert candidate.email == "amina@example.test"
            assert candidate.education == "Bachelor of Commerce"
            assert candidate.skills == '["Excel", "Bookkeeping"]'
            assert candidate.applied_job_id == job.id
            assert document.drive_file_id == "cv-file-72"
            assert document.doc_type == "cv"

            second_sync = sync_service.sync_sheets_to_db(db)
            assert "Drive folder could not be listed" in second_sync.errors
            assert db.query(Candidate).filter_by(ref_number="WA-72").count() == 1
            assert db.query(Job).filter_by(job_code="JOB-72").count() == 1
            assert db.query(Document).filter_by(drive_file_id="cv-file-72").count() == 1
    finally:
        test_engine.dispose()


def test_drive_document_download_failure_is_reported(monkeypatch):
    from app.routers import documents as document_router

    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=test_engine)
    test_session_factory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(document_router, "download_file_from_drive", lambda file_id: None)

    try:
        with test_session_factory() as db:
            candidate = Candidate(ref_number="WA-DRIVE-1", full_name="Drive Candidate")
            db.add(candidate)
            db.flush()
            document = Document(
                candidate_id=candidate.id,
                file_name="candidate-cv.pdf",
                drive_file_id="drive-file-id-1",
                doc_type="cv",
            )
            db.add(document)
            db.commit()

            with pytest.raises(HTTPException) as exc_info:
                document_router.download_document(document.id, None, db)

            assert exc_info.value.status_code == 502
    finally:
        test_engine.dispose()
