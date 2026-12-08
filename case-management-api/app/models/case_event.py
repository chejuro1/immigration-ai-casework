
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UnicodeText, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.case import utc_now
from app.core.database import Base


class CaseEvent(Base):
    __tablename__ = "case_events"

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

    event_type: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        UnicodeText, nullable=True
    )

    actor: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    event_data: Mapped[str | None] = mapped_column(
        UnicodeText, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=utc_now, nullable=False
    )

    case: Mapped["Case"] = relationship(
        back_populates="events"
    )
