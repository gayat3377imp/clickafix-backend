import os
from typing import Literal, Optional
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

ALLOWED_CATEGORIES = (
    "Garbage & Waste Management",
    "Roads & Public Infrastructure",
    "Water Supply & Drainage",
    "Electricity",
    "Other",
)

ALLOWED_SEVERITIES = ("high", "medium", "low")

CATEGORY_TO_DEPARTMENT = {
    "Garbage & Waste Management": "Municipal Corporation (Sanitation Wing)",
    "Roads & Public Infrastructure": "Municipal Corporation / PWD (Roads & Electrical Wing)",
    "Water Supply & Drainage": "Water Supply & Sewerage Board",
    "Electricity": "Electricity Distribution Company (Discom)",
    "Other": "Municipal Corporation (General Grievance Cell)",
}


class GeminiVisionOutput(BaseModel):
    category: Literal[
        "Garbage & Waste Management",
        "Roads & Public Infrastructure",
        "Water Supply & Drainage",
        "Electricity",
        "Other",
    ] = Field(description="Best matching civic issue category from the allowed list.")
    severity: Literal["high", "medium", "low"] = Field(
        description=(
            "high = immediate safety hazard (exposed live wires, open manhole, major road collapse, "
            "flooding/sewage overflow); medium = significant public inconvenience needing prompt repair; "
            "low = minor wear or non-urgent maintenance."
        )
    )
    short_description: str = Field(
        description="One concise factual sentence describing what is visible in the photo."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0 based on image clarity and visual certainty.",
    )


def resolve_department(category: str, location_text: Optional[str] = None) -> dict:
    """
    Deterministic mapping from validated category (+ optional configured area hint) to department.
    Never guesses unconfigured jurisdictions.
    """
    normalized_category = category if category in CATEGORY_TO_DEPARTMENT else "Other"
    department = CATEGORY_TO_DEPARTMENT[normalized_category]

    return {
        "department": department,
        "routing_basis": "category_default",
        "location_note": location_text.strip() if location_text else None,
    }


SYSTEM_PROMPT = """
You are an AI civic-issue classifier for Indian urban and semi-urban areas (ClickAFix).
Analyze the uploaded photo and classify it strictly into ONE of these five categories:
1. "Garbage & Waste Management": overflowing garbage bins, uncollected trash piles, illegal waste dumping/burning, unclean public toilets, dead animals on roads.
2. "Roads & Public Infrastructure": potholes, broken roads, damaged footpaths, missing manhole covers, broken streetlights, illegal speed breakers, damaged park equipment.
3. "Water Supply & Drainage": broken water pipes, water leakage, sewage overflow, blocked drains, stagnant water / waterlogging.
4. "Electricity": exposed or hanging electrical wires, sparking/faulty transformers, fallen electric poles, street power outages.
5. "Other": unclear/blurry images, non-civic subjects, or civic issues outside the four categories above.

Rules:
- If the image is too blurry, dark, or does not clearly show a civic issue, select "Other" and set confidence below 0.5.
- Assess severity strictly by public safety risk:
  - "high": exposed live wires, open/missing manhole covers, deep road cave-ins, major water main bursts, heavy sewage/waterlogging.
  - "medium": standard potholes, overflowing garbage bins, broken streetlights, blocked drains without severe flooding.
  - "low": minor cracks, small litter accumulation, faded markings, minor park wear.
- Write a neutral, factual 1-sentence short_description without inventing details not visible in the image.
""".strip()


def classify_civic_image(
    image_bytes: bytes,
    mime_type: str,
    user_description: Optional[str] = None,
    location_text: Optional[str] = None,
) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        routing = resolve_department("Other", location_text)
        return {
            "category": "Other",
            "severity": "medium",
            "short_description": user_description or "Manual category selection required.",
            "confidence": 0.0,
            "department": routing["department"],
            "fallback_used": True,
            "fallback_reason": "GEMINI_API_KEY is not configured on the server.",
        }

    try:
        client = genai.Client(api_key=api_key)

        prompt_parts = [
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            "Classify this civic issue image according to the instructions.",
        ]
        if user_description and user_description.strip():
            prompt_parts.append(f"Citizen note for context: {user_description.strip()}")

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt_parts,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_json_schema=GeminiVisionOutput.model_json_schema(),
                temperature=0.1,
            ),
        )

        parsed = GeminiVisionOutput.model_validate_json(response.text)
        category = parsed.category if parsed.category in ALLOWED_CATEGORIES else "Other"
        severity = parsed.severity if parsed.severity in ALLOWED_SEVERITIES else "medium"
        routing = resolve_department(category, location_text)

        return {
            "category": category,
            "severity": severity,
            "short_description": parsed.short_description.strip(),
            "confidence": round(float(parsed.confidence), 3),
            "department": routing["department"],
            "fallback_used": False,
            "fallback_reason": None,
        }

    except Exception as exc:
        routing = resolve_department("Other", location_text)
        return {
            "category": "Other",
            "severity": "medium",
            "short_description": (user_description or "").strip(),
            "confidence": 0.0,
            "department": routing["department"],
            "fallback_used": True,
            "fallback_reason": f"AI service unavailable: {type(exc).__name__}",
        }