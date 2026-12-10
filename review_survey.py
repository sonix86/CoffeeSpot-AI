"""Collect original, consented café feedback for the local CoffeeSpot AI pilot."""

import csv
import os
from pathlib import Path
import sqlite3

import streamlit as st

from src.review_intake import DEFAULT_DB, DEFAULT_ROSTER, MAX_REVIEW_CHARS, load_pilot_cafes, submit_review, withdraw_review
from src.review_survey_text import COPY, LANGUAGES


def ask_for_feedback(copy, cafes, database, roster):
    branches = {cafe["cafe_id"]: f"{cafe['name']} · {cafe['address']}" for cafe in cafes}

    def language_label(key):
        return copy[key] if key in ("mixed", "other") else LANGUAGES[key]

    with st.form("original-review", clear_on_submit=False):
        cafe_id = st.selectbox(copy["branch"], list(branches), index=None, format_func=branches.__getitem__,
                               placeholder=copy["branch_placeholder"], key="survey-branch")
        language = st.selectbox(copy["language"], list(LANGUAGES), index=None, format_func=language_label,
                                placeholder=copy["language_placeholder"], key="survey-language")
        visit_month = st.text_input(copy["month"], placeholder="YYYY-MM", max_chars=7, key="survey-month")
        review = st.text_area(copy["review"], help=copy["help"], height=150, max_chars=MAX_REVIEW_CHARS, key="survey-review")
        eligibility = st.checkbox(copy["eligibility"], key="survey-eligibility")
        consent = st.checkbox(copy["consent"], key="survey-consent")
        submitted = st.form_submit_button(copy["submit"], type="primary", width="stretch", disabled=not branches)
    if submitted:
        if not (cafe_id and language and review.strip() and eligibility and consent):
            st.error(copy["invalid"])
            return
        try:
            code = submit_review(
                cafe_id=cafe_id, review_text=review, language=language, visit_month=visit_month or None,
                consent=consent, adult=eligibility, firsthand=eligibility, within_six_months=eligibility,
                db_path=database, roster_path=roster,
            )
        except (csv.Error, ValueError):
            st.error(copy["invalid"])
        except (OSError, sqlite3.Error):
            st.error(copy["offline"])
        else:
            st.session_state["review-receipt"] = code
            st.rerun()


def offer_withdrawal(copy, database):
    with st.expander(copy["withdraw_heading"]):
        with st.form("withdraw-review", clear_on_submit=True):
            code = st.text_input(copy["withdraw_code"], type="password", max_chars=100, key="survey-withdraw-code")
            requested = st.form_submit_button(copy["withdraw_button"])
        if requested:
            try:
                withdrawn = withdraw_review(code.strip(), db_path=database)
            except ValueError:
                withdrawn = False
            except (OSError, sqlite3.Error):
                st.error(copy["offline"])
                return
            if withdrawn:
                if code.strip() == st.session_state.get("review-receipt"):
                    st.session_state["review-receipt"] = None
                st.success(copy["withdraw_ok"])
            else:
                st.warning(copy["withdraw_missing"])


def hide_receipt():
    st.session_state.pop("review-receipt", None)


def main():
    st.set_page_config(page_title="CoffeeSpot AI Research Survey", layout="centered")
    locale = st.selectbox("Til / Язык / Language", list(COPY), index=1, key="survey-interface-language")
    copy = COPY[locale]
    database = Path(os.environ.get("COFFEESPOT_INTAKE_DB", DEFAULT_DB))
    roster = Path(os.environ.get("COFFEESPOT_PILOT_ROSTER", DEFAULT_ROSTER))

    st.title(copy["title"])
    st.write(copy["lead"])
    st.write(copy["purpose"])
    st.caption(copy["privacy"])

    offer_withdrawal(copy, database)
    if receipt := st.session_state.get("review-receipt"):
        st.success(copy["submitted"])
        st.code(receipt, language=None)
        st.button(copy["finish"], on_click=hide_receipt)
        return
    try:
        cafes = load_pilot_cafes(roster)
    except (csv.Error, OSError, ValueError):
        cafes = []
    if cafes:
        ask_for_feedback(copy, cafes, database, roster)
    else:
        st.info(copy["unavailable"])


if __name__ == "__main__":
    main()
