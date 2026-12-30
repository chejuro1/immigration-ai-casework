import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UnicodeText,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.case import utc_now


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    __table_args__ = (
        Index(
            "uq_approval_requests_assessment_event_id",
            "assessment_event_id",
            unique=True,
            mssql_where=text("assessment_event_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    assessment_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("outbox_events.id"),
        nullable=True,
    )

    requested_action: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    action_payload: Mapped[str] = mapped_column(
        UnicodeText, nullable=False
    )

    justification: Mapped[str | None] = mapped_column(
        UnicodeText, nullable=True
    )

    requested_by: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), default="Pending", nullable=False, index=True
    )

    decided_by: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    decision_comment: Mapped[str | None] = mapped_column(
        UnicodeText, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=utc_now, nullable=False
    )

    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )

    case: Mapped["Case"] = relationship(
        back_populates="approval_requests"
    )
