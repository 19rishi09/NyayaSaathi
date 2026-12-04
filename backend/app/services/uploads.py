"""Safe handling of proof files (photos and PDFs) that users upload to a case."""
import io
from typing import Optional

from app import config

ALLOWED = {"image/jpeg", "image/png", "image/webp", "application/pdf"}


class UploadProblem(ValueError):
    """The file cannot be accepted (the message is shown to the user)."""


def detect_type(data: bytes) -> Optional[str]:
    """Decides the type from the first bytes of the file, never from the file name or the
    type the browser claims, so a renamed file cannot sneak in."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def clean_image(data: bytes) -> bytes:
    """Re-encodes a photo as a plain JPEG. This drops everything hidden in the original (EXIF,
    GPS location, camera details) and caps the size so the AI call stays fast."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 50_000_000  # refuse "decompression bombs"
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError, SyntaxError):
        raise UploadProblem("This image could not be read. Try another photo.")
    image = ImageOps.exif_transpose(image)  # apply the camera rotation before the tag is dropped
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.split()[-1])
        image = background
    else:
        image = image.convert("RGB")
    side = config.EVIDENCE_MAX_SIDE_PX
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)  # a fresh file: no metadata is copied
    return out.getvalue()


def prepare(data: bytes) -> tuple[bytes, str, str, str]:
    """Returns (bytes to store, mime type, kind, file extension) or raises UploadProblem."""
    mime = detect_type(data)
    if mime is None:
        raise UploadProblem("Only JPEG, PNG, WEBP and PDF files are supported.")
    if mime == "application/pdf":
        return data, mime, "pdf", "pdf"
    return clean_image(data), "image/jpeg", "photo", "jpg"
