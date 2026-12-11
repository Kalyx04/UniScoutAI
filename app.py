
"""UniScout AI local browser dashboard."""

import streamlit as st

from uniscout.core.database import (
    ensure_v03_schema,
    database_path
)

from ui import (
    dashboard,
    universities,
    programmes,
    shortlist,
    crawl_manager,
    settings
)


st.set_page_config(
    page_title="UniScout AI",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)


st.markdown("""
<style>
.block-container {
    padding-top: 1.7rem;
    padding-bottom: 2.5rem;
    max-width: 1500px;
}

[data-testid="stMetric"] {
    background: var(--secondary-background-color);
    padding: 16px 18px;
    border-radius: 12px;
    border: 1px solid rgba(128,128,128,.15);
}

[data-testid="stSidebar"] {
    border-right: 1px solid rgba(128,128,128,.18);
}

[data-testid="stDataFrame"] {
    border: 1px solid rgba(128,128,128,.18);
    border-radius: 10px;
    overflow: hidden;
}

.stButton button {
    border-radius: 9px;
}
</style>
""", unsafe_allow_html=True)


st.sidebar.title("🎓 UniScout AI")
st.sidebar.caption("Master's discovery workspace")

page = st.sidebar.radio(
    "Workspace",
    [
        "Overview",
        "Universities",
        "Programmes",
        "My Shortlist",
        "Discovery Manager",
        "Settings"
    ],
    label_visibility="collapsed"
)

st.sidebar.divider()
st.sidebar.caption(
    "Local mode · Data stays in your project database"
)


try:
    startup_connection = ensure_v03_schema()
    startup_connection.close()

except Exception as exc:
    st.error(
        "UniScout could not open or upgrade its database."
    )

    st.code(str(exc))

    st.info(
        "From PowerShell, activate the project virtual environment "
        "and run: python -m uniscout.cli init"
    )

    st.stop()


st.caption(f"Database: {database_path()}")


if page == "Overview":
    dashboard.render()

elif page == "Universities":
    universities.render()

elif page == "Programmes":
    programmes.render()

elif page == "My Shortlist":
    shortlist.render()

elif page == "Discovery Manager":
    crawl_manager.render()

elif page == "Settings":
    settings.render()
