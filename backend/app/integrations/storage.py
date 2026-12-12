from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from app.core.config import Settings


class PrivateStorage(Protocol):
    def put_bytes(self, key: str, data: bytes) -> str: ...
    def get_bytes(self, key: str) -> bytes: ...
    def delete(self, key: str) -> bool: ...
    def exists(self, key: str) -> bool: ...


class LocalPrivateStorage:
    """Private filesystem storage (drop-in replacement for S3/Supabase Storage in MVP)."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        clean_key = key.lstrip("/\\")
        target = (self.root_dir / clean_key).resolve()
        if not str(target).startswith(str(self.root_dir)):
            raise ValueError("Invalid storage key path traversal attempt")
        return target

    def put_bytes(self, key: str, data: bytes) -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes:
        target = self._safe_path(key)
        return target.read_bytes()

    def delete(self, key: str) -> bool:
        target = self._safe_path(key)
        if target.exists() and target.is_file():
            os.remove(target)
            return True
        return False

    def exists(self, key: str) -> bool:
        target = self._safe_path(key)
        return target.exists() and target.is_file()


def get_storage(settings: Settings) -> LocalPrivateStorage:
    return LocalPrivateStorage(settings.resolved_storage_path)
