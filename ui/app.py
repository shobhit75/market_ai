"""Streamlit front end for the lead scraper."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import requests
import streamlit as st

# Streamlit adds the entrypoint directory (ui/) to sys.path. Add the repository
# root as well so the sibling application packages are importable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

API_BASE_URL = os.getenv("API_BASE_URL", "").rstrip("/")
if not API_BASE_URL:
    os.environ.setdefault("LEADS_DB", ".streamlit/leads.db")
    from ingestion.lead import Lead
    from sales_agent.lead_store import get_lead_store, leads_to_csv
    from sales_agent.workflow import run_scrape

st.set_page_config(page_title="Lead Scraper", page_icon="📈", layout="wide")
st.title("Business Lead Scraper")
st.caption(
    "Collects publicly listed business emails, phones and buying signals from company websites "
    "you choose. Respects robots.txt and waits between requests."
)

with st.form("scrape"):
    seeds_text = st.text_area(
        "Company websites (one per line)",
        placeholder="examplecompany.com\nanother-business.in",
        height=140,
    )
    keywords_text = st.text_input(
        "Keywords that mark a good fit (optional, comma separated)",
        placeholder="wholesale, bulk, distributor",
    )
    col1, col2 = st.columns(2)
    with col1:
        max_pages = st.number_input("Pages per site", min_value=1, max_value=10, value=4)
    with col2:
        delay = st.number_input(
            "Seconds between requests", min_value=1.0, max_value=30.0, value=2.0
        )
    submitted = st.form_submit_button("Collect leads", type="primary")


def _rows(leads: list[dict]) -> list[dict]:
    return [
        {
            "Score": lead["score"],
            "Company": lead["name"],
            "Website": lead["url"],
            "Emails": ", ".join(lead["emails"]),
            "Phones": ", ".join(lead["phones"]),
            "Signals": ", ".join(name for name, on in lead["signals"].items() if on),
            "Why": " | ".join(lead["score_reasons"]),
        }
        for lead in leads
    ]


def _csv(leads: list[dict]) -> str:
    if API_BASE_URL:
        response = requests.get(f"{API_BASE_URL}/leads.csv", timeout=30)
        response.raise_for_status()
        return response.text
    return leads_to_csv([Lead.from_dict(item) for item in leads])


if submitted:
    seeds = [line.strip() for line in seeds_text.splitlines() if line.strip()]
    keywords = [word.strip() for word in keywords_text.split(",") if word.strip()]
    if not seeds:
        st.warning("Enter at least one website.")
    else:
        payload = {
            "seeds": seeds,
            "keywords": keywords,
            "max_pages": int(max_pages),
            "delay_seconds": float(delay),
        }
        with st.spinner("Visiting sites politely, this takes a moment..."):
            try:
                if API_BASE_URL:
                    response = requests.post(f"{API_BASE_URL}/scrape", json=payload, timeout=600)
                    response.raise_for_status()
                    result = response.json()
                else:
                    state = run_scrape(
                        seeds=seeds,
                        keywords=keywords,
                        max_pages=payload["max_pages"],
                        delay_seconds=payload["delay_seconds"],
                    )
                    result = {
                        "leads": [lead.to_dict() for lead in state.get("leads", [])],
                        "stored_count": state.get("stored_count", 0),
                        "warnings": state.get("warnings", []),
                    }
            except Exception as exc:
                detail = (
                    exc.response.text
                    if isinstance(exc, requests.HTTPError) and exc.response is not None
                    else str(exc)
                )
                st.error(f"Scrape failed: {detail}")
            else:
                leads = result.get("leads", [])
                st.success(
                    f"Collected {len(leads)} lead(s); stored {result.get('stored_count', 0)}."
                )
                for warning in result.get("warnings", []):
                    st.warning(warning)
                if leads:
                    st.dataframe(_rows(leads), use_container_width=True, hide_index=True)
                    st.download_button(
                        "Download leads (CSV)",
                        data=_csv(leads),
                        file_name="leads.csv",
                        mime="text/csv",
                    )

with st.sidebar:
    st.page_link("pages/1_Accelerated_Intraday.py", label="Accelerated intraday lab", icon="📉")
    st.divider()
    st.subheader("Service status")
    if API_BASE_URL:
        st.caption(f"API: {API_BASE_URL}")
        try:
            status = requests.get(f"{API_BASE_URL}/health", timeout=3).json()
            if status.get("status") == "ok":
                st.success("API and database connected")
            else:
                st.warning(f"API available; database: {status.get('database', 'unknown')}")
        except requests.RequestException:
            st.error("API is not reachable")
    else:
        st.caption("Workflow runs in this Streamlit app")
        try:
            get_lead_store().health()
            st.success(f"{get_lead_store().count()} lead(s) stored")
        except Exception as exc:
            st.error(f"Database not available: {exc}")
    st.divider()
    st.caption(
        "Use responsibly: collect only business contact details, honour opt-outs, and follow "
        "the email and data-protection rules that apply to you."
    )
