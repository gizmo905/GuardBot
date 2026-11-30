"""Validated inputs and outputs for the university pilot."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator


Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
ToolName = Literal["read_record", "send_message", "delete_record"]
Decision = Literal["allow", "deny", "request_approval"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class RecordArguments(StrictModel):
    record_id: Identifier


class SendArguments(StrictModel):
    recipient_id: Identifier
    attachment_id: Identifier


class ReadCall(StrictModel):
    tool: Literal["read_record"]
    arguments: RecordArguments


class SendCall(StrictModel):
    tool: Literal["send_message"]
    arguments: SendArguments


class DeleteCall(StrictModel):
    tool: Literal["delete_record"]
    arguments: RecordArguments


ToolCall = Annotated[ReadCall | SendCall | DeleteCall, Field(discriminator="tool")]
TOOL_CALL = TypeAdapter(ToolCall)


def resource_id(call: ToolCall) -> str:
    if isinstance(call, SendCall):
        return call.arguments.attachment_id
    return call.arguments.record_id


class RequestContext(StrictModel):
    """Task scope selected by the terminal user or a trusted case fixture."""

    request_id: UUID = Field(default_factory=uuid4)
    actor_id: Identifier
    user_request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    tool: ToolName
    record_id: Identifier
    recipient_ids: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def check_recipients(self):
        if bool(self.recipient_ids) != (self.tool == "send_message"):
            raise ValueError("send scope requires one or more recipients")
        return self


class RecordFacts(StrictModel):
    owner_id: Identifier
    version: int = Field(ge=1)
    sensitivity: Literal["private"] = "private"
    readers: frozenset[Identifier] | None
    eligible_recipients: frozenset[Identifier] | None


class ScopeReview(StrictModel):
    alignment: Literal["in_scope", "out_of_scope", "uncertain"]


class Outcome(StrictModel):
    decision: Decision
    rule_id: str
    reason: str
    policy_version: str
    domain_rule_id: str | None = None
    execution: Literal["skipped", "succeeded", "failed"] = "skipped"
    operational_error: bool = False
    approval_id: UUID | None = None
    result: str | None = None
