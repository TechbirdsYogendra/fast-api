import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile, status

from app.core.deps import CurrentUser
from app.core.responses import api_response

router = APIRouter(tags=["images"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
MAX_BYTES = 5 * 1024 * 1024


def image_suffix(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return ".webp"
    return None


@router.post("/images")
async def upload_image(
    request: Request,
    current_user: CurrentUser,
    file: Annotated[UploadFile, File()],
):
    content = await file.read(MAX_BYTES + 1)
    if not content:
        return api_response(status.HTTP_400_BAD_REQUEST, False, "Image file is empty")
    if len(content) > MAX_BYTES:
        return api_response(status.HTTP_400_BAD_REQUEST, False, "Image must be 5 MB or smaller")
    suffix = image_suffix(content)
    if suffix is None:
        return api_response(
            status.HTTP_400_BAD_REQUEST,
            False,
            "Only JPEG, PNG, and WebP images are allowed",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{suffix}"
    (UPLOAD_DIR / filename).write_bytes(content)
    url = f"{str(request.base_url).rstrip('/')}/uploads/{filename}"
    return api_response(status.HTTP_201_CREATED, True, "Image uploaded", {"url": url})
