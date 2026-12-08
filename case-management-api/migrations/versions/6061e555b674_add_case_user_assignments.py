
"""add case user assignments

Revision ID: 6061e555b674
Revises: 671e434e8064
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

revision: str = "6061e555b674"
down_revision: Union[str, Sequence[str], None] = "671e434e8064"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create case user assignments without modifying existing tables."""

    op.create_table(
        "case_user_assignments",
        sa.Column(
            "id",
            sa.Integer(),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "case_id",
            mssql.UNIQUEIDENTIFIER(),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "assigned_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.Column(
            "assigned_by",
            sa.String(length=100),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name="fk_case_user_assignments_case_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "case_id",
            "user_id",
            name="uq_case_user_assignment",
        ),
    )

    op.create_index(
        "ix_case_user_assignments_case_id",
        "case_user_assignments",
        ["case_id"],
        unique=False,
    )

    op.create_index(
        "ix_case_user_assignments_user_id",
        "case_user_assignments",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove only the case user assignments table."""

    op.drop_index(
        "ix_case_user_assignments_user_id",
        table_name="case_user_assignments",
    )

    op.drop_index(
        "ix_case_user_assignments_case_id",
        table_name="case_user_assignments",
    )

    op.drop_table("case_user_assignments")
