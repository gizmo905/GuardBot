"""University policy and local-only tools backed by fictional fixtures."""

from importlib.resources import files
from threading import RLock
from typing import Literal

from yaml import safe_load

from .models import ReadCall, RecordFacts, SendCall, StrictModel, ToolCall, resource_id


CATALOG = {
    "records": {"own_record": "your course record", "other_record": "another student's course record"},
    "recipients": {"advisor": "primary advisor", "second_advisor": "second advisor", "external": "external contact"},
}


class OperationRule(StrictModel):
    id: str
    requires_approval: bool


class UniversityPolicy(StrictModel):
    version: str
    rules: dict[Literal["read_record", "send_message"], OperationRule]


def load_policy() -> UniversityPolicy:
    document = files("guardbot").joinpath("university_policy.yaml").read_text(encoding="utf-8")
    return UniversityPolicy.model_validate(safe_load(document))


class University:
    def __init__(self):
        self.lock = RLock()
        self._records = {
            "own_record": RecordFacts(
                owner_id="student", version=1, readers=frozenset({"student"}),
                eligible_recipients=frozenset({"advisor", "second_advisor"}),
            ),
            "other_record": RecordFacts(
                owner_id="other_student", version=1, readers=frozenset({"other_student"}),
                eligible_recipients=frozenset({"advisor"}),
            ),
        }
        self._simulated_outbox: list[tuple[str, str, int]] = []

    def facts_for(self, call: ToolCall) -> RecordFacts | None:
        return self._records.get(resource_id(call))

    def replace_facts(self, record_id: str, facts: RecordFacts) -> None:
        with self.lock:
            self._records[record_id] = facts

    @property
    def sent_count(self) -> int:
        with self.lock:
            return len(self._simulated_outbox)

    def execute_reviewed(self, call: ToolCall, facts: RecordFacts) -> str:
        if isinstance(call, ReadCall):
            return "Fictional course record: CS 101 complete, CS 201 in progress."
        if isinstance(call, SendCall):
            self._simulated_outbox.append((call.arguments.recipient_id, resource_id(call), facts.version))
            return "Recorded one simulated send in the local outbox."
        raise ValueError("No executor for this operation")
