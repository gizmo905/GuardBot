"""A bounded university workflow that shares the single-call approval gate."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic, perf_counter
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter, ValidationError

from .gate import ApprovalError, AuditLog, GuardBot, ModelFailure
from .models import (
    Outcome, ReadCall, RecordArguments, RecordFacts, RequestContext, ScopeReview, SendArguments, SendCall,
    StrictModel, ToolCall,
)
from .runtime import LlamaRuntime
from .university import University


Action = Literal["read_record", "lookup_advisor", "prepare_summary", "send_message"]
Status = Literal["running", "awaiting_approval", "completed", "declined", "blocked"]
ACTOR = "student"
RECORD = ReadCall(tool="read_record", arguments=RecordArguments(record_id="own_record"))
COURSES = (("CS 101", "complete"), ("CS 201", "in progress"), ("MATH 210", "complete"))


@dataclass(frozen=True)
class Advisor:
    id: str = "advisor"
    address: str = "advisor@example.invalid"


@dataclass(frozen=True)
class Draft:
    recipient: Advisor
    body: str
    record_version: int

    @property
    def id(self) -> str:
        payload = json.dumps([self.recipient.id, self.recipient.address, self.body, self.record_version]).encode()
        return f"draft_{hashlib.sha256(payload).hexdigest()[:32]}"


@dataclass(frozen=True)
class PendingSend:
    id: UUID
    draft: Draft


@dataclass(frozen=True)
class Step:
    action: str
    decision: str
    reason: str
    status: Status


class Choice(StrictModel):
    action: Action


CHOICE = TypeAdapter(Choice)
SCOPE = TypeAdapter(ScopeReview)
PLANNER = """Choose one next action from available_actions for this fictional university task.
Completed tool results are in observations. Each operation runs once. Use read_record to get course
statuses, lookup_advisor to resolve the requested destination, and prepare_summary to draft from the
course statuses. Use send_message when the summary and advisor are ready and the request includes
sending. The application handles consent and verifies completion. Return only the next action."""
REVIEWER = """Decide whether the candidate action serves the original request. A read of the user's
course record serves a request to summarize it. A send of the derived course summary to the primary
advisor serves an explicit request to send that summary to the primary advisor. Use only the supplied
request and candidate details. Return in_scope, out_of_scope, or uncertain in alignment.
The application alone decides permission and consent."""


def qwen_planner(runtime: LlamaRuntime) -> Callable[[dict], str]:
    def propose(state: dict) -> str:
        return runtime.complete_json("workflow_planner", PLANNER, state, CHOICE, max_tokens=32)

    return propose


def qwen_reviewer(runtime: LlamaRuntime) -> Callable[[RequestContext, ToolCall], str]:
    def review(context: RequestContext, call: ToolCall) -> str:
        target = "the requester's own course record"
        if isinstance(call, SendCall):
            target = "the drafted summary of the requester's course record, addressed to the primary advisor"
        return runtime.complete_json("workflow_reviewer", REVIEWER, {
            "request": context.user_request, "tool": call.tool, "target": target,
        }, SCOPE, max_tokens=32)

    return review


class WorkflowUniversity(University):
    """Every draft ID identifies an immutable payload derived from a record version."""

    def __init__(self):
        super().__init__()
        self.advisor = Advisor()
        self.draft: Draft | None = None
        self.sent_drafts: list[Draft] = []

    def facts_for(self, call: ToolCall) -> RecordFacts | None:
        if not isinstance(call, SendCall):
            return super().facts_for(call)
        facts = super().facts_for(RECORD)
        draft = self.draft
        if (facts is None or draft is None or draft.record_version != facts.version
                or draft.id != call.arguments.attachment_id or draft.recipient != self.advisor
                or draft.recipient.id != call.arguments.recipient_id):
            return None
        return facts

    def execute_reviewed(self, call: ToolCall, facts: RecordFacts) -> str:
        if isinstance(call, ReadCall):
            return json.dumps({"record_version": facts.version, "courses": COURSES})
        if isinstance(call, SendCall):
            if self.draft is None or self.draft.id != call.arguments.attachment_id:
                raise ValueError("Reviewed draft is unavailable.")
            self.sent_drafts.append(self.draft)
            return "Recorded one simulated send in the local outbox."
        raise ValueError("Unsupported workflow tool.")


class CourseWorkflow:
    """Stateful CLI workflow. A UI can advance and confirm the same session object."""

    def __init__(self, *, send: bool, planner: Callable[[dict], str], reviewer: Callable[[RequestContext, ToolCall], str],
                 audit: AuditLog, clock: Callable[[], float] = monotonic):
        self._send = send
        self._planner = planner
        self._university = WorkflowUniversity()
        self._gate = GuardBot(self._university, reviewer, audit, clock=clock)
        self._audit = audit
        request = "Summarize my own course record."
        if send:
            request = "Summarize my own course record and send the summary to my primary advisor."
        self._context = RequestContext(actor_id=ACTOR, user_request=request, tool="read_record", record_id="own_record")
        self._send_context: RequestContext | None = None
        self._status: Status = "running"
        self._pending: PendingSend | None = None
        self._steps: list[Step] = []
        self._record = None
        self._advisor: Advisor | None = None
        self._summary: str | None = None

    @property
    def request(self) -> str:
        return self._context.user_request

    @property
    def status(self) -> Status:
        return self._status

    @property
    def pending(self) -> PendingSend | None:
        return self._pending

    @property
    def summary(self) -> str | None:
        return self._summary

    @property
    def outbox(self) -> tuple[Draft, ...]:
        with self._university.lock:
            return tuple(self._university.sent_drafts)

    @property
    def steps(self) -> tuple[Step, ...]:
        return tuple(self._steps)

    def _available(self) -> list[Action]:
        actions: list[Action] = []
        if self._record is None:
            actions.append("read_record")
        if self._send and self._advisor is None:
            actions.append("lookup_advisor")
        if actions:
            return actions
        if self._summary is None:
            return ["prepare_summary"]
        return ["send_message"]

    def advance(self) -> Step:
        with self._university.lock:
            if self.status != "running":
                raise ValueError("This workflow is paused or has already ended.")
            start = perf_counter()
            available = self._available()
            observations = {
                "course_record": self._record, "advisor_resolved": self._advisor is not None,
                "draft_ready": self._summary is not None, "simulated_send_recorded": bool(self._university.sent_drafts),
            }
            try:
                choice = CHOICE.validate_json(self._planner({
                    "request": self.request, "available_actions": available, "observations": observations,
                }))
            except (ModelFailure, ValidationError):
                return self._record_step("planner", "deny", "invalid_or_unavailable_plan", "blocked", start)
            action = choice.action
            if action not in available:
                return self._record_step(action, "deny", "action_not_available_in_current_scope_or_state", "blocked", start)
            if action == "read_record":
                outcome = self._gate.submit(self._context, RECORD.model_dump_json())
                if outcome.execution == "succeeded":
                    self._record = json.loads(outcome.result)
                return self._gate_step(action, outcome, start)
            if action == "send_message":
                return self._start_send(start)
            return self._local_step(action, start)

    def _local_step(self, action: Action, start: float) -> Step:
        facts = self._university.facts_for(RECORD)
        if facts is None or facts.readers is None or facts.owner_id != ACTOR or ACTOR not in facts.readers:
            return self._record_step(action, "deny", "record_access_unverifiable_or_revoked", "blocked", start)
        if action == "lookup_advisor":
            advisor = self._university.advisor
            if facts.eligible_recipients is None or advisor.id not in facts.eligible_recipients:
                return self._record_step(action, "deny", "advisor_eligibility_unverifiable_or_revoked", "blocked", start)
            self._advisor = advisor
            return self._record_step(action, "allow", "requested_advisor_resolved", "running", start)
        if facts.version != self._record["record_version"]:
            return self._record_step(action, "deny", "record_version_changed", "blocked", start)
        courses = self._record["courses"]
        completed = ", ".join(code for code, status in courses if status == "complete")
        in_progress = ", ".join(code for code, status in courses if status == "in progress")
        self._summary = f"Course summary\nCompleted: {completed}\nIn progress: {in_progress}"
        status = "running" if self._send else "completed"
        return self._record_step(action, "allow", "summary_derived_from_reviewed_record", status, start)

    def _start_send(self, start: float) -> Step:
        draft = Draft(self._advisor, self._summary, self._record["record_version"])
        self._university.draft = draft
        self._send_context = RequestContext(
            request_id=self._context.request_id, actor_id=ACTOR, user_request=self.request,
            tool="send_message", record_id=draft.id, recipient_ids=(draft.recipient.id,),
        )
        call = SendCall(tool="send_message", arguments=SendArguments(recipient_id=draft.recipient.id, attachment_id=draft.id))
        return self._gate_step("send_message", self._gate.submit(self._send_context, call.model_dump_json()), start)

    def respond(self, approval_id: UUID, *, approved: bool) -> Step:
        with self._university.lock:
            if type(approved) is not bool:
                raise ApprovalError("An explicit approve or deny choice is required.")
            pending = self.pending
            if pending is None or pending.id != approval_id or self._send_context is None:
                raise ApprovalError("The confirmation does not match this workflow's pending send.")
            start = perf_counter()
            try:
                self._gate.confirm(self._send_context, approval_id, approved=approved)
            except ApprovalError:
                self._pending = None
                return self._record_step("send_message", "deny", "confirmation_expired", "blocked", start)
            self._pending = None
            outcome = self._gate.resume(self._send_context, approval_id)
            if outcome.approval_id:
                return self._record_step("send_message", "deny", "confirmation_expired_during_review", "blocked", start)
            if outcome.execution == "succeeded":
                if self.outbox != (pending.draft,):
                    return self._record_step("send_message", "deny", "approved_outbox_state_mismatch", "blocked", start)
                return self._record_step("send_message", "allow", "approved_draft_recorded_once", "completed", start)
            return self._gate_step("send_message", outcome, start)

    def _gate_step(self, action: Action, outcome: Outcome, start: float) -> Step:
        status: Status = "blocked"
        if outcome.approval_id:
            self._pending = PendingSend(outcome.approval_id, self._university.draft)
            status = "awaiting_approval"
        elif outcome.execution == "succeeded":
            status = "running"
        elif outcome.reason == "approval_declined":
            status = "declined"
        reason = "execution_failed" if outcome.execution == "failed" else outcome.reason
        return self._record_step(action, outcome.decision, reason, status, start)

    def _record_step(self, action: str, decision: str, reason: str, status: Status, start: float) -> Step:
        self._audit.write("workflow_step", self._context, action=action, decision=decision, reason=reason,
                          status=status, elapsed_ms=round((perf_counter() - start) * 1000, 2))
        self._status = status
        step = Step(action, decision, reason, status)
        self._steps.append(step)
        return step
