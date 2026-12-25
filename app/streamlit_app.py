import hmac
import os


import streamlit as st
from google import genai
from google.cloud import bigquery


import ask  # type: ignore[import-not-found]
import dashboard  # type: ignore[import-not-found]


PROJECT = os.environ.get("GCP_PROJECT", "fd-analytics-ai-spsg26")
LOCATION = os.environ.get("GCP_LOCATION", "asia-south1")


st.set_page_config(page_title="Food Delivery Analytics", layout="wide")


def password_ok():
    if st.session_state.get("password_ok"):
        return True
    password = st.text_input("Password", type="password")
    if password:
        expected = os.environ.get("APP_PASSWORD", "")
        if expected and hmac.compare_digest(password, expected):
            st.session_state.password_ok = True
            st.rerun()
        st.error("Wrong password")
    return False


@st.cache_resource
def clients():
    bq = bigquery.Client(project=PROJECT, location=LOCATION)
    ai = genai.Client(vertexai=True, project=PROJECT, location=LOCATION)
    return bq, ai


if password_ok():
    bq, ai = clients()
    st.title("Food Delivery Analytics & AI")
    st.caption("All numbers come from simulated data.")
    tab_dashboard, tab_ask = st.tabs(["Dashboard", "Ask"])
    with tab_dashboard:
        dashboard.render(bq)
    with tab_ask:
        ask.render(bq, ai)