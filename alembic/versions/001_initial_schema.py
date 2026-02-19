"""Initial schema.

Revision ID: 001
Revises: None
Create Date: 2026-02-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "processed_emails",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("message_id", sa.String(512), unique=True, nullable=False),
        sa.Column("uid", sa.Integer, nullable=False),
        sa.Column("from_email", sa.String(320), nullable=False),
        sa.Column("from_name", sa.String(512), server_default=""),
        sa.Column("company", sa.String(512), server_default=""),
        sa.Column("subject", sa.String(1024), server_default=""),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("template_code", sa.String(128), nullable=True),
        sa.Column("template_name", sa.String(256), nullable=True),
        sa.Column("escalation_level", sa.Integer, nullable=True),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="processed"),
        sa.Column("filter_reason", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text, server_default=""),
        sa.Column("extracted_data", JSONB, nullable=True),
        sa.Column("raw_body", sa.Text, server_default=""),
        sa.Column("response_sent", sa.Boolean, server_default=sa.text("false")),
        sa.Column("manager_notified", sa.Boolean, server_default=sa.text("false")),
        sa.Column("bitrix_lead_id", sa.Integer, nullable=True),
    )
    op.create_index("ix_processed_emails_from_email", "processed_emails", ["from_email"])
    op.create_index("ix_processed_emails_status", "processed_emails", ["status"])
    op.create_index("ix_processed_emails_processed_at", "processed_emails", ["processed_at"])

    op.create_table(
        "response_templates",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(128), unique=True, nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("escalation_level", sa.Integer, nullable=False, server_default="1"),
        sa.Column("subject_template", sa.String(1024), server_default="Re: {original_subject}"),
        sa.Column("body_template", sa.Text, nullable=False),
        sa.Column("variables", JSONB, server_default="[]"),
        sa.Column("is_active", sa.Boolean, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "processing_logs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "email_id",
            sa.Integer,
            sa.ForeignKey("processed_emails.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text, server_default=""),
        sa.Column("error_message", sa.Text, server_default=""),
        sa.Column("duration_ms", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_processing_logs_email_id", "processing_logs", ["email_id"])

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("processing_logs")
    op.drop_table("response_templates")
    op.drop_table("processed_emails")
    op.drop_table("app_settings")
