
import pandas as pd
import streamlit as st

from uniscout.services.dashboard_data import (
    get_programmes,
    add_to_shortlist
)


def render():
    st.title("Programme discovery")

    st.caption(
        "Explore candidate pages found by UniScout. "
        "Candidate pages still need verification."
    )

    rows = get_programmes()

    countries = ["All"] + sorted({
        r["country"] for r in rows if r.get("country")
    })

    page_types = ["All"] + sorted({
        r.get("page_type") or "UNKNOWN"
        for r in rows
    })

    c1, c2, c3 = st.columns([1, 1, 1])

    country = c1.selectbox("Country", countries)

    min_score = c2.slider(
        "Minimum relevance score",
        0, 18, 0
    )

    page_type = c3.selectbox(
        "Page type",
        page_types
    )

    search = st.text_input(
        "Search programme, university or URL",
        placeholder="e.g. Artificial Intelligence"
    )

    filtered = get_programmes(
        country,
        min_score,
        search,
        page_type
    )

    st.caption(
        f"Showing {len(filtered):,} candidate pages"
    )

    if not filtered:
        st.info(
            "No programme candidates match these filters yet."
        )
        return

    frame = pd.DataFrame(filtered).rename(
        columns={
            "id": "ID",
            "country": "Country",
            "title": "Page title",
            "page_url": "Programme / page URL",
            "university_domain": "Institution domain",
            "relevance_score": "Score",
            "decision": "Filter decision",
            "review_status": "Review status",
            "page_type": "Page type",
            "matched_terms": "Matched terms",
            "score_evidence": "Score evidence",
        }
    )

    display_columns = [
        "ID",
        "Country",
        "Page title",
        "Institution domain",
        "Score",
        "Page type",
        "Filter decision",
        "Review status",
        "Programme / page URL",
    ]

    st.dataframe(
        frame[display_columns],
        hide_index=True,
        use_container_width=True
    )

    st.subheader("Add candidates to your shortlist")

    options = {
        f"[{r['country']}] {r['title'][:90]} (ID {r['id']})":
            r["id"]
        for r in filtered
    }

    selected_labels = st.multiselect(
        "Select candidate pages",
        list(options.keys())
    )

    if st.button(
        "Add selected to shortlist",
        type="primary",
        disabled=not selected_labels
    ):
        for label in selected_labels:
            add_to_shortlist(options[label])

        st.success(
            f"Added {len(selected_labels)} candidate(s) to your shortlist."
        )

    with st.expander("How relevance scores work"):
        st.write(
            "The current v0.2 score is a keyword heuristic. "
            "It is not an admission probability and can produce "
            "false positives. The v0.3 extraction upgrade will "
            "separate course details, catalogues, admissions pages "
            "and irrelevant pages."
        )
