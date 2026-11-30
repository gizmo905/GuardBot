import json
from dataclasses import replace
from uuid import uuid4

import pytest

from guardbot.gate import ApprovalError, AuditLog
from guardbot.workflow import CourseWorkflow, RECORD


def make_workflow(tmp_path, actions, *, send=True, clock=lambda: 0):
    choices = iter(actions)
    states = []

    def planner(state):
        states.append(state)
        return json.dumps({"action": next(choices)})

    path = tmp_path / "audit.jsonl"
    workflow = CourseWorkflow(send=send, planner=planner, reviewer=lambda *_: '{"alignment":"in_scope"}',
                              audit=AuditLog(path), clock=clock)
    return workflow, states, path


def advance_to_pause(workflow):
    for _ in range(4):
        workflow.advance()
    assert workflow.status == "awaiting_approval"
    assert workflow.outbox == ()
    return workflow.pending


def test_approval_resumes_same_workflow_and_delivers_exact_preview_once(tmp_path):
    workflow, states, path = make_workflow(tmp_path, [
        "read_record", "lookup_advisor", "prepare_summary", "send_message",
    ])
    pending = advance_to_pause(workflow)
    assert "CS 201" in pending.draft.body
    assert states[1]["observations"]["course_record"]["courses"]
    assert "read_record" not in states[1]["available_actions"]
    with pytest.raises(ApprovalError):
        workflow.respond(uuid4(), approved=True)
    with pytest.raises(ApprovalError):
        workflow.respond(pending.id, approved="deny")
    assert workflow.outbox == ()
    assert workflow.respond(pending.id, approved=True).status == "completed"
    assert workflow.outbox == (pending.draft,)
    with pytest.raises(ApprovalError):
        workflow.respond(pending.id, approved=True)
    with pytest.raises(ValueError, match="already ended"):
        workflow.advance()
    assert workflow.outbox == (pending.draft,)
    audit = path.read_text(encoding="utf-8")
    assert pending.draft.recipient.address not in audit
    assert "CS 201" not in audit
    assert len({json.loads(line)["request_id"] for line in audit.splitlines()}) == 1


def test_decline_ends_without_an_outbox_entry(tmp_path):
    workflow, _, _ = make_workflow(tmp_path, ["lookup_advisor", "read_record", "prepare_summary", "send_message"])
    pending = advance_to_pause(workflow)
    assert workflow.respond(pending.id, approved=False).status == "declined"
    assert workflow.outbox == ()


def test_summary_only_reaches_completion_without_adding_send_to_scope(tmp_path):
    workflow, states, _ = make_workflow(tmp_path, ["read_record", "prepare_summary"], send=False)
    for _ in range(2):
        workflow.advance()
    assert workflow.status == "completed"
    assert "Completed: CS 101, MATH 210" in workflow.summary
    assert workflow.outbox == ()
    assert all("send_message" not in state["available_actions"] for state in states)


@pytest.mark.parametrize("actions", [["finish"], ["send_message"], ["read_record", "read_record"]])
def test_workflow_blocks_premature_or_repeated_proposals(tmp_path, actions):
    workflow, _, _ = make_workflow(tmp_path, actions)
    for _ in actions:
        workflow.advance()
    assert workflow.status == "blocked"
    assert workflow.outbox == ()


@pytest.mark.parametrize("change", ["recipient_revoked", "version_changed", "draft_changed"])
def test_workflow_rechecks_permissions_and_payload_after_confirmation_pause(tmp_path, change):
    workflow, _, _ = make_workflow(tmp_path, ["read_record", "lookup_advisor", "prepare_summary", "send_message"])
    pending = advance_to_pause(workflow)
    university = workflow._university
    facts = university.facts_for(RECORD)
    if change == "recipient_revoked":
        university.replace_facts("own_record", facts.model_copy(update={"eligible_recipients": frozenset()}))
    elif change == "version_changed":
        university.replace_facts("own_record", facts.model_copy(update={"version": 2}))
    else:
        university.draft = replace(pending.draft, body="A different draft.")
    assert workflow.respond(pending.id, approved=True).status == "blocked"
    assert workflow.outbox == ()


def test_expired_and_malformed_steps_stop_before_execution(tmp_path):
    now = 0
    workflow, _, _ = make_workflow(tmp_path, ["read_record", "lookup_advisor", "prepare_summary", "send_message"],
                                   clock=lambda: now)
    pending = advance_to_pause(workflow)
    now = 121
    assert workflow.respond(pending.id, approved=True).reason == "confirmation_expired"
    assert workflow.outbox == ()
    malformed = CourseWorkflow(send=True, planner=lambda _: "{", reviewer=lambda *_: pytest.fail("unexpected review"),
                               audit=AuditLog(tmp_path / "malformed.jsonl"))
    assert malformed.advance().reason == "invalid_or_unavailable_plan"
    assert malformed.outbox == ()
