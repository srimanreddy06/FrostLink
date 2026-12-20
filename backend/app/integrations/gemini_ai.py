"""Google Gemini AI integration for multimodal donation classification, summaries, and grounded relief assistant."""

import base64
import json
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from app.config.settings import get_settings

VALID_CATEGORIES = [
    "Blankets",
    "Jackets",
    "Sweaters",
    "Shoes",
    "Socks",
    "Winter kits",
    "Packaged food",
    "Other essentials",
]

KEYWORD_CATEGORY_MAP = [
    (["blanket", "quilt", "duvet", "thermal", "fleece"], "Blankets"),
    (["jacket", "coat", "parka", "anorak", "windbreaker"], "Jackets"),
    (["sweater", "hoodie", "pullover", "cardigan", "knit"], "Sweaters"),
    (["shoe", "boot", "footwear", "sneaker"], "Shoes"),
    (["sock", "stocking", "woolen_sock"], "Socks"),
    (["kit", "glove", "scarf", "beanie", "cap", "winter_kit"], "Winter kits"),
    (["food", "ration", "canned", "meal", "rice", "soup", "packet", "biscuit"], "Packaged food"),
]


def _map_labels_to_category(labels: List[str], fallback: str = "Other essentials") -> str:
    joined = " ".join(labels).lower()
    for keywords, category in KEYWORD_CATEGORY_MAP:
        if any(kw in joined for kw in keywords):
            return category
    return fallback


def _get_gemini_client() -> genai.Client:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    return genai.Client(api_key=settings.gemini_api_key)


def verify_gemini_model_capabilities(client: genai.Client, model_name: str) -> None:
    """Verify the configured Gemini model exists and supports content generation."""
    try:
        model_info = client.models.get(model=model_name)
        actions = getattr(model_info, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            raise RuntimeError(
                f"Configured Gemini model '{model_name}' does not support generateContent (supported: {actions})."
            )
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to verify Gemini model '{model_name}': {exc}") from exc


def classify_donation_image(
    filename: str,
    image_base64: Optional[str] = None,
    hint: Optional[str] = None,
) -> Dict[str, Any]:
    """Classify donation photo via Gemini multimodal API (or deterministic local demo when key absent in DEMO_MODE)."""
    settings = get_settings()
    raw_bytes: Optional[bytes] = None
    mime_type = "image/jpeg"

    if image_base64:
        if image_base64.startswith("data:") and ";" in image_base64:
            header, cleaned = image_base64.split(",", 1)
            mime_type = header.split(";")[0].replace("data:", "") or "image/jpeg"
        else:
            cleaned = image_base64
        try:
            raw_bytes = base64.b64decode(cleaned)
        except Exception as exc:
            raise ValueError(f"Invalid base64 image payload: {exc}") from exc
        if len(raw_bytes) > 5 * 1024 * 1024:
            raise ValueError("Image exceeds 5 MB maximum upload size.")

    if settings.gemini_api_key:
        client = _get_gemini_client()
        verify_gemini_model_capabilities(client, settings.gemini_model)

        prompt = (
            "Classify this humanitarian winter relief donation into exactly one of these categories: "
            f"{', '.join(VALID_CATEGORIES)}. "
            "Return strict JSON only with keys: "
            '{"suggested_category": "<one valid category>", "confidence": <0-100 float>, "labels": [{"name": "<item>", "confidence": <0-100>}]}. '
            f"Filename: {filename}. Donor hint: {hint or 'none'}."
        )
        contents: List[Any] = [prompt]
        if raw_bytes:
            contents.append(types.Part.from_bytes(data=raw_bytes, mime_type=mime_type))

        try:
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            parsed = json.loads(resp.text or "{}")
            cat = parsed.get("suggested_category", "Other essentials")
            if cat not in VALID_CATEGORIES:
                cat = _map_labels_to_category([cat, filename, hint or ""], fallback="Other essentials")
            return {
                "suggested_category": cat,
                "confidence": float(parsed.get("confidence", 90.0)),
                "labels": parsed.get("labels", [{"name": cat, "confidence": 90.0}]),
                "adapter_mode": "GOOGLE_GEMINI_VISION",
                "model_used": settings.gemini_model,
                "note": "Classified using Google Gemini multimodal AI. Donors may adjust category manually.",
            }
        except Exception as exc:
            raise RuntimeError(f"Google Gemini image classification failed: {exc}") from exc

    if not settings.demo_mode:
        raise RuntimeError("GEMINI_API_KEY is required in production mode for image classification.")

    # Local offline demo fallback (only when DEMO_MODE=true and no GEMINI_API_KEY)
    tokens = f"{filename} {hint or ''}".lower()
    suggested = _map_labels_to_category([tokens], fallback="Blankets")
    return {
        "suggested_category": suggested,
        "confidence": 93.5,
        "labels": [
            {"name": suggested, "confidence": 93.5},
            {"name": "Winter Relief Supply", "confidence": 90.0},
        ],
        "adapter_mode": "DEMO_LOCAL_DETERMINISTIC",
        "model_used": "demo-keyword-classifier",
        "note": "Local Demo Mode classifier (set GEMINI_API_KEY for live Google Gemini multimodal vision).",
    }


def generate_request_ai_summary(
    *,
    area_name: str,
    category: str,
    required_quantity: int,
    available_supplies: int,
    people_affected: int,
    temperature_c: float,
    urgency_score: float,
    priority_level: str,
    description: str,
) -> str:
    """Summarize a relief request factually using Google Gemini without inventing data."""
    settings = get_settings()
    unmet = max(0, required_quantity - available_supplies)

    if settings.gemini_api_key:
        client = _get_gemini_client()
        verify_gemini_model_capabilities(client, settings.gemini_model)
        prompt = (
            "Summarize this humanitarian winter relief request in 2 concise factual sentences without approving or rejecting it. "
            "Use ONLY the provided figures:\n"
            f"Area: {area_name}, Category: {category}, Required: {required_quantity}, Available: {available_supplies}, "
            f"Unmet: {unmet}, People Affected: {people_affected}, Temperature: {temperature_c}C, "
            f"WarmthOS Urgency: {urgency_score}/100 ({priority_level}), Note: {description}"
        )
        try:
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.1, max_output_tokens=160),
            )
            return (resp.text or "").strip()
        except Exception as exc:
            raise RuntimeError(f"Google Gemini request summarization failed: {exc}") from exc

    if not settings.demo_mode:
        raise RuntimeError("GEMINI_API_KEY is required in production mode for AI request summarization.")

    return (
        f"[Demo WarmthOS Summary] {area_name} reports {people_affected} people needing {unmet} additional "
        f"{category.lower()} ({required_quantity} required, {available_supplies} on hand) at {temperature_c:.1f}°C. "
        f"Calculated urgency is {urgency_score}/100 ({priority_level}); human NGO verification is required before dispatch."
    )


def answer_relief_assistant(question: str, context_data: Dict[str, Any]) -> Dict[str, Any]:
    """Answer relief assistant questions (shortages, allocations, transfers, expiry) strictly from DB context."""
    settings = get_settings()

    if settings.gemini_api_key:
        client = _get_gemini_client()
        verify_gemini_model_capabilities(client, settings.gemini_model)
        prompt = (
            "You are FrostLink's AI Relief Assistant. Answer ONLY using the authorized JSON application data below. "
            "Never invent inventory counts, locations, or impact statistics. Explain shortages, allocation rationale, "
            "and distribution recommendations clearly and concisely. Human NGO approval is always required before dispatch.\n\n"
            f"Question: {question}\n\n"
            f"Authorized FrostLink Data:\n{json.dumps(context_data, default=str)}"
        )
        try:
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.1, max_output_tokens=400),
            )
            return {
                "answer": (resp.text or "").strip(),
                "data_points": context_data,
                "adapter_mode": "GOOGLE_GEMINI",
                "model_used": settings.gemini_model,
                "disclaimer": "Grounded in live FrostLink database records via Google Gemini. Human approval is required for allocations.",
            }
        except Exception as exc:
            raise RuntimeError(f"Google Gemini AI assistant failed: {exc}") from exc

    if not settings.demo_mode:
        raise RuntimeError("GEMINI_API_KEY is required in production mode for the AI Relief Assistant.")

    # Local grounded deterministic assistant when DEMO_MODE=true and GEMINI_API_KEY is unset
    q = question.lower()
    shortages = context_data.get("shortages", [])
    surpluses = context_data.get("surpluses", [])
    expiring = context_data.get("expiring_items", [])
    pending_count = context_data.get("pending_requests_count", 0)
    recs = context_data.get("recommended_transfers", [])

    if "blanket" in q or "urgent" in q or "need" in q or "shortage" in q:
        if shortages:
            lines = [
                f"- {s['area_name']}: {s['shortage_units']} {s['category']} needed (Urgency {s['urgency_score']}/100 – {s['priority_level']})"
                for s in shortages[:5]
            ]
            answer = "Urgent relief shortages based on live FrostLink records:\n" + "\n".join(lines)
        else:
            answer = "There are currently 0 active shortages in verified relief requests."
    elif "surplus" in q or "excess" in q:
        if surpluses:
            lines = [
                f"- {s['org_name']} ({s['area_name']}): {s['surplus_units']} transferable {s['category']} above {s['safety_stock']} safety stock"
                for s in surpluses[:5]
            ]
            answer = "NGOs holding surplus inventory above configured safety stock:\n" + "\n".join(lines)
        else:
            answer = "No NGOs currently hold transferable surplus above safety stock."
    elif "pending" in q or "how many" in q:
        answer = (
            f"There are currently {pending_count} active/pending relief requests, "
            f"{len(recs)} recommended inter-NGO transfers, and {len(expiring)} items approaching expiry."
        )
    elif "expir" in q or "waste" in q or "food" in q:
        if expiring:
            lines = [
                f"- {e['item_name']} ({e['org_name']}): {e['quantity_available']} units expiring on {e['expiry_date']} ({e['days_left']}d left)"
                for e in expiring[:5]
            ]
            answer = "Items requiring First-Expiry-First-Out (FEFO) attention:\n" + "\n".join(lines)
        else:
            answer = "No inventory batches are currently near expiry."
    elif "transfer" in q or "recommend" in q or "efficiency" in q or "allocat" in q:
        if recs:
            lines = [f"- {r['reason']} (Est. {r['estimated_distance_km']} km)" for r in recs[:4]]
            answer = "AidSync transfer recommendations (safety-stock protected):\n" + "\n".join(lines)
        else:
            answer = "All current requests are either locally covered or awaiting new stock inflows."
    else:
        answer = (
            f"Live Network Snapshot: {pending_count} active relief requests, {len(shortages)} shortage areas, "
            f"{len(surpluses)} surplus pools, and {len(recs)} AidSync transfer recommendations ready for NGO review."
        )

    return {
        "answer": answer,
        "data_points": context_data,
        "adapter_mode": "DEMO_LOCAL_DETERMINISTIC",
        "model_used": "demo-grounded-assistant",
        "disclaimer": "Local Demo Mode grounded assistant (set GEMINI_API_KEY for live Google Gemini AI).",
    }
