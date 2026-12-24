"""Backup export and restore using private storage.

Archives are ZIP files containing a manifest plus attachment bytes. Restore
never silently overwrites data: explicit confirmation and a strategy are required.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import create_file_access_token
from app.models.attachment import Attachment
from app.models.backup import Backup
from app.models.calendar_item import CalendarItem
from app.models.focus_session import FocusSession
from app.models.reminder import Reminder
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.backup import BackupResponse, RestorePreview
from app.schemas.calendar import validate_web_link
from app.services.attachment_service import validate_file_content
from app.services.storage_service import PrivateFileStorage

FORMAT = "chronomate-backup"
VERSION = 1
_MANIFEST_NAME = "manifest.json"
_ATTACHMENTS_PREFIX = "attachments/"
ITEM_FIELDS = [
    "title", "description", "item_type", "priority", "status", "start_at", "end_at",
    "due_at", "all_day", "timezone", "course_name", "location", "release_at",
    "submission_link", "notes", "checklist", "series_id", "recurrence_rule",
    "is_exception", "is_occurrence", "is_sample", "google_event_id", "google_sync_status",
    "created_at", "updated_at",
]
REMINDER_FIELDS = [
    "remind_at", "channel", "status", "retry_count", "max_retries", "next_retry_at",
    "last_error", "idempotency_key", "sent_at", "created_at", "updated_at",
]
FOCUS_FIELDS = [
    # No item_id: it is remapped to the restored (owned) item, never copied raw.
    "status", "planned_minutes", "break_minutes", "started_at", "paused_at",
    "resumed_at", "ended_at", "accumulated_seconds", "created_at", "updated_at",
]


def _safe_link(value: object) -> str | None:
    """Drop links a crafted archive could use for javascript:/data: XSS."""
    try:
        return validate_web_link(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class BackupService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.storage = PrivateFileStorage(settings.storage_root_path)
        self.items = CalendarItemRepository(db)

    # ------------------------------------------------------------ export
    async def create_backup(self, user: User) -> BackupResponse:
        items = await self.items.list_items(user.id, limit=10000)
        reminders = list(
            (
                await self.db.execute(
                    select(Reminder).where(Reminder.user_id == user.id)
                )
            ).scalars().all()
        )
        focus = list(
            (
                await self.db.execute(
                    select(FocusSession).where(FocusSession.user_id == user.id)
                )
            ).scalars().all()
        )

        manifest_items = []
        files: dict[str, bytes] = {}
        for item in items:
            entry = {"id": str(item.id)}
            for field in ITEM_FIELDS:
                value = getattr(item, field, None)
                entry[field] = _iso(value) if isinstance(value, datetime) else value
            attachments = []
            for att in item.attachments:
                if att.is_deleted:
                    continue
                try:
                    payload = self.storage.open_path(att.storage_key).read_bytes()
                except Exception:  # noqa: BLE001 - skip unreadable files
                    continue
                safe_path = f"attachments/{att.id.hex}.bin"
                files[safe_path] = payload
                attachments.append({
                    "id": str(att.id),
                    "display_name": att.display_name,
                    "original_filename": att.original_filename,
                    "mime_type": att.mime_type,
                    "file_extension": att.file_extension,
                    "size_bytes": att.size_bytes,
                    "sha256_checksum": att.sha256_checksum,
                    "purpose": att.purpose.value,
                    "created_at": _iso(att.created_at),
                    "file": safe_path,
                })
            entry["attachments"] = attachments
            manifest_items.append(entry)

        manifest = {
            "format": FORMAT,
            "version": VERSION,
            "exported_at": _iso(datetime.now(UTC)),
            "user": {
                "timezone": user.timezone,
                "language": user.language,
                "planning_mode": user.planning_mode,
                "working_hours_start": user.working_hours_start,
                "working_hours_end": user.working_hours_end,
                "buffer_minutes": user.buffer_minutes,
                "notification_prefs": user.notification_prefs,
                "dashboard_config": user.dashboard_config,
                "deadline_settings": user.deadline_settings,
                "dismissed_warnings": user.dismissed_warnings,
                "focus_settings": user.focus_settings,
                "ui_preferences": user.ui_preferences,
            },
            "items": manifest_items,
            "reminders": [
                {"id": str(r.id), "item_id": str(r.item_id),
                 **{k: _iso(getattr(r, k)) if isinstance(getattr(r, k), datetime) else getattr(r, k)
                    for k in REMINDER_FIELDS}}
                for r in reminders
            ],
            "focus_sessions": [
                {"id": str(s.id), "item_id": str(s.item_id) if s.item_id else None,
                 **{k: _iso(getattr(s, k)) if isinstance(getattr(s, k), datetime) else getattr(s, k)
                    for k in FOCUS_FIELDS}}
                for s in focus
            ],
        }

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            for path, payload in files.items():
                archive.writestr(path, payload)
        content = buffer.getvalue()
        if len(content) > self.settings.max_backup_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    "Backup would exceed the maximum archive size of "
                    f"{self.settings.MAX_BACKUP_SIZE_MB} MB. Remove attachments and retry."
                ),
            )

        storage_key, checksum = self.storage.save_bytes(user.id, content)
        backup = Backup(
            user_id=user.id,
            storage_key=storage_key,
            size_bytes=len(content),
            sha256_checksum=checksum,
            details={
                "items": len(manifest_items),
                "attachments": len(files),
                "reminders": len(reminders),
                "focus_sessions": len(focus),
            },
        )
        self.db.add(backup)
        await self.db.commit()
        await self.db.refresh(backup)
        return self._to_response(backup, user.id)

    def _to_response(self, backup: Backup, user_id: UUID) -> BackupResponse:
        token = create_file_access_token(
            backup.id,
            user_id,
            self.settings.FILE_TOKEN_SECRET,
            self.settings.FILE_TOKEN_TTL_SECONDS,
        )
        return BackupResponse(
            id=backup.id,
            created_at=backup.created_at,
            size_bytes=backup.size_bytes,
            sha256_checksum=backup.sha256_checksum,
            details=backup.details or {},
            download_url=f"{self.settings.API_V1_PREFIX}/backup/{backup.id}/download?token={token}",
        )

    async def list_backups(self, user: User) -> list[BackupResponse]:
        rows = (
            await self.db.execute(
                select(Backup).where(Backup.user_id == user.id).order_by(Backup.created_at.desc())
            )
        ).scalars().all()
        return [self._to_response(b, user.id) for b in rows]

    async def get_owned_backup(self, user: User, backup_id: UUID) -> Backup:
        backup = (
            await self.db.execute(
                select(Backup).where(Backup.id == backup_id, Backup.user_id == user.id)
            )
        ).scalar_one_or_none()
        if backup is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup not found.")
        return backup

    async def delete_backup(self, user: User, backup_id: UUID) -> None:
        backup = await self.get_owned_backup(user, backup_id)
        self.storage.delete(backup.storage_key)
        await self.db.delete(backup)
        await self.db.commit()

    # ------------------------------------------------------------ restore
    @staticmethod
    def _validate_entry_name(name: str) -> None:
        """Reject traversal, absolute paths, backslashes and unexpected entries."""
        if not name or name.startswith("/") or "\\" in name or ":" in name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Backup archive contains an unsafe path.",
            )
        parts = PurePosixPath(name).parts
        if not parts or any(part in ("", ".", "..") for part in parts):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Backup archive contains an unsafe path.",
            )
        if name == _MANIFEST_NAME:
            return
        if not (
            name.startswith(_ATTACHMENTS_PREFIX)
            and len(parts) == 2
            and parts[1]
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Backup archive contains an unsupported entry.",
            )

    def _parse_archive(self, content: bytes) -> tuple[dict, dict[str, bytes]]:
        if len(content) > self.settings.max_backup_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    "Backup archive exceeds the maximum of "
                    f"{self.settings.MAX_BACKUP_SIZE_MB} MB."
                ),
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                infos = archive.infolist()
                if len(infos) > self.settings.MAX_BACKUP_ENTRIES:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=(
                            "Backup archive contains too many entries "
                            f"(limit {self.settings.MAX_BACKUP_ENTRIES})."
                        ),
                    )

                manifest_info: zipfile.ZipInfo | None = None
                attachment_infos: dict[str, zipfile.ZipInfo] = {}
                seen: set[str] = set()
                total_uncompressed = 0

                for info in infos:
                    name = info.filename
                    if name in seen:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Backup archive contains duplicate entries.",
                        )
                    seen.add(name)
                    self._validate_entry_name(name)
                    if info.is_dir():
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Backup archive contains directory entries.",
                        )
                    if info.flag_bits & 0x1:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Encrypted backup archives are not supported.",
                        )
                    # Symlinks are encoded in the high bits of external_attr.
                    if (info.external_attr >> 16) & 0o170000 == 0o120000:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Backup archive contains a symlink.",
                        )
                    total_uncompressed += info.file_size
                    if total_uncompressed > self.settings.max_backup_uncompressed_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=(
                                "Backup archive expands beyond the maximum of "
                                f"{self.settings.MAX_BACKUP_UNCOMPRESSED_MB} MB."
                            ),
                        )
                    if name == _MANIFEST_NAME:
                        manifest_info = info
                    else:
                        attachment_infos[name] = info

                if manifest_info is None:
                    raise ValueError("manifest.json missing")

                # Guard against decompression bombs even when sizes look small.
                if content:
                    ratio = total_uncompressed / len(content)
                    if ratio > self.settings.MAX_BACKUP_COMPRESSION_RATIO:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Backup archive compression ratio is unsafe.",
                        )
                for info in attachment_infos.values():
                    if (
                        info.compress_size > 0
                        and info.file_size / info.compress_size
                        > self.settings.MAX_BACKUP_COMPRESSION_RATIO
                    ):
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Backup archive compression ratio is unsafe.",
                        )

                manifest = json.loads(archive.read(_MANIFEST_NAME).decode("utf-8"))
                files = {
                    name: archive.read(name) for name in attachment_infos
                }
        except HTTPException:
            raise
        except (
            zipfile.BadZipFile,
            KeyError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid backup archive.",
            ) from exc
        if manifest.get("format") != FORMAT or manifest.get("version") != VERSION:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported backup format or version.",
            )
        return manifest, files

    async def preview_restore(self, user: User, content: bytes) -> RestorePreview:
        manifest, _ = self._parse_archive(content)
        item_ids = [UUID(i["id"]) for i in manifest.get("items", []) if i.get("id")]
        existing = set(
            (await self.db.execute(
                select(CalendarItem.id).where(
                    CalendarItem.user_id == user.id,
                    CalendarItem.id.in_(item_ids) if item_ids else False,
                )
            )).scalars().all()
        )
        warnings: list[str] = []
        if existing:
            warnings.append(
                f"{len(existing)} item(s) already exist and require a conflict strategy."
            )
        return RestorePreview(
            format=FORMAT,
            version=VERSION,
            exported_at=manifest.get("exported_at"),
            items=len(item_ids),
            attachments=sum(len(i.get("attachments", [])) for i in manifest.get("items", [])),
            reminders=len(manifest.get("reminders", [])),
            focus_sessions=len(manifest.get("focus_sessions", [])),
            conflicts=len(existing),
            warnings=warnings,
        )

    async def restore(
        self,
        user: User,
        content: bytes,
        *,
        strategy: str,
        confirm: bool,
    ) -> dict[str, int]:
        if not confirm:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Restore requires explicit confirmation.",
            )
        if strategy not in ("skip", "overwrite"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="strategy must be 'skip' or 'overwrite'.",
            )
        manifest, files = self._parse_archive(content)
        counts = {"items": 0, "attachments": 0, "reminders": 0, "focus_sessions": 0, "skipped": 0}
        id_map: dict[UUID, UUID] = {}

        for entry in manifest.get("items", []):
            original_id = UUID(entry["id"])
            existing = await self.items.get_owned(user.id, original_id)
            if existing and strategy == "skip":
                counts["skipped"] += 1
                continue

            if existing:
                item = existing
                id_map[original_id] = item.id
                for field in ITEM_FIELDS:
                    if field in entry:
                        value = _dt(entry[field]) if field.endswith("_at") else entry[field]
                        if field == "submission_link":
                            value = _safe_link(value)
                        setattr(item, field, value)
            else:
                # A backup restored into a different account needs fresh IDs.
                taken = await self.db.scalar(
                    select(CalendarItem.id).where(CalendarItem.id == original_id)
                )
                new_id = uuid4() if taken else original_id
                item = CalendarItem(
                    id=new_id,
                    user_id=user.id,
                    title=entry.get("title", "Restored item"),
                )
                id_map[original_id] = new_id
                for field in ITEM_FIELDS:
                    if field in entry and field != "title":
                        value = _dt(entry[field]) if field.endswith("_at") else entry[field]
                        if field == "submission_link":
                            value = _safe_link(value)
                        setattr(item, field, value)
                self.db.add(item)
            await self.db.flush()
            counts["items"] += 1

            for att in entry.get("attachments", []):
                source_att_id = UUID(att["id"])
                taken = await self.db.scalar(
                    select(Attachment.id).where(Attachment.id == source_att_id)
                )
                new_att_id = uuid4() if taken else source_att_id
                path = att.get("file", "")
                if not path.startswith("attachments/") or ".." in path or path not in files:
                    continue
                payload = files[path]
                if len(payload) > self.settings.max_file_size_bytes:
                    continue
                expected_checksum = att.get("sha256_checksum")
                if expected_checksum and hashlib.sha256(payload).hexdigest() != expected_checksum:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Backup attachment checksum mismatch.",
                    )
                ext = str(att.get("file_extension", "")).lower().lstrip(".")
                if ext not in self.settings.allowed_extensions_set:
                    continue
                # Trust the verified bytes, never the archive's declared MIME type.
                canonical_mime = validate_file_content(ext, payload)
                storage_key, checksum = self.storage.save_bytes(user.id, payload)
                db_att = Attachment(
                    id=new_att_id,
                    user_id=user.id,
                    item_id=item.id,
                    display_name=str(att.get("display_name", "file"))[:255],
                    original_filename=str(att.get("original_filename", "file"))[:255],
                    mime_type=canonical_mime,
                    file_extension=ext,
                    size_bytes=len(payload),
                    sha256_checksum=checksum,
                    storage_key=storage_key,
                    purpose=att.get("purpose", "reference"),
                )
                self.db.add(db_att)
                counts["attachments"] += 1

        # Reminders and focus sessions are remapped to the restored item IDs.
        for entry in manifest.get("reminders", []):
            reminder_id = UUID(entry["id"])
            if (
                await self.db.scalar(
                    select(Reminder.id).where(Reminder.id == reminder_id)
                )
            ):
                continue
            target_item_id = id_map.get(UUID(entry["item_id"]))
            if target_item_id is None:
                continue
            reminder = Reminder(
                id=reminder_id,
                user_id=user.id,
                item_id=target_item_id,
                remind_at=datetime.now(UTC),
            )
            for field in REMINDER_FIELDS:
                if field in entry:
                    value = _dt(entry[field]) if field.endswith("_at") else entry[field]
                    setattr(reminder, field, value)
            self.db.add(reminder)
            counts["reminders"] += 1

        for entry in manifest.get("focus_sessions", []):
            session_id = UUID(entry["id"])
            if (
                await self.db.scalar(
                    select(FocusSession.id).where(FocusSession.id == session_id)
                )
            ):
                continue
            item_id = entry.get("item_id")
            target_item_id = id_map.get(UUID(item_id)) if item_id else None
            session = FocusSession(
                id=session_id,
                user_id=user.id,
                item_id=target_item_id,
                started_at=datetime.now(UTC),
            )
            for field in FOCUS_FIELDS:
                if field in entry:
                    value = _dt(entry[field]) if field.endswith("_at") else entry[field]
                    setattr(session, field, value)
            self.db.add(session)
            counts["focus_sessions"] += 1

        await self.db.commit()
        return counts


__all__ = ["BackupService", "FORMAT", "VERSION"]
