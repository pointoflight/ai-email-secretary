"""Add account_email column for multi-mailbox support.

Revision ID: 002
Revises: 001
Create Date: 2026-02-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "processed_emails",
        sa.Column("account_email", sa.String(320), server_default="", nullable=True),
    )


def downgrade() -> None:
    op.drop_column("processed_emails", "account_email")
