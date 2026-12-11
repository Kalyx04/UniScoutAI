
import streamlit as st

from uniscout.core.config import (
    load_profile,
    load_sources
)

from uniscout.core.database import database_path


def render():
    st.title("Settings")

    profile = load_profile()
    sources = load_sources()

    st.subheader("Academic profile")

    left, right = st.columns(2)

    with left:
        st.write(
            "**Target intake**",
            profile.get("target_intake", "Not configured")
        )

        st.write(
            "**Degree level**",
            profile.get("degree_level", "Not configured")
        )

        st.write(
            "**Undergraduate degree**",
            profile.get("undergraduate_degree", "Not configured")
        )

        st.write(
            "**CGPA**",
            profile.get("cgpa", "Not configured")
        )

        st.write(
            "**GRE**",
            profile.get("gre", "Not configured")
        )

    with right:
        st.write(
            "**Countries**",
            ", ".join(profile.get("countries", []))
            or "Not configured"
        )

        st.write(
            "**Language**",
            profile.get("constraints", {}).get(
                "language", "Not configured"
            )
        )

        st.write(
            "**Applicant location**",
            profile.get("constraints", {}).get(
                "applicant_location", "Not configured"
            )
        )

        st.write(
            "**Annual tuition budget**",
            profile.get("constraints", {}).get(
                "annual_tuition_budget", "Not configured"
            )
        )

    st.write(
        "**Subject areas**",
        ", ".join(profile.get("subject_keywords", []))
    )

    st.subheader("Discovery sources")

    portals = sources.get("discovery_portals", [])

    if portals:
        st.dataframe(
            portals,
            hide_index=True,
            use_container_width=True
        )

    st.subheader("Local database")

    st.code(str(database_path()))

    st.caption(
        "Profile editing from the dashboard will be added after "
        "the settings validation layer is implemented. For now, "
        "edit config/profile.yaml and config/sources.yaml directly."
    )
