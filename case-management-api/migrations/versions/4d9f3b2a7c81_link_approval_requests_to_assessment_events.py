"""link approval requests to assessment events

Revision ID: 4d9f3b2a7c81
Revises: 71e62621bb3c
Create Date: 2026-12-29
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4d9f3b2a7c81"
down_revision: Union[str, Sequence[str], None] = "71e62621bb3c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Link approval requests to assessment events."""

    op.add_column(
        "approval_requests",
        sa.Column("assessment_event_id", sa.Uuid(), nullable=True),
    )

    op.create_foreign_key(
        "fk_approval_requests_assessment_event_id_outbox_events",
        "approval_requests",
        "outbox_events",
        ["assessment_event_id"],
        ["id"],
    )

    op.create_index(
        "uq_approval_requests_assessment_event_id",
        "approval_requests",
        ["assessment_event_id"],
        unique=True,
        mssql_where=sa.text("assessment_event_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Remove the assessment event link."""

    op.drop_index(
        "uq_approval_requests_assessment_event_id",
        table_name="approval_requests",
    )

    op.drop_constraint(
        "fk_approval_requests_assessment_event_id_outbox_events",
        "approval_requests",
        type_="foreignkey",
    )

    op.drop_column(
        "approval_requests",
        "assessment_event_id",
    )
