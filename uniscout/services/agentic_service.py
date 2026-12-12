
"""Evidence-bound single-page research workflow for UniScout AI."""

import json
import re
from pathlib import Path
from datetime import datetime, timezone

from uniscout.core.agentic_db import connect_agentic
from uniscout.llm.nvidia_client import NvidiaClient
from uniscout.browser.obscura_client import ObscuraClient
from uniscout.agents.prompts import (
    EXTRACTION_SYSTEM,
    EXTRACTION_SCHEMA,
    SCALAR_FIELDS,
)
from uniscout.validation.evidence import validate_extraction


class ExtractionFormatError(ValueError):
    """Raised when the model response does not match expected structure."""


class AgenticResearchService:

    def __init__(self, settings):
        self.settings = settings

        llm = settings.get("llm", {})
        browser = settings.get("browser", {})

        self.model = NvidiaClient(
            llm.get("base_url"),
            llm.get("model"),
            int(llm.get("timeout_seconds", 180)),
            float(llm.get("temperature", 0.1)),
            int(llm.get("max_tokens", 8192)),
        )

        self.browser = ObscuraClient(
            browser.get("cdp_url", "http://127.0.0.1:9222"),
            int(browser.get("timeout_ms", 30000)),
            browser.get(
                "user_agent",
                "UniScoutAIResearchBot/0.3"
            ),
            settings.get("research", {}).get(
                "robots_unreachable_policy", "allow"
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
        """Lenient structure check: coerce and fill rather than reject."""

        for field in SCALAR_FIELDS:
            value = payload.get(field)
            if value is not None and not isinstance(value, str):
                if isinstance(value, (list, tuple)):
                    value = "; ".join(str(v) for v in value)
                payload[field] = str(value)
            payload.setdefault(field, None)

        evidence = payload.get("field_evidence")
        if not isinstance(evidence, list):
            raise ExtractionFormatError(
                "'field_evidence' must be a JSON array."
            )
        clean = []
        for item in evidence:
            if not isinstance(item, dict) or "field_name" not in item:
                continue
            item.setdefault("field_value", "")
            item.setdefault("evidence_quote", "")
            item.setdefault("confidence", 0)
            for key in ("field_name", "field_value", "evidence_quote"):
                if not isinstance(item[key], str):
                    item[key] = str(item[key])
            clean.append(item)
        payload["field_evidence"] = clean

        links = payload.get("related_links")
        payload["related_links"] = (
            [str(x) for x in links if isinstance(x, (str, dict))
             and str(x).startswith("http")]
            if isinstance(links, list) else []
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

            print("\n========== LLM GENERATION DIAGNOSTICS ==========")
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

    def fetch(self, url):
        browser_cfg = self.settings.get("browser", {})
        research_cfg = self.settings.get("research", {})
        return self.browser.fetch_page(
            url,
            max_text_chars=int(browser_cfg.get("max_text_chars", 30000)),
            require_robots=bool(research_cfg.get("require_robots_allowed", True)),
        )

    def extract(self, page, country, instructions):
        """Run LLM extraction on a fetched page and validate it."""
        research_cfg = self.settings.get("research", {})
        links = "\n".join(
            f"- {l['text'] or '(no text)'} -> {l['url']}"
            for l in (page.get("links") or [])[:120]
        )
        prompt = (
            f"Country: {country or 'Unknown'}\n"
            "Target intake: Fall 2027\n"
            f"Source URL: {page['url']}\n"
            f"Page title: {page['title']}\n"
            f"Instructions: {instructions}\n\n"
            "PAGE TEXT:\n"
            f"{page['text']}\n\n"
            "LINKS ON PAGE:\n"
            f"{links}"
        )
        payload, _raw = self._extract_with_retry(prompt)
        checked = validate_extraction(
            payload,
            page["url"],
            float(research_cfg.get("minimum_confidence_for_verified", 0.85)),
            source_text=page["text"],
        )
        return payload, checked

    @staticmethod
    def save_evidence(con, task_id, page, checked, stage="A"):
        for item in checked["field_evidence"]:
            con.execute(
                """
                INSERT INTO research_evidence
                (task_id, source_url, source_title, field_name, field_value,
                 evidence_quote, confidence, verification_status,
                 quote_found, stage)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id, page["url"], page["title"],
                    item["field_name"], item["field_value"],
                    item["evidence_quote"], item["confidence"],
                    item["verification_status"],
                    None if item["quote_found"] is None else int(item["quote_found"]),
                    stage,
                ),
            )
        con.commit()

    def research_page(
        self,
        url,
        country=None,
        instructions="Extract Master's programme details for Fall 2027.",
        task_id=None,
        job_id=None,
    ):
        """Stage A for one URL: fetch, extract, validate, store."""

        con = connect_agentic()
        try:
            if task_id is None:
                cur = con.execute(
                    """
                    INSERT INTO agent_tasks
                    (task_type, target_url, target_country, status,
                     instructions, job_id)
                    VALUES ('programme_page', ?, ?, 'running', ?, ?)
                    """,
                    (url, country, instructions, job_id),
                )
                task_id = cur.lastrowid
                con.commit()

            page = self.fetch(url)
            payload, checked = self.extract(page, country, instructions)
            self.save_evidence(con, task_id, page, checked, "A")

            result = {
                "page": {k: page.get(k) for k in
                         ("url", "title", "status_code", "fetched_via")},
                "extraction": checked["cleaned_payload"],
                "validation": checked,
                "links": page.get("links", []),
            }
            slim = {**result, "links": result["links"][:200]}
            con.execute(
                """
                UPDATE agent_tasks
                SET status = ?, result_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    "completed" if checked["valid"] else "needs_review",
                    json.dumps(slim, ensure_ascii=False),
                    task_id,
                ),
            )
            con.commit()
            return {"task_id": task_id, **result}

        except Exception as exc:
            try:
                con.execute(
                    "UPDATE agent_tasks SET status='failed', error=?, "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (str(exc)[:10000], task_id),
                )
                con.commit()
            except Exception:
                con.rollback()
            raise
        finally:
            con.close()
