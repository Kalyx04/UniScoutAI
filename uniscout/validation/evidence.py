"""Deterministic checks for model-extracted programme facts."""
from urllib.parse import urlparse


def validate_extraction(payload, source_url, threshold=0.85):
    errors = []
    host = urlparse(source_url).netloc.lower()
    evidence = payload.get("field_evidence") or []
    accepted = []
    for item in evidence:
        field = str(item.get("field_name") or "").strip()
        value = item.get("field_value")
        quote = str(item.get("evidence_quote") or "").strip()
        try:
            confidence = float(item.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0
        if not field or value in (None, ""):
            continue
        if not quote:
            errors.append(f"{field}: missing supporting quotation")
            continue
        if confidence < 0 or confidence > 1:
            errors.append(f"{field}: confidence outside 0..1")
            continue
        accepted.append({
            "field_name": field, "field_value": str(value),
            "evidence_quote": quote, "confidence": confidence,
            "verification_status": "verified" if confidence >= threshold else "needs_review",
        })
    # A source URL is required; official-domain status is deliberately not
    # guessed here. Institution identity needs a separate review workflow.
    if not host:
        errors.append("Source URL has no hostname")
    all_high = bool(accepted) and all(
        item["verification_status"] == "verified" for item in accepted
    )
    return {
        "valid": not errors,
        "source_host": host,
        "field_evidence": accepted,
        "errors": errors,
        "overall_status": "verified" if not errors and all_high else "needs_review",
    }