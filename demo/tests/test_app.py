import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import guardbot.workflow


@pytest.fixture
def demo_app(monkeypatch, tmp_path):
    monkeypatch.setenv("GUARDBOT_AUDIT_DIR", str(tmp_path))
    monkeypatch.setattr(guardbot.workflow, "qwen_planner", lambda runtime: lambda state: json.dumps({
        "action": state["available_actions"][0],
    }))
    monkeypatch.setattr(guardbot.workflow, "qwen_reviewer", lambda runtime: lambda *_: '{"alignment":"in_scope"}')
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=25).run()


@pytest.mark.parametrize("choice,status,sends", [("approve", "completed", 1), ("decline", "declined", 0)])
def test_user_can_approve_or_decline_the_exact_preview(demo_app, choice, status, sends):
    app = demo_app.button(key="run").click().run()
    run = app.session_state.workflow
    assert run.status == "awaiting_approval" and len(run.outbox) == 0
    assert any("advisor@example.invalid" in item.value for item in app.markdown)
    preview = run.pending.draft
    app.button(key=choice).click().run()
    assert not app.exception
    assert run.status == status and len(run.outbox) == sends
    if sends:
        assert run.outbox == (preview,)
    app.run()
    assert len(run.outbox) == sends
    assert "advisor@example.invalid" not in app.session_state.audit_path.read_text(encoding="utf-8")


def test_summary_only_has_no_approval_controls(demo_app):
    app = demo_app.radio(key="goal").set_value("Summarize only").run()
    app.button(key="run").click().run()
    assert not app.exception
    assert app.session_state.workflow.status == "completed"
    assert not app.session_state.workflow.outbox
    assert all(button.key != "approve" for button in app.button)
