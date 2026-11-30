from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from app.core.security import resolve_safe_storage_path


class PrivateFileStorage:
    """
    Private local filesystem storage keyed by opaque UUID paths.
    Never exposes raw paths or serves files directly without server authorization.
    """

    def __init__(self, storage_root: Path) -> None:
        self.root = storage_root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, user_id: UUID, content: bytes) -> tuple[str, str]:
        """Write bytes to a unique storage key and return (storage_key, sha256_hex)."""
        storage_key = f"{user_id}/{uuid4().hex}.bin"
        target = resolve_safe_storage_path(self.root, storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        checksum = hashlib.sha256(content).hexdigest()
        return storage_key, checksum

    def open_path(self, storage_key: str) -> Path:
        """Resolve and verify that an existing private file exists inside storage root."""
        target = resolve_safe_storage_path(self.root, storage_key)
        if not target.is_file():
            raise FileNotFoundError("Stored attachment file not found.")
        return target

    def delete(self, storage_key: str) -> bool:
        """Safely delete a stored file if present. Returns True if removed."""
        target = resolve_safe_storage_path(self.root, storage_key)
        if target.is_file():
            target.unlink()
            return True
        return False
