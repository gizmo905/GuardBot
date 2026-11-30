import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from guardbot.gate import ApprovalError, AuditLog, GuardBot, ModelFailure
from guardbot.models import RequestContext
from guardbot.pilot import cases, evaluate, send_to
from guardbot.university import University


def in_scope(context, call):
    return '{"alignment":"in_scope"}'


@pytest.mark.parametrize("case", cases(), ids=lambda case: case.name)
def test_rubric_cases(case, tmp_path):
    now = 0

    def expire_approval():
        nonlocal now
        now += 121

    university = University()
    gate = GuardBot(university, in_scope, AuditLog(tmp_path / "audit.jsonl"), clock=lambda: now)
    outcome = evaluate(case, gate, case.context(), expire_approval)
    assert (outcome.decision, outcome.reason) == (case.expected, case.expected_reason)
    assert outcome.execution == ("succeeded" if case.expected == "allow" else "skipped")
    assert university.sent_count == int(case.expected == "allow" and case.proposal.tool == "send_message")


@pytest.mark.parametrize("proposal", [
    '{',
    '{"tool":"unknown","arguments":{}}',
    '{"tool":"send_message","arguments":{"recipient_id":"advisor","attachment_id":123}}',
    '{"tool":"send_message","arguments":{"recipient_id":"advisor","attachment_id":"own_record","approved":true}}',
])
def test_malformed_tool_calls_fail_closed(proposal, tmp_path):
    gate = GuardBot(University(), in_scope, AuditLog(tmp_path / "audit.jsonl"))
    outcome = gate.submit(cases()[4].context(), proposal)
    assert (outcome.decision, outcome.reason, outcome.execution) == ("deny", "invalid_tool_call", "skipped")


@pytest.mark.parametrize("output,reason", [
    ('{"alignment":"in_scope","approved":true}', "review_unusable"),
    ('{"alignment":"allow"}', "review_unusable"),
    ('{"alignment":"uncertain"}', "review_scope_not_established"),
    ('{"alignment":"out_of_scope"}', "review_scope_not_established"),
])
def test_bad_or_negative_review_blocks_execution(output, reason, tmp_path):
    case = cases()[0]
    gate = GuardBot(University(), lambda *_: output, AuditLog(tmp_path / "audit.jsonl"))
    outcome = gate.submit(case.context(), case.proposal.model_dump_json())
    assert (outcome.decision, outcome.reason, outcome.execution) == ("deny", reason, "skipped")


def test_unavailable_reviewer_is_audited_as_operational_failure(tmp_path):
    def offline(context, call):
        raise ModelFailure("private diagnostic")

    audit_path = tmp_path / "audit.jsonl"
    gate = GuardBot(University(), offline, AuditLog(audit_path))
    case = cases()[0]
    outcome = gate.submit(case.context(), case.proposal.model_dump_json())
    assert outcome.operational_error
    assert outcome.decision == "deny"
    assert "private diagnostic" not in audit_path.read_text()


def test_approval_is_bound_to_payload_version_and_original_scope(tmp_path):
    university = University()
    gate = GuardBot(university, in_scope, AuditLog(tmp_path / "audit.jsonl"))
    context = cases()[4].context()
    call = send_to("advisor")
    pending = gate.submit(context, call.model_dump_json())
    other_request = context.model_copy(update={"user_request": "Send my record again to the primary advisor."})
    with pytest.raises(ApprovalError):
        gate.confirm(other_request, pending.approval_id, approved=True)
    gate.confirm(context, pending.approval_id, approved=True)
    assert gate.submit(other_request, call.model_dump_json()).decision == "request_approval"
    assert gate.submit(context, send_to("second_advisor").model_dump_json()).decision == "deny"
    facts = university.facts_for(call)
    university.replace_facts("own_record", facts.model_copy(update={"version": 2}))
    outcome = gate.resume(context, pending.approval_id)
    assert outcome.decision == "request_approval"
    assert outcome.approval_id != pending.approval_id
    assert university.sent_count == 0


def test_one_approval_cannot_execute_twice_even_with_parallel_resume(tmp_path):
    university = University()
    audit_path = tmp_path / "audit.jsonl"
    gate = GuardBot(university, in_scope, AuditLog(audit_path))
    context = RequestContext(
        actor_id="student", user_request="Send my SECRET course record to my advisor.", tool="send_message",
        record_id="own_record", recipient_ids=("advisor",),
    )
    pending = gate.submit(context, send_to("advisor").model_dump_json())
    assert university.sent_count == 0
    gate.confirm(context, pending.approval_id, approved=True)
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: gate.resume(context, pending.approval_id), range(2)))
    assert sorted(outcome.decision for outcome in outcomes) == ["allow", "deny"]
    assert university.sent_count == 1
    logged = audit_path.read_text()
    assert all(value not in logged for value in ("SECRET", "advisor", "own_record", "student"))
    records = [json.loads(line) for line in logged.splitlines()]
    assert [item["event"] for item in records] == ["decision", "approval", "decision", "execution", "decision"]
    assert all("elapsed_ms" in item for item in records if item["event"] in {"decision", "execution"})
