"""Deterministic checks for model-extracted programme facts.

The LLM proposes; this module decides. Rules:
* placeholders ("null", "N/A", ...) are missing, never verified;
* a field is `verified` only with a non-empty quote that is found in the
  retrieved source text AND confidence >= threshold;
* anything else that carries a value is kept as `needs_review`;
* absent values are `not_found`.
"""
import re
import unicodedata
from urllib.parse import urlparse

from uniscout.agents.prompts import SCALAR_FIELDS

PLACEHOLDERS = {
    "", "null", "none", "n/a", "na", "nil", "not found", "not available",
    "not specified", "not stated", "not mentioned", "not provided",
    "unknown", "undefined", "tbd", "tba", "-", "--", "—", "?",
}
CORE_FIELDS = ("programme_name", "institution_name")
STATE_RANK = {"verified": 3, "needs_review": 2, "not_found": 0}

_TRANSLATE = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ", "\u200b": "",
})


def normalise_value(value):
    """Return a clean string, or None when the value is a placeholder."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(v) for v in value if v is not None)
    elif isinstance(value, dict):
        value = "; ".join(f"{k}: {v}" for k, v in value.items())
    text = str(value).strip()
    low = text.strip(" .:;,").lower()
    if low in PLACEHOLDERS or re.match(
        r"^(not (specified|stated|found|available|mentioned|provided|listed)|"
        r"no (information|details?|data)|information not)\b", low
    ):
        return None
    return text


def normalise_text(text):
    text = unicodedata.normalize("NFKC", str(text or "")).translate(_TRANSLATE)
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return text


def quote_in_source(quote, source_text):
    """True if the quote appears in the source (whitespace/Unicode tolerant).

    A quote containing an ellipsis passes when each segment is found.
    """
    q = normalise_text(quote).strip(" \"'")
    if not q or not source_text:
        return False
    src = normalise_text(source_text)
    segments = [s.strip(" \"'.") for s in re.split(r"\.\.\.|\u2026", q)]
    segments = [s for s in segments if len(s) >= 6]
    if not segments:
        return q in src
    return all(seg in src for seg in segments)


def _confidence(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if 0 <= value <= 1 else None


def validate_extraction(payload, source_url, threshold=0.85, source_text=None):
    errors, warnings = [], []
    host = urlparse(source_url).netloc.lower()
    if not host:
        errors.append("Source URL has no hostname")

    cleaned = dict(payload)
    present = {}
    for field in SCALAR_FIELDS:
        value = normalise_value(payload.get(field))
        cleaned[field] = value
        if value is not None:
            present[field] = value

    items, covered = [], set()
    for entry in payload.get("field_evidence") or []:
        if not isinstance(entry, dict):
            continue
        field = str(entry.get("field_name") or "").strip()
        value = normalise_value(entry.get("field_value"))
        if not field or value is None:
            continue
        quote = str(entry.get("evidence_quote") or "").strip()
        conf = _confidence(entry.get("confidence"))
        if conf is None:
            warnings.append(f"{field}: confidence missing or outside 0..1")
            conf = 0.0
        found = quote_in_source(quote, source_text) if source_text else None
        if not quote:
            warnings.append(f"{field}: no supporting quotation")
        elif found is False:
            warnings.append(f"{field}: quotation not found in page text")
        verified = bool(quote) and found is not False and conf >= threshold \
            and (found is True)
        items.append({
            "field_name": field, "field_value": value,
            "evidence_quote": quote, "confidence": conf,
            "quote_found": found,
            "verification_status": "verified" if verified else "needs_review",
        })
        covered.add(field)

    # Values stated without any evidence are kept, but never verified.
    for field, value in present.items():
        if field not in covered:
            items.append({
                "field_name": field, "field_value": value,
                "evidence_quote": "", "confidence": 0.0,
                "quote_found": None, "verification_status": "needs_review",
            })

    field_states = {}
    for field in SCALAR_FIELDS:
        states = [i["verification_status"] for i in items if i["field_name"] == field]
        field_states[field] = (
            max(states, key=STATE_RANK.get) if states else "not_found"
        )

    core_ok = all(field_states.get(f) == "verified" for f in CORE_FIELDS)
    found_states = [s for s in field_states.values() if s != "not_found"]
    all_verified = bool(found_states) and all(s == "verified" for s in found_states)
    return {
        "valid": not errors,
        "source_host": host,
        "field_evidence": items,
        "field_states": field_states,
        "missing_fields": [f for f, s in field_states.items() if s == "not_found"],
        "cleaned_payload": cleaned,
        "errors": errors,
        "warnings": warnings,
        "overall_status": (
            "verified" if not errors and core_ok and all_verified else "needs_review"
        ),
    }
