
import pandas as pd
import streamlit as st

from uniscout.services.dashboard_data import get_universities


def render():
    st.title("Universities and institutions")

    st.caption(
        "Review discovered institution leads. "
        "A discovered lead is not automatically a verified university."
    )

    rows = get_universities()

    countries = ["All"] + sorted({
        r["country"] for r in rows if r.get("country")
    })

    types = ["All"] + sorted({
        r.get("institution_type") or "UNKNOWN"
        for r in rows
    })

    statuses = ["All"] + sorted({
        r.get("verification_status") or "UNVERIFIED"
        for r in rows
    })

    c1, c2, c3 = st.columns(3)

    country = c1.selectbox("Country", countries)

    institution_type = c2.selectbox(
        "Institution type", types
    )

    verification = c3.selectbox(
        "Verification", statuses
    )

    search = st.text_input(
        "Search institution or domain",
        placeholder="e.g. Delft, Warsaw, .edu"
    )

    filtered = get_universities(
        country,
        institution_type,
        verification,
        search
    )

    st.caption(
        f"Showing {len(filtered):,} institution records"
    )

    if not filtered:
        st.warning("No institutions match these filters.")
        return

    frame = pd.DataFrame(filtered).rename(
        columns={
            "id": "ID",
            "country": "Country",
            "name": "Institution",
            "homepage": "Official homepage candidate",
            "domain": "Domain",
            "institution_type": "Classification",
            "classification_confidence": "Confidence",
            "verification_status": "Verification",
            "review_status": "Review status",
            "discovered_from": "Found via",
            "discovery_anchor": "Link text",
        }
    )

    columns = [
        "ID",
        "Country",
        "Institution",
        "Domain",
        "Classification",
        "Confidence",
        "Verification",
        "Review status",
        "Official homepage candidate",
    ]

    st.dataframe(
        frame[columns],
        hide_index=True,
        use_container_width=True,
        column_config={
            "Confidence": st.column_config.NumberColumn(
                format="%.2f"
            )
        }
    )

    with st.expander("Discovery provenance"):
        st.dataframe(
            frame[["Institution", "Found via", "Link text"]],
            hide_index=True,
            use_container_width=True
        )
