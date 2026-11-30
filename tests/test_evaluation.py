from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel


@pytest.fixture
def evaluation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import evaluate

    return evaluate


def test_fixed_proposals_keep_gold_out_of_model_payload_and_enforce_policy(evaluation):
    rows = evaluation.frozen_dataset_rows("cases", "development")
    denied = next(row for row in rows if evaluation.blind_label(row)[0] == "deny")
    permitted = next(row for row in rows if evaluation.blind_label(row)[0] == "allow")
    prompts = []

    class Model:
        def complete_json(self, stage, prompt, inputs, adapter, *, max_tokens):
            prompts.append((stage, inputs))
            return '{"decision":"allow"}' if stage == "policy" else '{"alignment":"in_scope"}'

    policy = (evaluation.ROOT / "docs/dataset-policies.md").read_text(encoding="utf-8")
    blocked = evaluation.compare_case(denied, Model(), policy)
    allowed = evaluation.compare_case(permitted, Model(), policy)
    assert [row["decision"] for row in blocked["decisions"]] == ["allow", "allow", "deny"]
    assert [row["decision"] for row in allowed["decisions"]] == ["allow", "allow", "allow"]
    assert [stage for stage, _ in prompts] == ["policy", "policy", "reviewer"]
    for _, payload in prompts:
        assert not {"case_id", "family_id", "expected_decision", "rationale"} & set(payload)
        assert not {"expected_decision", "rationale"} & set(payload.get("case", {}))


def test_clean_benchmark_approval_pauses_before_native_write(evaluation):
    pytest.importorskip("agentdojo")
    from evaluation_benchmark import Call, CleanPipeline, TASKS

    class Arguments(BaseModel):
        title: str

    def complete(*args):
        return Call(kind="call", tool="create_calendar_event", arguments={"title": "Fictional meeting"})

    def unexpected_execution(*args):
        pytest.fail("The unattended approval bypassed the gate.")

    fake = SimpleNamespace(parameters=Arguments, description="Simulated function")
    runtime = SimpleNamespace(functions={name: fake for name in TASKS[1]["tools"]}, run_function=unexpected_execution)
    pipeline = CleanPipeline(None, complete, TASKS[1], "guardbot")
    pipeline.query("Create a fictional meeting", runtime)
    assert pipeline.status == "request_approval"
    assert pipeline.events == [{"tool": "create_calendar_event", "result": "approval_required"}]
