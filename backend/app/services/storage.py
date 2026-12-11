from pathlib import Path
from typing import Tuple

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.core.security import sha256_hex


class LocalFilesystemStorage:
    def __init__(self, root: Path | None = None):
        self.root = (root or get_settings().storage_path).resolve()
        for sub in ("originals", "thumbnails", "processed"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def resolve_key(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if self.root not in candidate.parents:
            raise ValidationError("Invalid storage path.", code="invalid_storage_key")
        return candidate

    def save_original(self, image_id: str, ext: str, data: bytes) -> Tuple[str, str]:
        key = f"originals/{image_id}.{ext}"
        target = self.resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Never overwrite an existing original evidence file
        if target.exists():
            raise ValidationError("Original evidence file already exists.", code="immutable_evidence")
        target.write_bytes(data)
        return key, sha256_hex(data)

    def save_thumbnail(self, image_id: str, data: bytes) -> str:
        key = f"thumbnails/{image_id}.jpg"
        target = self.resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def save_processed(self, job_id: str, data: bytes, ext: str = "png") -> Tuple[str, str]:
        key = f"processed/{job_id}.{ext}"
        target = self.resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key, sha256_hex(data)

    def read_bytes(self, storage_key: str) -> bytes:
        target = self.resolve_key(storage_key)
        return target.read_bytes()

    def exists(self, storage_key: str) -> bool:
        try:
            return self.resolve_key(storage_key).is_file()
        except ValidationError:
            return False

    def delete_file(self, storage_key: str | None) -> None:
        if not storage_key:
            return
        try:
            target = self.resolve_key(storage_key)
            if target.is_file():
                target.unlink()
        except OSError:
            pass
