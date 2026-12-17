from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_and_sanitize_image(
    raw_bytes: bytes,
    *,
    max_dimension: int = 768,
    max_bytes: int = 2 * 1024 * 1024,
) -> tuple[bytes, str]:
    """Validates magic bytes (blocks SVG), strips EXIF/GPS, and resizes preserving aspect ratio."""
    if not raw_bytes:
        raise ValueError("ไม่พบข้อมูลรูปภาพ")
    if len(raw_bytes) > max_bytes:
        raise ValueError("ไฟล์ภาพมีขนาดเกิน 2MB")

    head = raw_bytes[:512].lstrip().lower()
    if head.startswith(b"<svg") or b"<svg" in head:
        raise ValueError("ไม่อนุญาตไฟล์ SVG เพื่อป้องกัน Stored XSS")

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            if (img.format or "").upper() not in ALLOWED_FORMATS:
                raise ValueError("รองรับเฉพาะไฟล์ JPEG, PNG หรือ WebP เท่านั้น")
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            out = BytesIO()
            img.save(out, format="JPEG", quality=82, optimize=True)
            return out.getvalue(), "image/jpeg"
    except UnidentifiedImageError as exc:
        raise ValueError("ไฟล์ที่อัปโหลดไม่ใช่รูปภาพที่ถูกต้อง") from exc
