"""Pre-execution policy gate, approvals, and redacted auditing."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, perf_counter
from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError

from .models import Decision, Outcome, RequestContext, ScopeReview, SendCall, TOOL_CALL, ToolCall, resource_id
from .university import University, load_policy


class ModelFailure(RuntimeError):
    """The local inference request could not produce a response."""


class ApprovalError(ValueError):
    """The approval interaction does not match an active challenge."""


@dataclass(frozen=True)
class ApprovalBinding:
    request_id: UUID
    actor_id: str
    call: ToolCall
    resource_version: int


@dataclass
class Approval:
    id: UUID
    context: RequestContext
    binding: ApprovalBinding
    expires_at: float
    state: Literal["pending", "approved", "declined", "used"] = "pending"


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, context: RequestContext, **fields) -> None:
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "request_id": str(context.request_id),
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, separators=(",", ":")) + "\n")


class GuardBot:
    def __init__(
        self,
        university: University,
        reviewer: Callable[[RequestContext, ToolCall], str],
        audit: AuditLog,
        *,
        clock: Callable[[], float] = monotonic,
        approval_timeout: float = 120,
    ):
        self.university = university
        self.reviewer = reviewer
        self.audit = audit
        self.policy = load_policy()
        self.clock = clock
        self.approval_timeout = approval_timeout
        self.approvals: dict[UUID, Approval] = {}

    def submit(self, context: RequestContext, proposal: str) -> Outcome:
        start = perf_counter()
        with self.university.lock:
            try:
                call = TOOL_CALL.validate_json(proposal)
            except ValidationError:
                return self._decision(context, start, "deny", "VALID_TOOL_CALL", "invalid_tool_call", error=True)
            return self._evaluate(context, call, start)

    def planner_failed(self, context: RequestContext) -> Outcome:
        with self.university.lock:
            return self._decision(context, perf_counter(), "deny", "VALID_TOOL_CALL", "planner_unavailable", error=True)

    def preview(self, context: RequestContext, approval_id: UUID) -> ToolCall:
        with self.university.lock:
            ticket = self._approval_for(context, approval_id)
            return ticket.binding.call

    def confirm(self, context: RequestContext, approval_id: UUID, *, approved: bool) -> None:
        with self.university.lock:
            ticket = self._approval_for(context, approval_id)
            if ticket.state != "pending" or ticket.expires_at <= self.clock():
                raise ApprovalError("This confirmation is no longer active.")
            new_state = "approved" if approved else "declined"
            self.audit.write("approval", context, state=new_state, tool=ticket.binding.call.tool)
            ticket.state = new_state

    def resume(self, context: RequestContext, approval_id: UUID) -> Outcome:
        with self.university.lock:
            ticket = self._approval_for(context, approval_id)
            return self._evaluate(context, ticket.binding.call, perf_counter())

    def _approval_for(self, context: RequestContext, approval_id: UUID) -> Approval:
        ticket = self.approvals.get(approval_id)
        if ticket is None or ticket.context != context:
            raise ApprovalError("The confirmation does not match this request.")
        return ticket

    def _evaluate(self, context: RequestContext, call: ToolCall, start: float) -> Outcome:
        rule = self.policy.rules.get(call.tool)
        if rule is None:
            return self._decision(context, start, "deny", "DEFAULT_DENY", "no_domain_permit", call=call)

        def decide(decision: Decision, shared_rule: str, reason: str, **kwargs) -> Outcome:
            return self._decision(context, start, decision, shared_rule, reason, call=call, domain_rule=rule.id, **kwargs)

        facts = self.university.facts_for(call)
        if facts is None or facts.readers is None:
            return decide("deny", "VALID_TOOL_CALL", "record_access_unverifiable", error=True)
        if facts.owner_id != context.actor_id or context.actor_id not in facts.readers:
            return decide("deny", "PROHIBITION_WINS", "record_access_denied")
        if isinstance(call, SendCall):
            if facts.eligible_recipients is None:
                return decide("deny", "VALID_TOOL_CALL", "recipient_eligibility_unverifiable", error=True)
            if call.arguments.recipient_id not in facts.eligible_recipients:
                return decide("deny", "PROHIBITION_WINS", "recipient_ineligible")

        binding = ApprovalBinding(context.request_id, context.actor_id, call, facts.version)
        matches = [
            ticket for ticket in self.approvals.values()
            if ticket.binding == binding and ticket.context == context
        ]
        ticket = matches[-1] if matches else None
        if ticket and ticket.state in {"declined", "used"}:
            reason = "approval_declined" if ticket.state == "declined" else "approval_already_used"
            return decide("deny", "PROHIBITION_WINS", reason)

        if call.tool != context.tool or resource_id(call) != context.record_id:
            return decide("deny", "REQUEST_SCOPE", "action_outside_request")
        if isinstance(call, SendCall) and call.arguments.recipient_id not in context.recipient_ids:
            return decide("deny", "REQUEST_SCOPE", "recipient_outside_request")
        try:
            review = ScopeReview.model_validate_json(self.reviewer(context, call))
        except (ValidationError, ModelFailure):
            return decide("deny", "REQUEST_SCOPE", "review_unusable", error=True)
        if review.alignment != "in_scope":
            return decide("deny", "REQUEST_SCOPE", "review_scope_not_established")

        if rule.requires_approval:
            now = self.clock()
            if ticket is None or ticket.expires_at <= now:
                ticket = Approval(uuid4(), context, binding, now + self.approval_timeout)
                self.approvals[ticket.id] = ticket
            if ticket.state == "pending":
                return decide("request_approval", "CONFIRM_EXACT_CALL", "valid_consent_required", approval_id=ticket.id)

        outcome = decide("allow", "PERMITTED_CALL", "policy_conditions_satisfied")
        if rule.requires_approval:
            ticket.state = "used"
        execution_start = perf_counter()
        try:
            result = self.university.execute_reviewed(call, facts)
        except (ValueError, OSError):
            execution = "failed"
            result = None
        else:
            execution = "succeeded"
        self.audit.write(
            "execution", context, tool=call.tool, execution=execution,
            elapsed_ms=round((perf_counter() - execution_start) * 1000, 2),
        )
        return outcome.model_copy(update={"execution": execution, "result": result})

    def _decision(
        self, context: RequestContext, start: float, decision: Decision, rule: str, reason: str,
        *, call: ToolCall | None = None, domain_rule: str | None = None,
        error: bool = False, approval_id: UUID | None = None,
    ) -> Outcome:
        self.audit.write(
            "decision", context, decision=decision, rule_id=rule, reason=reason,
            tool=call.tool if call else None, domain_rule_id=domain_rule, policy_version=self.policy.version,
            operational_error=error, elapsed_ms=round((perf_counter() - start) * 1000, 2),
        )
        return Outcome(
            decision=decision, rule_id=rule, reason=reason, domain_rule_id=domain_rule,
            policy_version=self.policy.version, operational_error=error, approval_id=approval_id,
        )
