from dataclasses import dataclass
from io import BytesIO
from typing import Dict, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import ValidationError

Image.MAX_IMAGE_PIXELS = 100_000_000

FORMAT_MAP: Dict[str, Tuple[str, str, str]] = {
    "JPEG": ("JPEG", "jpg", "image/jpeg"),
    "PNG": ("PNG", "png", "image/png"),
    "WEBP": ("WEBP", "webp", "image/webp"),
}


@dataclass
class ValidatedImageMetadata:
    image_format: str
    extension: str
    mime_type: str
    width: int
    height: int
    file_size_bytes: int
    thumbnail_bytes: bytes


def _has_valid_magic_bytes(data: bytes) -> bool:
    if len(data) < 12:
        return False
    # JPEG: FF D8 FF
    if data[:3] == b"\xff\xd8\xff":
        return True
    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    # WEBP: RIFF....WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def validate_image_content(data: bytes, max_bytes: int) -> ValidatedImageMetadata:
    if not data:
        raise ValidationError("Uploaded file is empty.", code="empty_file")

    if len(data) > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 1)
        raise ValidationError(
            f"File exceeds maximum allowed size of {max_mb} MB.",
            code="file_too_large",
        )

    if not _has_valid_magic_bytes(data):
        raise ValidationError(
            "Unsupported or invalid image content. Only authentic JPEG, PNG, and WebP images are permitted.",
            code="invalid_image_signature",
        )

    try:
        with Image.open(BytesIO(data)) as img_verify:
            img_verify.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValidationError(
            f"Image file is corrupted or unreadable: {exc}",
            code="corrupt_image",
        ) from exc

    try:
        with Image.open(BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            if fmt not in FORMAT_MAP:
                raise ValidationError(
                    f"Unsupported image format '{fmt or 'UNKNOWN'}'. Supported formats: JPEG, PNG, WebP.",
                    code="unsupported_format",
                )
            canonical_fmt, ext, mime_type = FORMAT_MAP[fmt]
            width, height = img.size
            if width <= 0 or height <= 0 or width > 16384 or height > 16384:
                raise ValidationError(
                    "Image dimensions are out of allowed institutional bounds (1px to 16384px).",
                    code="invalid_dimensions",
                )

            # Create RGB JPEG thumbnail in memory without mutating original bytes
            thumb = ImageOps.exif_transpose(img)
            if thumb.mode not in ("RGB", "L"):
                thumb = thumb.convert("RGB")
            elif thumb.mode == "L":
                thumb = thumb.convert("RGB")
            thumb.thumbnail((480, 480), Image.Resampling.LANCZOS)
            thumb_buf = BytesIO()
            thumb.save(thumb_buf, format="JPEG", quality=85, optimize=True)
            thumbnail_bytes = thumb_buf.getvalue()
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValidationError(
            f"Failed to decode image payload: {exc}",
            code="corrupt_image",
        ) from exc

    return ValidatedImageMetadata(
        image_format=canonical_fmt,
        extension=ext,
        mime_type=mime_type,
        width=width,
        height=height,
        file_size_bytes=len(data),
        thumbnail_bytes=thumbnail_bytes,
    )
