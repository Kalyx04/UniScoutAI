
import streamlit as st

from uniscout.services.dashboard_data import get_overview


def render():
    st.title("Discovery manager")

    st.caption(
        "Configure and launch a polite crawl "
        "using the existing UniScout engine."
    )

    data = get_overview()

    st.metric(
        "Recorded crawl runs",
        data["runs"]
    )

    st.warning(
        "For this first dashboard release, crawls are launched "
        "from PowerShell. This avoids freezing the browser while "
        "a long crawl is running. A background job runner with "
        "live progress and logs will be added in a later iteration."
    )

    max_pages = st.number_input(
        "Maximum pages per discovery portal",
        min_value=1,
        max_value=500,
        value=30,
        step=5
    )

    max_universities = st.number_input(
        "Maximum university domains to crawl",
        min_value=1,
        max_value=200,
        value=8,
        step=1
    )

    delay = st.number_input(
        "Delay between page requests (seconds)",
        min_value=1.0,
        max_value=30.0,
        value=2.0,
        step=0.5
    )

    command = (
        f"python -m uniscout.cli crawl "
        f"--max-pages {int(max_pages)} "
        f"--max-universities {int(max_universities)} "
        f"--delay {delay:g}"
    )

    st.code(command, language="powershell")

    st.caption(
        "Run this from the UniScout-AI project folder "
        "with your .venv activated."
    )

    st.info(
        "The current v0.2 crawler still uses the old relevance "
        "scoring. We will connect the improved v0.3 discovery "
        "pipeline after the classifier and scoring modules are in place."
    )
