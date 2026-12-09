from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from typing import Optional
from ai.classify import classify_civic_image, resolve_department, ALLOWED_CATEGORIES

router = APIRouter(prefix="/api/ai", tags=["AI Classification"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB


class RouteRequest(BaseModel):
    category: str
    location_text: Optional[str] = None


@router.post("/classify")
async def classify_issue_endpoint(
    image: UploadFile = File(...),
    description: Optional[str] = Form(default=None),
    location_text: Optional[str] = Form(default=None),
):
    if image.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {image.content_type}. Use JPEG, PNG, or WebP.",
        )

    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 8 MB limit.")

    result = classify_civic_image(
        image_bytes=image_bytes,
        mime_type=image.content_type,
        user_description=description,
        location_text=location_text,
    )
    return result


@router.post("/route")
async def route_category_endpoint(payload: RouteRequest):
    """Used when a citizen manually edits the AI-suggested category before submitting."""
    if payload.category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category selected.")
    routing = resolve_department(payload.category, payload.location_text)
    return {
        "category": payload.category,
        "department": routing["department"],
    }