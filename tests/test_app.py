"""Clicks through the five steps with the sample songs, as a workshop would."""

from streamlit.testing.v1 import AppTest


def _button(at, text):
    return next(b for b in at.button if text in b.label)


def test_five_step_flow_with_sample_songs():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    assert not at.exception
    _button(at, "Try it with sample songs").click().run()
    at.checkbox(key="consent_box").check().run()
    _button(at, "Next: copyright").click().run()
    _button(at, "Next: royalty").click().run()
    at.radio(key="q_mlc_member").set_value("no").run()
    _button(at, "Next: your plan").click().run()
    at.selectbox[0].set_value(100_000).run()          # pick a stream count: the dollar range and note appear
    assert not at.exception
    assert any("158.6 million" in m.value for m in at.markdown)
    at.checkbox(key="done_mlc-join").check().run()
    _button(at, "Back to the checks").click().run()
    assert at.radio(key="q_mlc_member").value == "no"   # answers survive going back
    _button(at, "Next: your plan").click().run()
    assert at.checkbox(key="done_mlc-join").value is True
    _button(at, "Next: report").click().run()
    assert not at.exception and at.session_state.step == 4


def test_next_release_features_in_the_app():
    """Home society, records that don't agree, money ranking and the plan order, with the sample songs."""
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    _button(at, "Try it with sample songs").click().run()
    at.checkbox(key="consent_box").check().run()
    _button(at, "Next: copyright").click().run()
    _button(at, "Next: royalty").click().run()
    assert not at.exception
    at.radio(key="q_home_1").set_value("no").run()          # Monsoon Over Marine Drive, first released in India
    assert any("IPRS" in m.value for m in at.markdown)
    at.text_area(key="cc_sv_0").input("Sam Riviera 50\nJo Park 60").run()   # Lakeside Lights: Sam Rivera; Jo Park
    assert any("Riviera" in w.value for w in at.warning) and any("110%" in w.value for w in at.warning)
    at.radio(key="q_mlc_member").set_value("no").run()
    _button(at, "Next: your plan").click().run()
    assert not at.exception
    keys = [c.key for c in at.checkbox]
    assert "done_home-iprs-register" in keys and "done_records-songview" in keys
    at.selectbox[0].set_value(100_000).run()
    at.radio(key="plan_order").set_value("Most money at stake first").run()
    assert not at.exception
    _button(at, "Next: report").click().run()
    assert not at.exception


def test_footer_on_every_step_and_the_terms_page():
    from rights_coach.brand import FOOTER, terms_sections
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    assert any(FOOTER in c.value for c in at.caption)
    _button(at, "Try it with sample songs").click().run()
    at.checkbox(key="consent_box").check().run()
    _button(at, "Next: copyright").click().run()
    assert any(FOOTER in c.value for c in at.caption)          # still there on step 2
    at.button(key="terms_open").click().run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    for heading, _ in terms_sections():
        assert f"**{heading}.**" in text
    assert "isn't affiliated with or endorsed by the MLC" in text and "18 and over" in text
    assert any(FOOTER in c.value for c in at.caption)
    at.button(key="terms_close").click().run()
    assert at.session_state.step == 1 and not at.exception      # back where they were


def test_reports_say_not_affiliated():
    from rights_coach.health import HealthReport
    from rights_coach.report import render_handout, render_report
    for html in (render_report(HealthReport([], [])), render_handout()):
        assert "isn't affiliated with or endorsed by" in html


def test_step2_says_what_is_automatic_and_warns_on_blank_writer():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    at.text_input[1].input("Smells Like Teen Spirit")      # song title (inside the form); writers left blank
    next(b for b in at.button if "Add song" in b.label).click().run()
    assert any("No writers entered" in w.value for w in at.warning)
    at.checkbox(key="consent_box").check().run()
    _button(at, "Next: copyright").click().run()
    assert not at.exception
    assert any("only this Copyright Office check" in i.value for i in at.info)
    assert any("no writer entered" in e.label for e in at.expander)
    assert any("No writer was entered" in w.value for w in at.warning)


def test_checking_for_someone_else_needs_their_permission():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    _button(at, "Try it with sample songs").click().run()
    at.checkbox(key="consent_box").check().run()
    at.checkbox(key="for_someone_box").check().run()
    assert _button(at, "Next: copyright").disabled
    at.checkbox(key="permission_box").check().run()
    assert not _button(at, "Next: copyright").disabled and not at.exception


def test_bulk_list_prompt_asks_for_the_template_columns_only():
    from rights_coach.brand import BULK_LIST_PROMPT, BULK_LIST_TIPS
    assert "title,writers,year,country" in BULK_LIST_PROMPT and "Don't guess" in BULK_LIST_PROMPT
    assert "bank details" in BULK_LIST_PROMPT and "200 songs" in BULK_LIST_TIPS
    assert "$" not in BULK_LIST_PROMPT + BULK_LIST_TIPS


def test_terms_are_agreed_before_any_check():
    from rights_coach.brand import CONSENT_LABEL
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    _button(at, "Try it with sample songs").click().run()
    assert "agree to the Terms" in at.checkbox(key="consent_box").label and "18 or over" in CONSENT_LABEL
    assert _button(at, "Next: copyright").disabled
    assert any(e.label == "Read the Terms" for e in at.expander)
    assert not at.checkbox(key="resume_consent_box").value      # loading a checklist needs its own yes


def test_ai_written_text_is_labeled(monkeypatch):
    import rights_coach.coach as coach
    from rights_coach.brand import AI_LABEL
    for mode, shown in (("ai", True), ("template", False)):
        monkeypatch.setattr(coach, "explain",
                            lambda reports, *a, _m=mode, **k: {**coach.explain_offline(reports), "mode": _m})
        at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
        _button(at, "Try it with sample songs").click().run()
        at.checkbox(key="consent_box").check().run()
        _button(at, "Next: copyright").click().run()
        assert not at.exception
        assert any(AI_LABEL in c.value for c in at.caption) is shown


def test_privacy_note_and_terms_say_the_same_thing():
    from pathlib import Path
    from rights_coach.brand import CONTACT_EMAIL, OPERATOR, TERMS_UPDATED, terms_sections
    note = (Path(__file__).resolve().parent.parent / "PRIVACY.md").read_text(encoding="utf-8")
    terms = " ".join(t for _, t in terms_sections())
    assert f"Last updated {TERMS_UPDATED}" in note
    for fact in (CONTACT_EMAIL, OPERATOR, "Anthropic", "hosting provider's servers", "countries"):
        assert fact in note and fact in terms
