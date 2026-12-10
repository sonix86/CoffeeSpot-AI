from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.review_intake import intake_stats


APP = Path(__file__).resolve().parents[1] / "review_survey.py"


def test_participant_form_requires_consent_and_allows_withdrawal(tmp_path, monkeypatch):
    database = tmp_path / "test-intake.sqlite3"
    roster = tmp_path / "test-cafes.csv"
    roster.write_text(
        "cafe_id,name,address,latitude,longitude,verification_url\n"
        "node/1,Temporary test branch,Test address,41.29,69.25,https://example.org/\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("COFFEESPOT_INTAKE_DB", str(database))
    monkeypatch.setenv("COFFEESPOT_PILOT_ROSTER", str(roster))
    app = AppTest.from_file(APP, default_timeout=20).run()
    assert not app.exception
    app.selectbox(key="survey-interface-language").set_value("English").run()
    app.selectbox(key="survey-branch").set_value("node/1")
    app.selectbox(key="survey-language").set_value("en")
    app.text_area(key="survey-review").set_value("Temporary text for the consent and withdrawal test.")
    app.checkbox(key="survey-eligibility").check()
    next(button for button in app.button if button.label == "Submit feedback").click().run()
    assert app.error
    assert intake_stats(db_path=database)["active_submissions"] == 0

    app.checkbox(key="survey-consent").check()
    next(button for button in app.button if button.label == "Submit feedback").click().run()
    assert not app.exception
    assert intake_stats(db_path=database)["active_submissions"] == 1
    receipt = app.session_state["review-receipt"]
    assert receipt

    app.text_input(key="survey-withdraw-code").set_value(receipt)
    next(button for button in app.button if button.label == "Withdraw response").click().run()
    assert not app.exception
    assert intake_stats(db_path=database)["active_submissions"] == 0
    assert any(item.value == "Your response was withdrawn from the collection." for item in app.success)
    assert not app.code


def test_survey_displays_uzbek_consent_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("COFFEESPOT_INTAKE_DB", str(tmp_path / "test-intake.sqlite3"))
    monkeypatch.setenv("COFFEESPOT_PILOT_ROSTER", str(tmp_path / "missing-cafes.csv"))
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.selectbox(key="survey-interface-language").set_value("O‘zbekcha").run()
    assert not app.exception
    assert app.title[0].value == "Toshkent qahvaxonalari haqida so‘rovnoma"
