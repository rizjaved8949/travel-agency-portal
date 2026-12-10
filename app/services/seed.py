from datetime import date, datetime, timezone
import json

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import DEFAULT_COUNTRIES, settings
from app.models import (
    Candidate,
    Document,
    EmailLog,
    EmailTemplate,
    Job,
    PortalSettings,
    SyncLog,
    User,
)

DEFAULT_TEMPLATES = [
    {
        "name": "application_received",
        "subject": "Application Received — {{job_position}} ({{ref_number}})",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Thank you for applying for <strong>{{job_position}}</strong> at <strong>{{company}}</strong> "
            "through {{agency_name}}. Your reference number is <strong>{{ref_number}}</strong>.</p>"
            "<p>Regards,<br/>{{agency_name}}</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Thank you for applying for {{job_position}} at {{company}} "
            "via {{agency_name}}. Your reference number is {{ref_number}}."
        ),
    },
    {
        "name": "shortlisted",
        "subject": "Congratulations! Shortlisted for {{job_position}} ({{ref_number}})",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Your profile ({{ref_number}}) has been <strong>shortlisted</strong> for "
            "<strong>{{job_position}}</strong> at <strong>{{company}}</strong>.</p>"
            "<p>Regards,<br/>{{agency_name}}</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Your profile ({{ref_number}}) has been shortlisted for "
            "{{job_position}} at {{company}}."
        ),
    },
    {
        "name": "documents_required",
        "subject": "Documents Needed — {{job_position}} ({{ref_number}})",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Please submit your passport, CNIC, CV, and photo to proceed with "
            "<strong>{{job_position}}</strong> ({{ref_number}}).</p>"
            "<p>Please contact {{agency_name}} to submit your documents.</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Please submit your passport, CNIC, CV, and photo "
            "for {{job_position}} ({{ref_number}}). Contact {{agency_name}} to submit them."
        ),
    },
    {
        "name": "visa_processing",
        "subject": "Visa & Protector Processing Started — {{ref_number}}",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Your application ({{ref_number}}) for <strong>{{job_position}}</strong> at "
            "<strong>{{company}}</strong> is now in <strong>Visa Processing</strong>.</p>"
            "<p>Regards,<br/>{{agency_name}}</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Your application ({{ref_number}}) for {{job_position}} at "
            "{{company}} is now in Visa Processing."
        ),
    },
    {
        "name": "deployed_congratulations",
        "subject": "Deployment Confirmed! — {{job_position}} ({{ref_number}})",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Congratulations! Your deployment for <strong>{{job_position}}</strong> at "
            "<strong>{{company}}</strong> is confirmed.</p>"
            "<p>Regards,<br/>{{agency_name}}</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Congratulations! Your deployment for {{job_position}} at "
            "{{company}} ({{ref_number}}) is confirmed."
        ),
    },
    {
        "name": "application_rejected",
        "subject": "Application Update — {{job_position}} ({{ref_number}})",
        "body_html": (
            "<p>Dear {{candidate_name}},</p>"
            "<p>Thank you for applying for <strong>{{job_position}}</strong> at <strong>{{company}}</strong>. "
            "We are unable to proceed for this role at the moment, but your profile remains in our pool.</p>"
            "<p>Regards,<br/>{{agency_name}}</p>"
        ),
        "body_text": (
            "Dear {{candidate_name}}, Thank you for applying for {{job_position}} ({{ref_number}}). "
            "We are unable to proceed at the moment."
        ),
    },
]


def ensure_seed_data(db: Session) -> None:
    """Idempotently seed settings, email templates, and agency workspace sample data."""
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if not cfg:
        db.add(
            PortalSettings(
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
        )
        db.commit()

    for tmpl in DEFAULT_TEMPLATES:
        exists = db.query(EmailTemplate).filter(EmailTemplate.name == tmpl["name"]).first()
        if not exists:
            db.add(EmailTemplate(**tmpl))
    db.commit()

    if settings.ENVIRONMENT == "production" or db.query(User).count() > 0 or db.query(Job).count() > 0:
        return

    job_swe = Job(
        job_code="J001",
        company="TechBridge Solutions",
        position="Senior Software Engineer",
        country="United Arab Emirates",
        slots=8,
        salary_range="AED 14,000 - 18,000",
        active=True,
        description="Build scalable web platforms for enterprise Gulf clients using React, TypeScript, and Node.js.",
        education_trade="BS Computer Science / Software Engineering",
        min_years=3,
        max_years=6,
        skills=json.dumps(["React", "TypeScript", "Node.js", "AWS"]),
        discipline="Software Engineering",
    )
    job_hvac = Job(
        job_code="J002",
        company="Al Rashid Contracting",
        position="Mechanical HVAC Engineer",
        country="Saudi Arabia",
        slots=12,
        salary_range="SAR 9,500 - 13,000",
        active=True,
        description="Lead HVAC design, chilled water systems, and MEP site supervision in Riyadh.",
        education_trade="BE Mechanical Engineering",
        min_years=4,
        max_years=8,
        skills=json.dumps(["HVAC", "AutoCAD", "Revit"]),
        discipline="Mechanical Engineering",
    )
    job_driver = Job(
        job_code="J003",
        company="Gulf Logistics Group",
        position="Heavy Vehicle Driver",
        country="Qatar",
        slots=20,
        salary_range="QAR 3,200 - 4,000",
        active=True,
        description="Operate heavy commercial fleet across Doha industrial corridors with clean safety record.",
        education_trade="Matric / Valid HTV License",
        min_years=2,
        max_years=10,
        skills=json.dumps(["Heavy Vehicle License", "Defensive Driving"]),
        discipline="Driving",
    )
    db.add_all([job_swe, job_hvac, job_driver])
    db.flush()

    agency_admin = User(
        email="admin@globalhire.pk",
        full_name="Ayesha Malik",
        role="admin",
        password_hash=hash_password("admin123"),
    )
    db.add(agency_admin)
    db.flush()

    candidates_seed = [
        Candidate(
            ref_number="0001",
            wa_number="+92 300 4112233",
            full_name="Sara Malik",
            fathers_name="Tariq Malik",
            dob=date(1996, 5, 14),
            cnic="61101-2345678-2",
            passport="PK-9928310",
            gulf_experience="1 year remote Dubai client",
            pakistan_experience="3 years full-stack web apps",
            education="Software Engineering",
            email="sara.malik@example.com",
            applied_job_id=job_swe.id,
            status="shortlisted",
            city="Islamabad, PK",
            target_role="Software Engineer",
            years_experience=4,
            skills=json.dumps(["React", "TypeScript", "Node.js", "AWS"]),
            source="Google Drive",
            discipline="Software Engineering",
            passport_status="Ready",
            preferred_country="United Arab Emirates",
            availability="Confirm with candidate",
            cv_summary="Software Engineer with 4 years of experience. Extracted skills: React, TypeScript, Node.js, AWS.",
            pipeline_stage="Shortlisted",
        ),
        Candidate(
            ref_number="0002",
            wa_number="+92 321 7788990",
            full_name="Ahmed Raza",
            fathers_name="Khalid Raza",
            dob=date(1994, 8, 22),
            cnic="35202-8877665-1",
            passport="PK-4482190",
            gulf_experience="2 years Sharjah",
            pakistan_experience="3 years Lahore",
            education="BS Computer Science",
            email="ahmed.raza@example.com",
            applied_job_id=job_swe.id,
            status="new",
            city="Lahore, PK",
            target_role="Full Stack Developer",
            years_experience=5,
            skills=json.dumps(["React", "TypeScript", "Node.js"]),
            source="Google Sheets",
            discipline="Software Engineering",
            passport_status="Ready",
            preferred_country="United Arab Emirates",
            availability="15 days notice",
            cv_summary="Full Stack Developer with 5 years building React & Node.js production apps.",
        ),
        Candidate(
            ref_number="0003",
            wa_number="+92 333 5544332",
            full_name="Bilal Khan",
            fathers_name="Aslam Khan",
            dob=date(1998, 2, 10),
            cnic="42101-6655443-9",
            passport="PK-7721094",
            gulf_experience="None",
            pakistan_experience="3 years Karachi",
            education="BS Software Engineering",
            email="bilal.khan@example.com",
            applied_job_id=job_swe.id,
            status="new",
            city="Karachi, PK",
            target_role="Frontend Developer",
            years_experience=3,
            skills=json.dumps(["React", "TypeScript", "Next.js"]),
            source="WhatsApp",
            discipline="Software Engineering",
            passport_status="Ready",
            preferred_country="United Arab Emirates",
            availability="Immediate",
            cv_summary="Frontend Developer specialized in React, TypeScript, and Next.js interfaces.",
        ),
        Candidate(
            ref_number="0004",
            wa_number="+92 301 9911223",
            full_name="Usman Tariq",
            fathers_name="Tariq Mehmood",
            dob=date(1995, 11, 3),
            cnic="37405-1122334-5",
            passport="PK-6612093",
            gulf_experience="None",
            pakistan_experience="4 years Rawalpindi",
            education="BS Computer Science",
            email="usman.tariq@example.com",
            applied_job_id=job_swe.id,
            status="new",
            city="Rawalpindi, PK",
            target_role="Backend Developer",
            years_experience=4,
            skills=json.dumps(["Node.js", "Python", "SQL"]),
            source="Email",
            discipline="Software Engineering",
            passport_status="Ready",
            preferred_country="United Arab Emirates",
            availability="30 days notice",
            cv_summary="Backend engineer experienced with Python FastAPI, Node.js, and PostgreSQL.",
        ),
        Candidate(
            ref_number="0005",
            wa_number="+92 345 2233445",
            full_name="Hassan Ali",
            fathers_name="Riaz Ali",
            dob=date(1992, 7, 19),
            cnic="35201-5566778-3",
            passport="PK-5519823",
            gulf_experience="3 years Dammam",
            pakistan_experience="4 years Lahore",
            education="BE Mechanical Engineering",
            email="hassan.ali@example.com",
            applied_job_id=job_hvac.id,
            status="new",
            city="Lahore, PK",
            target_role="Mechanical Engineer",
            years_experience=7,
            skills=json.dumps(["HVAC", "AutoCAD", "Revit"]),
            source="Google Sheets",
            discipline="Mechanical Engineering",
            passport_status="Ready",
            preferred_country="Saudi Arabia",
            availability="Immediate",
            cv_summary="Mechanical HVAC Engineer with 7 years including Saudi Arabia commercial projects.",
        ),
        Candidate(
            ref_number="0006",
            wa_number="+92 312 6677889",
            full_name="Fahad Noor",
            fathers_name="Noor Muhammad",
            dob=date(1991, 4, 28),
            cnic="36302-9988776-7",
            passport="PK-3388120",
            gulf_experience="4 years Qatar",
            pakistan_experience="3 years Multan",
            education="Intermediate / HTV License",
            email="fahad.noor@example.com",
            applied_job_id=job_driver.id,
            status="shortlisted",
            city="Multan, PK",
            target_role="Heavy Vehicle Driver",
            years_experience=7,
            skills=json.dumps(["Heavy Vehicle License", "Defensive Driving"]),
            source="WhatsApp",
            discipline="Driving",
            passport_status="Ready",
            preferred_country="Qatar",
            availability="Immediate",
            cv_summary="Experienced Gulf Heavy Vehicle Driver with valid Qatari & Pakistani HTV licenses.",
            pipeline_stage="Interview",
        ),
    ]
    db.add_all(candidates_seed)
    db.flush()

    db.add_all(
        [
            Document(
                candidate_id=candidates_seed[0].id,
                file_name="Sara_Malik_CV.pdf",
                storage_path="demo/Sara_Malik_CV.pdf",
                doc_type="cv",
            ),
            Document(
                candidate_id=candidates_seed[0].id,
                file_name="Sara_Malik_Passport.pdf",
                storage_path="demo/Sara_Malik_Passport.pdf",
                doc_type="passport",
            ),
            EmailLog(
                candidate_id=candidates_seed[0].id,
                trigger="shortlisted",
                template="shortlisted",
                sent_at=datetime.now(timezone.utc),
                success=True,
            ),
            SyncLog(
                direction="sheets->db",
                rows_affected=6,
                errors=None,
            ),
        ]
    )
    db.commit()
