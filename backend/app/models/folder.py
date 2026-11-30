from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.attachment import Attachment
    from app.models.user import User

MAX_FOLDER_NAME_LENGTH = 120


def normalize_folder_name(value: str) -> str:
    """Trim and validate a folder name.

    Kept on the model module so schemas, services and ORM writes all share one
    definition. Raises ``ValueError`` for invalid names.
    """

    if not isinstance(value, str):
        raise ValueError("Folder name must be a string.")
    name = value.strip()
    if not name or len(name) > MAX_FOLDER_NAME_LENGTH:
        raise ValueError(f"Folder name must be between 1 and {MAX_FOLDER_NAME_LENGTH} characters.")
    if "/" in name or "\\" in name:
        raise ValueError("Folder name must not contain '/' or '\\'.")
    return name


class Folder(Base, TimestampMixin):
    """User-owned tree used to organize attachment metadata."""

    __tablename__ = "folders"
    __table_args__ = (
        Index("ix_folders_user_id", "user_id"),
        Index("ix_folders_user_parent", "user_id", "parent_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(MAX_FOLDER_NAME_LENGTH), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("folders.id", ondelete="RESTRICT"),
        nullable=True,
    )

    user: Mapped[User] = relationship(back_populates="folders")
    parent: Mapped[Folder | None] = relationship(
        "Folder",
        back_populates="children",
        remote_side=[id],
        foreign_keys=[parent_id],
    )
    # No delete cascade: the service refuses to delete folders that still have
    # children, so RESTRICT is enforced at both layers.
    children: Mapped[list[Folder]] = relationship(
        "Folder",
        back_populates="parent",
        foreign_keys=[parent_id],
    )
    attachments: Mapped[list[Attachment]] = relationship(
        back_populates="folder",
        foreign_keys="Attachment.folder_id",
    )

    @validates("name")
    def _validate_name(self, key: str, value: str) -> str:
        return normalize_folder_name(value)
