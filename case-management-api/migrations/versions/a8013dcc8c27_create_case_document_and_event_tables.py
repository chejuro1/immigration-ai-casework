
"""create case document and event tables

Revision ID: 671e434e8064
Revises:
Create Date: 2026-12-03 21:30:10.103965
"""

from typing import Sequence, Union

from alembic import op  # type: ignore[reportMissingImports]
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "671e434e8064"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # 1. Cases table
    op.create_table(
        "cases",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False
        ),
        sa.Column(
            "case_number",
            sa.String(50),
            nullable=False,
            unique=True
        ),
        sa.Column(
            "applicant_name",
            sa.String(255),
            nullable=False
        ),
        sa.Column(
            "application_type",
            sa.String(100),
            nullable=False
        ),
        sa.Column(
            "status",
            sa.String(50),
            nullable=False,
            server_default="Submitted"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()")
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()")
        ),
    )

    op.create_index(
        "ix_cases_case_number",
        "cases",
        ["case_number"],
        unique=True
    )

    op.create_index(
        "ix_cases_status",
        "cases",
        ["status"]
    )

    # 2. Documents table
    op.create_table(
        "documents",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False
        ),
        sa.Column(
            "case_id",
            sa.Uuid(),
            sa.ForeignKey("cases.id", ondelete="CASCADE"),
            nullable=False
        ),
        sa.Column(
            "file_name",
            sa.String(255),
            nullable=False
        ),
        sa.Column(
            "document_type",
            sa.String(100),
            nullable=True
        ),
        sa.Column(
            "content_type",
            sa.String(150),
            nullable=True
        ),
        sa.Column(
            "blob_name",
            sa.String(500),
            nullable=False
        ),
        sa.Column(
            "file_size",
            sa.BigInteger(),
            nullable=True
        ),
        sa.Column(
            "document_status",
            sa.String(50),
            nullable=False,
            server_default="Uploaded"
        ),
        sa.Column(
            "uploaded_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()")
        ),
    )

    op.create_index(
        "ix_documents_case_id",
        "documents",
        ["case_id"]
    )

    # 3. Case events / audit table
    op.create_table(
        "case_events",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False
        ),
        sa.Column(
            "case_id",
            sa.Uuid(),
            sa.ForeignKey("cases.id", ondelete="CASCADE"),
            nullable=False
        ),
        sa.Column(
            "event_type",
            sa.String(100),
            nullable=False
        ),
        sa.Column(
            "description",
            sa.UnicodeText(),
            nullable=True
        ),
        sa.Column(
            "actor",
            sa.String(255),
            nullable=True
        ),
        sa.Column(
            "event_data",
            sa.UnicodeText(),
            nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()")
        ),
    )

    op.create_index(
        "ix_case_events_case_id",
        "case_events",
        ["case_id"]
    )

    op.create_index(
        "ix_case_events_created_at",
        "case_events",
        ["created_at"]
    )


def downgrade() -> None:

    op.drop_index(
        "ix_case_events_created_at",
        table_name="case_events"
    )

    op.drop_index(
        "ix_case_events_case_id",
        table_name="case_events"
    )

    op.drop_table("case_events")

    op.drop_index(
        "ix_documents_case_id",
        table_name="documents"
    )

    op.drop_table("documents")

    op.drop_index(
        "ix_cases_status",
        table_name="cases"
    )

    op.drop_index(
        "ix_cases_case_number",
        table_name="cases"
    )

    op.drop_table("cases")
