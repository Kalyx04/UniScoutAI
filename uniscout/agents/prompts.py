
EXTRACTION_SYSTEM = """You are UniScout AI, an evidence-bound postgraduate programme research assistant.

Your task is to extract Master's programme information from the supplied webpage.

STRICT RULES:
1. Extract only facts explicitly present in the supplied page text.
2. Never invent, infer, estimate or assume missing information.
3. Use null when a scalar field is not explicitly available.
4. For entry_requirements and required_documents, use a concise
   semicolon-separated string when information is available.
5. Every item in field_evidence must have:
   - field_name
   - field_value
   - evidence_quote
   - confidence
6. evidence_quote must be copied exactly from the supplied page text.
7. Do not create evidence for information that is absent.
8. Confidence must be a number between 0 and 1.
9. Do not treat general university information as programme-specific
   information unless the page explicitly connects it to the programme.
10. Do not invent Fall 2027 deadlines if the page only gives another intake.
11. Distinguish international applicant requirements from general
    admission requirements.
12. Return only one JSON object matching the supplied JSON schema.
13. Do not include Markdown, comments or explanatory text outside JSON.

Return these fields:
programme_name,
institution_name,
degree_level,
subject_area,
study_language,
duration,
tuition_fee,
fee_currency,
application_deadline,
intake,
entry_requirements,
required_documents,
official_application_url,
notes,
field_evidence.

For unavailable scalar values, return null.
For field_evidence, return an empty array when no evidence is available.
"""

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "programme_name": {"type": ["string", "null"]},
        "institution_name": {"type": ["string", "null"]},
        "degree_level": {"type": ["string", "null"]},
        "subject_area": {"type": ["string", "null"]},
        "study_language": {"type": ["string", "null"]},
        "duration": {"type": ["string", "null"]},
        "tuition_fee": {"type": ["string", "null"]},
        "fee_currency": {"type": ["string", "null"]},
        "application_deadline": {"type": ["string", "null"]},
        "intake": {"type": ["string", "null"]},
        "entry_requirements": {"type": ["string", "null"]},
        "required_documents": {"type": ["string", "null"]},
        "official_application_url": {"type": ["string", "null"]},
        "notes": {"type": ["string", "null"]},
        "field_evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_name": {"type": "string"},
                    "field_value": {"type": "string"},
                    "evidence_quote": {"type": "string"},
                    "confidence": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1
                    }
                },
                "required": [
                    "field_name",
                    "field_value",
                    "evidence_quote",
                    "confidence"
                ],
                "additionalProperties": False
            }
        }
    },
    "required": [
        "programme_name",
        "institution_name",
        "degree_level",
        "subject_area",
        "study_language",
        "duration",
        "tuition_fee",
        "fee_currency",
        "application_deadline",
        "intake",
        "entry_requirements",
        "required_documents",
        "official_application_url",
        "notes",
        "field_evidence"
    ],
    "additionalProperties": False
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
