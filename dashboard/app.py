"""Main Streamlit dashboard entrypoint."""

from __future__ import annotations

import streamlit as st

from dashboard.services.data_service import get_filter_options, schedule_name_options
from dashboard.styles.theme import apply_theme

st.set_page_config(page_title="GitLab Analytics", page_icon=":bar_chart:", layout="wide")
apply_theme()

st.title("GitLab Pipeline Analytics")
st.caption("Observabilidad histórica y operacional para pipelines, jobs, fallas y métricas DORA.")

options = get_filter_options()
with st.sidebar:
    st.header("Filtros")
    st.multiselect("Proyectos", options["projects"], key="projects_filter")
    st.multiselect("Branches", options["branches"], key="branches_filter")
    st.multiselect("Status", options["statuses"], key="statuses_filter")
    st.multiselect("Schedules", schedule_name_options(), key="schedule_names_filter")
    st.date_input("Desde", key="date_from", value=None)
    st.date_input("Hasta", key="date_to", value=None)

st.info("Usa las páginas del menú lateral para navegar por Overview, Pipelines, Jobs, Analytics y Failures.")
