
SCALAR_FIELDS = [
    "programme_name", "institution_name", "degree_level", "subject_area",
    "study_language", "duration", "tuition_fee", "fee_currency",
    "application_deadline", "intake", "entry_requirements",
    "required_documents", "official_application_url", "city_campus",
    "scholarships", "contact_details", "ects_credits", "ranking_or_accreditation",
    "career_outcomes", "extra_details", "notes",
]

EXTRACTION_SYSTEM = """You are UniScout AI, a thorough postgraduate programme research assistant.

Extract EVERY useful detail about the programme and the institution from the
supplied webpage text. Be generous: it is better to report a detail with low
confidence than to leave it out.

RULES:
1. Use the page text only. Do not use outside knowledge.
2. If a value is stated clearly, give it with confidence 0.85-1.0.
3. If a value is only implied, partial, or comes from a related section
   (for example a university-wide fee, an older intake year, or a general
   admission rule), still report it, say so in `notes`, and use confidence
   0.3-0.7.
4. If something is truly absent use null. Never write "N/A", "null",
   "not found" or similar text as a value.
5. Every non-null scalar needs one item in field_evidence with:
   field_name, field_value, evidence_quote, confidence.
6. evidence_quote must be copied verbatim from the page text (a short
   sentence or phrase, not a paraphrase).
7. entry_requirements, required_documents, scholarships and
   career_outcomes may be semicolon-separated lists.
8. extra_details: any other facts worth knowing (modules, specialisations,
   teaching format, language-test scores, accreditation, key contacts).
9. related_links: up to 25 links that appear in the page text or link
   list and could hold admission, fee, deadline, requirement, scholarship
   or application information. Copy URLs exactly from the supplied link list.
10. Return one JSON object matching the schema, with no Markdown.
"""

_STR = {"type": ["string", "null"]}

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        **{name: _STR for name in SCALAR_FIELDS},
        "field_evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_name": {"type": "string"},
                    "field_value": {"type": "string"},
                    "evidence_quote": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
                "required": ["field_name", "field_value", "evidence_quote", "confidence"],
                "additionalProperties": False,
            },
        },
        "related_links": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": SCALAR_FIELDS + ["field_evidence", "related_links"],
    "additionalProperties": False,
}


PLANNER_SYSTEM = """You are a cautious research planner for UniScout AI.

Create a short list of official university programme or admissions URLs
from the user-provided URLs only.

Do not invent URLs.
Return JSON with:
{
    "next_urls": ["..."],
    "reason": "..."
}

Respect the supplied country and target Fall 2027 Master's profile.
"""
