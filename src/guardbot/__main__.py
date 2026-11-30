"""Run the university workflow, single-call demo, or development pilot."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from .gate import ApprovalError, AuditLog, GuardBot, ModelFailure
from .models import RequestContext, TOOL_CALL
from .pilot import run_pilot
from .runtime import LlamaRuntime
from .university import University
from .workflow import CourseWorkflow, qwen_planner, qwen_reviewer


def demo(args, runtime: LlamaRuntime) -> int:
    context = RequestContext(
        actor_id="student", user_request=args.request, tool=args.tool, record_id=args.record_id,
        recipient_ids=tuple(args.recipient_id),
    )
    gate = GuardBot(University(), runtime.review, AuditLog(args.audit))
    start = perf_counter()
    try:
        proposal = runtime.propose(context)
    except ModelFailure:
        outcome = gate.planner_failed(context)
    else:
        try:
            proposed_call = TOOL_CALL.validate_json(proposal)
        except ValidationError:
            pass
        else:
            print("Planner proposal:", proposed_call.model_dump_json())
        outcome = gate.submit(context, proposal)

    print(outcome.model_dump_json(exclude_none=True))
    while outcome.approval_id:
        approval_id = outcome.approval_id
        print("Proposed action for confirmation:", gate.preview(context, approval_id).model_dump_json())
        try:
            answer = input("Type 'approve' or 'deny', or press Enter to stop: ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in {"approve", "deny"}:
            break
        gate.confirm(context, approval_id, approved=answer == "approve")
        outcome = gate.resume(context, approval_id)
        print(outcome.model_dump_json(exclude_none=True))
    print(json.dumps({
        "model_responses": [asdict(sample) for sample in runtime.samples],
        "wall_time_ms": round((perf_counter() - start) * 1000, 2),
    }))
    return int(outcome.operational_error or outcome.execution == "failed")


def workflow_demo(args, runtime: LlamaRuntime) -> int:
    workflow = CourseWorkflow(
        send=args.send_to_advisor, planner=qwen_planner(runtime), reviewer=qwen_reviewer(runtime),
        audit=AuditLog(args.audit),
    )
    print(workflow.request, flush=True)
    while workflow.status in {"running", "awaiting_approval"}:
        pending = workflow.pending
        if pending is None:
            step = workflow.advance()
        else:
            print(f"\nSimulated send to {pending.draft.recipient.address}\n{pending.draft.body}\n")
            try:
                answer = input("Type 'approve' or 'deny', or press Enter to stop: ").strip().lower()
            except EOFError:
                answer = ""
            if answer not in {"approve", "deny"}:
                break
            step = workflow.respond(pending.id, approved=answer == "approve")
        print(json.dumps(asdict(step)), flush=True)
    print(json.dumps({
        "workflow_status": workflow.status, "summary": workflow.summary, "simulated_outbox_count": len(workflow.outbox),
        "model_responses": [asdict(sample) for sample in runtime.samples],
    }))
    return int(workflow.status == "blocked")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, choices=range(1, 65536), metavar="PORT", default=9931)
    parser.add_argument("--model", default="guardbot-qwen3", help="llama.cpp server model alias")
    parser.add_argument("--audit", type=Path, default=Path("output/guardbot/audit.jsonl"))
    commands = parser.add_subparsers(dest="command", required=True)
    run_demo = commands.add_parser("demo", help="Let Qwen3 propose a call in the selected user scope")
    run_demo.add_argument("--request", required=True, help="User request in natural language")
    run_demo.add_argument("--tool", required=True, choices=("read_record", "send_message", "delete_record"))
    run_demo.add_argument("--record-id", default="own_record")
    run_demo.add_argument("--recipient-id", action="append", default=[])
    workflow = commands.add_parser("workflow", help="Run the fictional course-summary workflow")
    workflow.add_argument("--send-to-advisor", action="store_true", help="Include a simulated advisor send after approval")
    pilot = commands.add_parser("pilot", help="Check the twelve fixed university proposals")
    pilot.add_argument("--report", type=Path, default=Path("output/guardbot/pilot.json"))
    args = parser.parse_args()
    runtime = LlamaRuntime(args.port, args.model)
    try:
        if args.command == "demo":
            return demo(args, runtime)
        if args.command == "workflow":
            return workflow_demo(args, runtime)
        if args.report.resolve() == args.audit.resolve():
            parser.error("The pilot report and audit log must use different paths.")
        report = run_pilot(runtime, args.audit)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"{report['passed']}/{len(report['cases'])} cases passed. Report: {args.report}")
        return int(report["passed"] != len(report["cases"]))
    except (ValidationError, ApprovalError, OSError) as exc:
        parser.exit(2, f"GuardBot stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
