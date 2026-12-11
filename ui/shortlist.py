
import pandas as pd
import streamlit as st

from uniscout.services.dashboard_data import (
    get_shortlist,
    remove_from_shortlist
)


def render():
    st.title("My shortlist")

    st.caption(
        "Keep promising programme pages together "
        "for later review and comparison."
    )

    rows = get_shortlist()

    if not rows:
        st.info(
            "Your shortlist is empty. "
            "Add programme candidates from Programme Discovery."
        )
        return

    frame = pd.DataFrame(rows).rename(
        columns={
            "candidate_id": "Candidate ID",
            "country": "Country",
            "title": "Page title",
            "page_url": "Page URL",
            "university_domain": "Institution domain",
            "relevance_score": "Score",
            "page_type": "Page type",
            "notes": "Notes",
            "created_at": "Added",
            "shortlist_id": "Shortlist ID",
        }
    )

    st.dataframe(
        frame[
            [
                "Candidate ID",
                "Country",
                "Page title",
                "Institution domain",
                "Score",
                "Page type",
                "Page URL",
                "Added",
            ]
        ],
        hide_index=True,
        use_container_width=True
    )

    options = {
        f"{r['title'][:85]} (shortlist ID {r['shortlist_id']})":
            r["shortlist_id"]
        for r in rows
    }

    selected = st.selectbox(
        "Remove an item",
        [""] + list(options.keys())
    )

    if st.button(
        "Remove selected",
        disabled=not selected
    ):
        remove_from_shortlist(options[selected])

        st.success("Removed from shortlist.")
        st.rerun()
