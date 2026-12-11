"""Optional Streamlit page for agentic research.

This is intentionally a standalone render function. Import and call
render_agentic_research() from the existing dashboard navigation; do not replace
the current app.py or dashboard pages.
"""
import json
from pathlib import Path
import streamlit as st
import yaml
from uniscout.core.agentic_db import connect_agentic
from uniscout.services.agentic_service import AgenticResearchService
from uniscout.llm.ollama_client import OllamaClient


def _settings():
    with open("config/agentic.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def render_agentic_research():
    st.title("UniScout AI · Agentic Research")
    st.caption("Local Nemotron + self-hosted Obscura. Research remains evidence-bound.")

    settings = _settings()
    llm = settings.get("llm", {})
    client = OllamaClient(
        llm.get("base_url", "http://127.0.0.1:11434"),
        llm.get("model", "nemotron"),
        int(llm.get("timeout_seconds", 180)),
    )
    health = client.health()
    c1, c2 = st.columns(2)
    c1.metric("Local Nemotron", "Online" if health.get("ok") else "Offline")
    c2.metric("Configured model", "Available" if health.get("configured_model_available") else "Check model")
    if not health.get("ok"):
        st.warning("Start Ollama locally before running an agent task.")
    elif not health.get("configured_model_available"):
        st.warning("The configured model tag is not installed. Check config/agentic.yaml.")

    st.subheader("Research an official programme page")
    with st.form("agentic_research_form"):
        url = st.text_input("Official programme or admissions URL")
        country = st.selectbox("Country", ["Poland", "Netherlands", "France", "United Kingdom"])
        instructions = st.text_area(
            "Research instructions",
            value="Extract Master's programme details for Fall 2027. Capture fees, duration, "
                  "English-language evidence, eligibility, deadlines and required documents."
        )
        submitted = st.form_submit_button("Run research")
    if submitted:
        if not url.strip().startswith(("https://", "http://")):
            st.error("Enter a complete http:// or https:// URL.")
        else:
            with st.spinner("Obscura is retrieving the page and Nemotron is extracting evidence..."):
                try:
                    result = AgenticResearchService(settings).research_page(
                        url.strip(), country, instructions
                    )
                    st.success(f"Research task #{result['task_id']} completed.")
                    st.json(result["extraction"])
                    st.write("Validation:", result["validation"]["overall_status"])
                    if result["validation"]["errors"]:
                        st.warning(result["validation"]["errors"])
                except Exception as exc:
                    st.error(f"Research failed: {exc}")

    st.divider()
    st.subheader("Recent agent tasks")
    con = connect_agentic()
    tasks = con.execute("""
        SELECT id,task_type,target_country,target_url,status,created_at,error
        FROM agent_tasks ORDER BY id DESC LIMIT 30
    """).fetchall()
    if tasks:
        st.dataframe([dict(row) for row in tasks], use_container_width=True)
        selected = st.number_input("Show evidence for task ID", min_value=1, step=1)
        evidence = con.execute("""
            SELECT field_name,field_value,evidence_quote,confidence,verification_status,
                   source_url,captured_at
            FROM research_evidence WHERE task_id=? ORDER BY id
        """, (int(selected),)).fetchall()
        if evidence:
            st.dataframe([dict(row) for row in evidence], use_container_width=True)
        else:
            st.info("No evidence rows for this task ID.")
    else:
        st.info("No agent tasks yet.")
    con.close()