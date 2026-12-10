"""Restrict portal accounts to the agency admin role.

Revision ID: 002_admin_only_users
Revises: 001_initial_schema
"""

from typing import Sequence, Union

from alembic import op

revision: str = "002_admin_only_users"
down_revision: Union[str, None] = "001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'admin'")
    op.execute("ALTER TABLE users ALTER COLUMN role DROP NOT NULL")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_admin_only")
    op.execute("UPDATE users SET role = NULL WHERE role <> 'admin'")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_role_admin_only "
        "CHECK (role IS NULL OR role = 'admin') NOT VALID"
    )
    op.execute(
        "UPDATE email_templates "
        "SET body_html = '<p>Dear {{candidate_name}},</p><p>To proceed with your application "
        "for <strong>{{job_position}}</strong> (<strong>{{company}}</strong>), please submit "
        "your passport, CNIC, CV, and photo to the agency.</p><p>Reference: {{ref_number}}</p>"
        "<p>Please contact {{agency_name}} to submit your documents.</p>', "
        "body_text = 'Dear {{candidate_name}}, Please submit your required documents "
        "(passport, CNIC, CV, photo) to {{agency_name}} for {{job_position}} ({{ref_number}}).' "
        "WHERE name = 'documents_required' AND body_html LIKE '%candidate portal%'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_admin_only")
    op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'candidate'")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_role_check "
        "CHECK (role IN ('admin', 'staff', 'candidate')) NOT VALID"
    )
