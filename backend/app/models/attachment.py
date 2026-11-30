from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.calendar_item import CalendarItem
    from app.models.folder import Folder
    from app.models.user import User


class AttachmentPurpose(enum.StrEnum):
    """Purpose label for grouping workspace files."""

    INSTRUCTIONS = "instructions"
    REFERENCE = "reference"
    DRAFT = "draft"
    FINAL = "final"


class Attachment(Base, TimestampMixin):
    """Metadata for a private file attached to a CalendarItem."""

    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_user_display_name", "user_id", "display_name"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("calendar_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(32), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)

    purpose: Mapped[AttachmentPurpose] = mapped_column(
        Enum(AttachmentPurpose, native_enum=False),
        default=AttachmentPurpose.REFERENCE,
        server_default="reference",
        nullable=False,
    )

    # Opaque internal key (e.g., "<user_id>/<uuid>.bin") — never exposed to clients
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)

    # Optional Telegram file reference for fast bot re-sending
    telegram_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="attachments")
    item: Mapped[CalendarItem] = relationship(back_populates="attachments")
    folder: Mapped[Folder | None] = relationship(
        back_populates="attachments",
        foreign_keys=[folder_id],
    )
