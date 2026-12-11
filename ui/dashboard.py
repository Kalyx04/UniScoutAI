
import pandas as pd
import streamlit as st

from uniscout.services.dashboard_data import get_overview


def render():
    st.title("Welcome to UniScout AI")

    st.caption(
        "Your workspace for discovering and evaluating "
        "Master's programmes abroad."
    )

    data = get_overview()

    cols = st.columns(4)

    metrics = [
        ("Pages scanned", data["pages"]),
        ("Institution leads", data["universities"]),
        ("Programme candidates", data["programmes"]),
        ("Shortlisted", data["shortlisted"]),
    ]

    for col, (label, value) in zip(cols, metrics):
        col.metric(label, f"{value:,}")

    st.subheader("Discovery by country")

    if data["countries"]:
        frame = pd.DataFrame(data["countries"]).rename(
            columns={
                "country": "Country",
                "total": "Institution leads"
            }
        )

        left, right = st.columns([1, 1.5])

        with left:
            st.dataframe(
                frame,
                hide_index=True,
                use_container_width=True
            )

        with right:
            st.bar_chart(
                frame.set_index("Country"),
                height=230
            )

    else:
        st.info(
            "No university records yet. "
            "Run a discovery crawl to populate the workspace."
        )

    st.subheader("Recent discovery runs")

    if data["recent_runs"]:
        runs = pd.DataFrame(data["recent_runs"]).rename(
            columns={
                "id": "Run",
                "started_at": "Started",
                "finished_at": "Finished",
                "portals_attempted": "Portals",
                "pages_saved": "Pages saved",
                "universities_discovered": "Institution links found",
                "universities_crawled": "Domains crawled",
                "candidates_found": "Candidates",
            }
        )

        st.dataframe(
            runs,
            hide_index=True,
            use_container_width=True
        )

    else:
        st.info("No crawl history found yet.")

    st.caption(
        "Counts reflect records currently stored in your local "
        "SQLite database. They are not counts of verified universities "
        "or confirmed Master's programmes."
    )
