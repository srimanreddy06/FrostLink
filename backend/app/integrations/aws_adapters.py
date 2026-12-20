"""AWS service adapters (Rekognition, Bedrock, S3, SNS) with explicit DEMO_MODE mock implementations."""

import base64
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config.logging_config import logger
from app.config.settings import get_settings

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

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


def classify_donation_image(
    filename: str,
    image_base64: Optional[str] = None,
    hint: Optional[str] = None,
) -> Dict[str, Any]:
    """Classify donation photo via Amazon Rekognition (AWS mode) or deterministic demo adapter."""
    settings = get_settings()
    raw_bytes: Optional[bytes] = None
    if image_base64:
        cleaned = image_base64.split(",", 1)[-1]
        try:
            raw_bytes = base64.b64decode(cleaned)
        except Exception as exc:
            raise ValueError(f"Invalid base64 image payload: {exc}") from exc
        if len(raw_bytes) > MAX_IMAGE_BYTES:
            raise ValueError("Image exceeds 5 MB maximum upload size.")

    if not settings.demo_mode:
        if not raw_bytes:
            raise ValueError("Image bytes are required for Amazon Rekognition classification in AWS mode.")
        try:
            client = boto3.client("rekognition", region_name=settings.aws_region)
            resp = client.detect_labels(Image={"Bytes": raw_bytes}, MaxLabels=8, MinConfidence=65.0)
            labels = [{"name": lbl["Name"], "confidence": round(lbl["Confidence"], 1)} for lbl in resp.get("Labels", [])]
            label_names = [lbl["name"] for lbl in labels]
            suggested = _map_labels_to_category(label_names)
            top_conf = labels[0]["confidence"] if labels else 70.0
            return {
                "suggested_category": suggested,
                "confidence": top_conf,
                "labels": labels,
                "adapter_mode": "AWS_REKOGNITION",
                "note": "Classified using Amazon Rekognition DetectLabels. Donors may override manually.",
            }
        except (BotoCoreError, ClientError) as exc:
            raise RuntimeError(f"Amazon Rekognition request failed: {exc}") from exc

    # DEMO_MODE=true clearly labeled mock adapter
    tokens = f"{filename} {hint or ''}".lower()
    suggested = _map_labels_to_category([tokens], fallback="Blankets")
    demo_labels = [
        {"name": suggested.rstrip("s") if suggested.endswith("s") else suggested, "confidence": 94.2},
        {"name": "Winter Relief Item", "confidence": 91.5},
        {"name": "Clothing & Textiles" if suggested != "Packaged food" else "Packaged Ration", "confidence": 88.0},
    ]
    return {
        "suggested_category": suggested,
        "confidence": 94.2,
        "labels": demo_labels,
        "adapter_mode": "DEMO_MOCK_REKOGNITION",
        "note": "Demo Mode mock adapter simulating Amazon Rekognition. Verify or adjust category manually.",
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
    """Summarize relief request via Amazon Bedrock (AWS mode) or grounded demo template."""
    settings = get_settings()
    unmet = max(0, required_quantity - available_supplies)
    prompt = (
        f"Summarize this humanitarian winter relief request in 2 concise, factual sentences without approving or rejecting it. "
        f"Area: {area_name}. Category: {category}. Needed: {required_quantity}, Available: {available_supplies}, Unmet: {unmet}. "
        f"People affected: {people_affected}. Current temp: {temperature_c}°C. WarmthOS score: {urgency_score} ({priority_level}). "
        f"Field note: {description}"
    )

    if not settings.demo_mode:
        try:
            bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)
            resp = bedrock.converse(
                modelId=settings.bedrock_model_id,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 180, "temperature": 0.2},
            )
            return resp["output"]["message"]["content"][0]["text"].strip()
        except (BotoCoreError, ClientError, KeyError, IndexError) as exc:
            raise RuntimeError(f"Amazon Bedrock summary failed: {exc}") from exc

    return (
        f"[Demo WarmthOS Summary] {area_name} reports {people_affected} people needing {unmet} additional "
        f"{category.lower()} ({required_quantity} required, {available_supplies} on hand) at {temperature_c:.1f}°C. "
        f"Calculated urgency is {urgency_score}/100 ({priority_level}); human NGO verification is required before dispatch."
    )


def answer_relief_assistant(question: str, context_data: Dict[str, Any]) -> Dict[str, Any]:
    """Answer operator questions grounded strictly in live FrostLink database metrics."""
    settings = get_settings()

    if not settings.demo_mode:
        try:
            bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)
            system_text = (
                "You are FrostLink's AI Relief Assistant. Answer ONLY using the JSON application data provided. "
                "Never invent inventory counts, locations, or impact statistics. Be concise and actionable."
            )
            user_text = f"Question: {question}\n\nAuthorized FrostLink Data:\n{json.dumps(context_data, default=str)}"
            resp = bedrock.converse(
                modelId=settings.bedrock_model_id,
                system=[{"text": system_text}],
                messages=[{"role": "user", "content": [{"text": user_text}]}],
                inferenceConfig={"maxTokens": 350, "temperature": 0.1},
            )
            answer_text = resp["output"]["message"]["content"][0]["text"].strip()
            return {
                "answer": answer_text,
                "data_points": context_data,
                "adapter_mode": "AWS_BEDROCK",
                "disclaimer": "Grounded in live FrostLink records. Human approval is required for allocations.",
            }
        except (BotoCoreError, ClientError, KeyError, IndexError) as exc:
            raise RuntimeError(f"Amazon Bedrock assistant failed: {exc}") from exc

    # DEMO_MODE=true grounded deterministic response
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
    elif "transfer" in q or "recommend" in q or "efficiency" in q:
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
        "adapter_mode": "DEMO_MOCK_BEDROCK",
        "disclaimer": "Demo Mode grounded assistant (simulating Amazon Bedrock). All figures reflect live database records.",
    }


def save_uploaded_evidence(filename: str, content_bytes: bytes, folder: str = "evidence") -> str:
    """Safely validate and store uploaded images locally (Demo) or in S3 (AWS mode)."""
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.")
    if len(content_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Uploaded file exceeds 5 MB limit.")

    safe_name = f"{folder}_{uuid.uuid4().hex[:12]}{ext}"

    if not settings.demo_mode:
        try:
            s3 = boto3.client("s3", region_name=settings.aws_region)
            bucket = settings.s3_evidence_bucket if folder == "evidence" else settings.s3_donation_bucket
            key = f"{folder}/{safe_name}"
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=content_bytes,
                ServerSideEncryption="AES256",
            )
            return f"s3://{bucket}/{key}"
        except (BotoCoreError, ClientError) as exc:
            raise RuntimeError(f"Amazon S3 upload failed: {exc}") from exc

    upload_dir = Path(settings.local_upload_dir) / folder
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / safe_name
    target.write_bytes(content_bytes)
    return f"/uploads/{folder}/{safe_name}"


def publish_sns_alert(subject: str, message: str) -> None:
    """Publish operational alert to Amazon SNS in AWS mode, or log cleanly in Demo mode."""
    settings = get_settings()
    if not settings.demo_mode and settings.sns_alert_topic_arn:
        try:
            sns = boto3.client("sns", region_name=settings.aws_region)
            sns.publish(TopicArn=settings.sns_alert_topic_arn, Subject=subject[:100], Message=message)
        except (BotoCoreError, ClientError) as exc:
            logger.error("SNS publish failed: %s", exc)
            raise RuntimeError(f"Amazon SNS publish failed: {exc}") from exc
    else:
        logger.info("[DEMO SNS ALERT] %s | %s", subject, message)
