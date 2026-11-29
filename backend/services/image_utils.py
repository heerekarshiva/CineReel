"""Validation and normalisation of user-supplied images."""
import io

from PIL import Image, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_DIMENSION = 1024
MAX_PIXELS = 40_000_000


class InvalidInputError(ValueError):
    """Input is empty, unsupported or malicious. Must NOT count as a search."""


def prepare_image(data: bytes, max_bytes: int) -> bytes:
    """Verify real image content (not just the extension), strip metadata,
    downscale, and re-encode as JPEG. Re-encoding removes any trailing payloads."""
    if not data:
        raise InvalidInputError("Empty file.")
    if len(data) > max_bytes:
        raise InvalidInputError("Image is too large.")
    try:
        probe = Image.open(io.BytesIO(data))
        if probe.format not in ALLOWED_FORMATS:
            raise InvalidInputError("Unsupported image type. Use JPEG, PNG or WEBP.")
        if probe.width * probe.height > MAX_PIXELS:
            raise InvalidInputError("Image dimensions are too large.")
        probe.verify()
        img = Image.open(io.BytesIO(data))  # verify() invalidates the handle
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise InvalidInputError("File is not a valid image.")
    img.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()
