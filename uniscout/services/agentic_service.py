
"""Evidence-bound single-page research workflow for UniScout AI."""

import json
import re
from pathlib import Path
from datetime import datetime, timezone

from uniscout.core.agentic_db import connect_agentic
from uniscout.llm.ollama_client import OllamaClient
from uniscout.browser.obscura_client import ObscuraClient
from uniscout.agents.prompts import (
    EXTRACTION_SYSTEM,
    EXTRACTION_SCHEMA,
)
from uniscout.validation.evidence import validate_extraction


class ExtractionFormatError(ValueError):
    """Raised when the model response does not match expected structure."""


class AgenticResearchService:

    def __init__(self, settings):
        self.settings = settings

        llm = settings.get("llm", {})
        browser = settings.get("browser", {})

        self.model = OllamaClient(
            llm.get("base_url", "http://127.0.0.1:11434"),
            llm.get("model", "nemotron"),
            int(llm.get("timeout_seconds", 180)),
            float(llm.get("temperature", 0.1)),
        )

        self.browser = ObscuraClient(
            browser.get("cdp_url", "http://127.0.0.1:9222"),
            int(browser.get("timeout_ms", 30000)),
            browser.get(
                "user_agent",
                "UniScoutAIResearchBot/0.3"
            ),
        )

    @staticmethod
    def _parse_json(raw):
        """Parse JSON without silently modifying its contents."""

        if not isinstance(raw, str) or not raw.strip():
            raise ExtractionFormatError(
                "The model returned an empty response."
            )

        content = raw.strip()

        # Remove only surrounding Markdown code fences.
        content = re.sub(
            r"^\s*```(?:json)?\s*",
            "",
            content,
            flags=re.IGNORECASE
        )

        content = re.sub(
            r"\s*```\s*$",
            "",
            content
        )

        try:
            payload = json.loads(content)

        except json.JSONDecodeError as exc:
            raise ExtractionFormatError(
                f"Invalid JSON at line {exc.lineno}, "
                f"column {exc.colno}: {exc.msg}"
            ) from exc

        if not isinstance(payload, dict):
            raise ExtractionFormatError(
                "The model response must be a JSON object."
            )

        return payload

    @staticmethod
    def _check_structure(payload):
        """Check the extraction structure before evidence validation."""

        required_fields = [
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
            "field_evidence",
        ]

        missing = [
            field for field in required_fields
            if field not in payload
        ]

        if missing:
            raise ExtractionFormatError(
                "Missing required JSON fields: "
                + ", ".join(missing)
            )

        scalar_fields = [
            field for field in required_fields
            if field != "field_evidence"
        ]

        for field in scalar_fields:
            value = payload[field]

            if value is not None and not isinstance(value, str):
                raise ExtractionFormatError(
                    f"Field '{field}' must be a string or null."
                )

        evidence = payload["field_evidence"]

        if not isinstance(evidence, list):
            raise ExtractionFormatError(
                "'field_evidence' must be a JSON array."
            )

        evidence_fields = [
            "field_name",
            "field_value",
            "evidence_quote",
            "confidence",
        ]

        for index, item in enumerate(evidence):

            if not isinstance(item, dict):
                raise ExtractionFormatError(
                    f"Evidence entry {index} must be an object."
                )

            missing_evidence = [
                field for field in evidence_fields
                if field not in item
            ]

            if missing_evidence:
                raise ExtractionFormatError(
                    f"Evidence entry {index} is missing: "
                    + ", ".join(missing_evidence)
                )

            for field in [
                "field_name",
                "field_value",
                "evidence_quote"
            ]:
                if not isinstance(item[field], str):
                    raise ExtractionFormatError(
                        f"Evidence entry {index}: "
                        f"'{field}' must be a string."
                    )

            confidence = item["confidence"]

            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not 0 <= confidence <= 1
            ):
                raise ExtractionFormatError(
                    f"Evidence entry {index}: "
                    "confidence must be between 0 and 1."
                )

    @staticmethod
    def _save_debug_response(raw, error, attempt):
        """Save the complete raw model response for diagnosis."""

        project_root = Path(__file__).resolve().parents[2]
        debug_dir = project_root / "data"
        debug_dir.mkdir(parents=True, exist_ok=True)

        debug_file = debug_dir / "debug_last_model_response.txt"

        timestamp = datetime.now(timezone.utc).isoformat()

        diagnostic_content = (
            "UNISCOUT AI MODEL RESPONSE DIAGNOSTIC\n"
            "=====================================\n\n"
            f"Timestamp UTC: {timestamp}\n"
            f"Attempt: {attempt}\n"
            f"Response characters: {len(raw)}\n"
            f"Parsing/validation error: {error}\n\n"
            "COMPLETE RAW MODEL RESPONSE\n"
            "============================\n\n"
            f"{raw}\n"
        )

        try:
            debug_file.write_text(
                diagnostic_content,
                encoding="utf-8"
            )
            return str(debug_file)

        except OSError as exc:
            return f"Could not save diagnostic file: {exc}"

    def _extract_with_retry(self, prompt):
        """Request structured extraction and retry once on format failure."""

        last_error = None
        last_raw = ""
        debug_path = None

        for attempt in range(2):

            current_prompt = prompt

            if attempt == 1:
                current_prompt += """

IMPORTANT: Your previous response failed JSON validation.

Return a corrected and complete JSON object matching the
supplied schema.

Do not include Markdown, comments or explanatory text.
Do not invent missing information.
Preserve only facts supported by the original webpage text.
"""

            raw = self.model.chat(
                EXTRACTION_SYSTEM,
                current_prompt,
                json_mode=False,
                response_schema=EXTRACTION_SCHEMA,
            )

            print("\n========== OLLAMA GENERATION DIAGNOSTICS ==========")
            print("Attempt:", attempt + 1)
            print("Metadata:", self.model.last_metadata)
            print("Response characters:", len(raw))
            print("===================================================\n")

            last_raw = raw

            try:
                payload = self._parse_json(raw)
                self._check_structure(payload)

                return payload, raw

            except ExtractionFormatError as exc:
                last_error = exc

                # Preserve the complete response from each failed attempt.
                debug_path = self._save_debug_response(
                    raw,
                    str(exc),
                    attempt + 1
                )

        raise ExtractionFormatError(
            "Nemotron failed to return valid structured output "
            "after two attempts.\n"
            f"Last error: {last_error}\n"
            f"Last response length: {len(last_raw)} characters.\n"
            f"Complete diagnostic: {debug_path}"
        )

    def research_page(
        self,
        url,
        country=None,
        instructions="Extract Master's programme details for Fall 2027."
    ):

        con = connect_agentic()
        task_id = None

        try:
            cur = con.execute(
                """
                INSERT INTO agent_tasks
                (task_type, target_url, target_country, status, instructions)
                VALUES ('programme_page', ?, ?, 'running', ?)
                """,
                (url, country, instructions)
            )

            task_id = cur.lastrowid
            con.commit()

            browser_cfg = self.settings.get("browser", {})
            research_cfg = self.settings.get("research", {})

            page = self.browser.fetch_page(
                url,
                max_text_chars=int(
                    browser_cfg.get("max_text_chars", 30000)
                ),
                require_robots=bool(
                    research_cfg.get("require_robots_allowed", True)
                ),
            )

            prompt = (
                f"Country: {country or 'Unknown'}\n"
                "Target intake: Fall 2027\n"
                f"Source URL: {page['url']}\n"
                f"Page title: {page['title']}\n"
                f"Instructions: {instructions}\n\n"
                "PAGE TEXT:\n"
                f"{page['text']}"
            )

            payload, raw = self._extract_with_retry(prompt)

            checked = validate_extraction(
                payload,
                page["url"],
                float(
                    research_cfg.get(
                        "minimum_confidence_for_verified",
                        0.85
                    )
                )
            )

            for item in checked["field_evidence"]:

                con.execute(
                    """
                    INSERT INTO research_evidence
                    (
                        task_id,
                        source_url,
                        source_title,
                        field_name,
                        field_value,
                        evidence_quote,
                        confidence,
                        verification_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        page["url"],
                        page["title"],
                        item["field_name"],
                        item["field_value"],
                        item["evidence_quote"],
                        item["confidence"],
                        item["verification_status"],
                    )
                )

            result = {
                "page": {
                    key: page[key]
                    for key in (
                        "url",
                        "title",
                        "status_code"
                    )
                },
                "extraction": payload,
                "validation": checked,
            }

            task_status = (
                "completed" if checked["valid"]
                else "needs_review"
            )

            con.execute(
                """
                UPDATE agent_tasks
                SET status = ?,
                    result_json = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    task_status,
                    json.dumps(result, ensure_ascii=False),
                    task_id
                )
            )

            con.commit()

            return {
                "task_id": task_id,
                **result
            }

        except Exception as exc:

            if task_id is not None:
                try:
                    con.execute(
                        """
                        UPDATE agent_tasks
                        SET status = 'failed',
                            error = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (str(exc)[:10000], task_id)
                    )

                    con.commit()

                except Exception:
                    con.rollback()

            raise

        finally:
            con.close()
