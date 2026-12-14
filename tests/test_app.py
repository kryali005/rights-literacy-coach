"""Clicks through the five steps with the sample songs, as a workshop would."""

from streamlit.testing.v1 import AppTest


def _button(at, text):
    return next(b for b in at.button if text in b.label)


def test_five_step_flow_with_sample_songs():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    assert not at.exception
    _button(at, "Try it with sample songs").click().run()
    next(c for c in at.checkbox if c.label.startswith("I understand")).check().run()
    _button(at, "Next: copyright").click().run()
    _button(at, "Next: royalty").click().run()
    at.radio(key="q_mlc_member").set_value("no").run()
    _button(at, "Next: your plan").click().run()
    at.checkbox(key="done_mlc-join").check().run()
    _button(at, "Back to the checks").click().run()
    assert at.radio(key="q_mlc_member").value == "no"   # answers survive going back
    _button(at, "Next: your plan").click().run()
    assert at.checkbox(key="done_mlc-join").value is True
    _button(at, "Next: report").click().run()
    assert not at.exception and at.session_state.step == 4
