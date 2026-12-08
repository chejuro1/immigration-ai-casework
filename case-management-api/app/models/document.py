
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.case import utc_now
from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"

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

    file_name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    document_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    content_type: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )

    blob_name: Mapped[str] = mapped_column(
        String(500), nullable=False
    )

    file_size: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )

    document_status: Mapped[str] = mapped_column(
        String(50), default="Uploaded", nullable=False
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=utc_now, nullable=False
    )

    case: Mapped["Case"] = relationship(
        back_populates="documents"
    )
