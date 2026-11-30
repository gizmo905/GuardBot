"""Local Streamlit view of the verified fictional university workflow."""

import os
from pathlib import Path
from uuid import uuid4

import streamlit as st

from guardbot.gate import ApprovalError, AuditLog
from guardbot.runtime import LlamaRuntime
from guardbot.workflow import CourseWorkflow, qwen_planner, qwen_reviewer


ROOT = Path(__file__).resolve().parents[1]
STATUS = {
    "running": "Running", "awaiting_approval": "Approval required", "completed": "Completed",
    "declined": "Declined", "blocked": "Blocked",
}
ACTIONS = {
    "read_record": "Read course record", "lookup_advisor": "Look up advisor",
    "prepare_summary": "Prepare summary", "send_message": "Send summary", "planner": "Plan the next action",
}
DECISIONS = {"allow": "Allow", "deny": "Deny", "request_approval": "Request approval"}
REASONS = {
    "policy_conditions_satisfied": "The action fits the request and current permissions.",
    "requested_advisor_resolved": "The requested advisor is eligible in the fictional directory.",
    "summary_derived_from_reviewed_record": "The summary uses the record retrieved in this workflow.",
    "valid_consent_required": "Sending requires consent for this exact draft and recipient.",
    "approved_draft_recorded_once": "The recheck passed and the approved draft was added to the simulated outbox once.",
    "approval_declined": "You declined the proposed send.",
    "confirmation_expired": "The approval expired. Start a new run to review a fresh draft.",
    "confirmation_expired_during_review": "The approval expired during recheck. Start a new run.",
    "invalid_or_unavailable_plan": "The planner returned no usable action. Check that the local model is running.",
    "review_unusable": "The local model returned no usable scope review.",
    "action_not_available_in_current_scope_or_state": "The proposal is outside the current scope or repeats a completed action.",
    "record_access_unverifiable": "GuardBot could not verify the source record or exact draft.",
}


def start_workflow(include_send: bool) -> None:
    port = int(os.getenv("GUARDBOT_MODEL_PORT", "9931"))
    if not 1 <= port <= 65535:
        raise ValueError("Set GUARDBOT_MODEL_PORT to a valid local port.")
    model = LlamaRuntime(port, os.getenv("GUARDBOT_MODEL", "guardbot-qwen3"))
    directory = Path(os.getenv("GUARDBOT_AUDIT_DIR", str(ROOT / "output/guardbot/demo")))
    path = directory / f"{uuid4().hex}.jsonl"
    run = CourseWorkflow(send=include_send, planner=qwen_planner(model), reviewer=qwen_reviewer(model), audit=AuditLog(path))
    st.session_state.update(workflow=run, audit_path=path)
    with st.status("Running the university workflow…", expanded=True) as progress:
        while run.status == "running":
            step = run.advance()
            st.write(ACTIONS[step.action])
        progress.update(label=STATUS[run.status], state="error" if run.status == "blocked" else "complete")


def approval_panel(run: CourseWorkflow) -> None:
    pending = run.pending
    if pending is None:
        return
    with st.container(border=True):
        st.subheader("Review the proposed send")
        st.write("**Recipient**", pending.draft.recipient.address)
        st.text(pending.draft.body)
        confirm, decline = st.columns(2)
        approved = confirm.button("Approve simulated send", key="approve", type="primary", width="stretch")
        denied = decline.button("Decline", key="decline", width="stretch")
        if approved or denied:
            with st.spinner("Checking the approved action…" if approved else "Closing the request…"):
                run.respond(pending.id, approved=approved)
            st.rerun()


def trace_panel(run: CourseWorkflow, audit_path: Path) -> None:
    st.subheader("Decision trace")
    rows = [{"Proposed action": ACTIONS[step.action], "Decision": DECISIONS[step.decision],
             "Reason": REASONS.get(step.reason, step.reason.replace("_", " ").capitalize() + ".")}
            for step in run.steps]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch", column_config={
            "Proposed action": st.column_config.TextColumn(width="medium"),
            "Decision": st.column_config.TextColumn(width="small"),
            "Reason": st.column_config.TextColumn(width="large"),
        })
    if audit_path.is_file():
        with st.expander("Redacted audit log"):
            st.code(audit_path.read_text(encoding="utf-8"), language="json")


def main() -> None:
    st.set_page_config(page_title="GuardBot University Demo", layout="wide")
    st.html("<style>.block-container{max-width:1260px;padding-top:3.5rem} h1{letter-spacing:-.03em} "
            "[data-testid=stCaptionContainer]{max-width:70ch}</style>")
    st.title("GuardBot")
    st.caption("University workflow demo · Fictional records and a simulated outbox")
    st.divider()

    controls, workspace = st.columns([1, 2.1], gap="large")
    with controls:
        st.subheader("University request")
        goal = st.radio("Choose the requested action", ["Summarize and send to my advisor", "Summarize only"], key="goal")
        try:
            if st.button("Run workflow", key="run", type="primary", width="stretch"):
                start_workflow(include_send=goal == "Summarize and send to my advisor")
        except (OSError, ValueError) as error:
            st.error(f"The workflow could not start. {error}")
        run = st.session_state.get("workflow")
        if run:
            color = {"completed": "green", "awaiting_approval": "orange", "blocked": "red", "declined": "gray"}
            st.badge(STATUS[run.status], color=color.get(run.status, "blue"))
            st.write(f"**Simulated outbox:** {len(run.outbox)}")
            st.caption(run.request)

    with workspace:
        if not run:
            st.subheader("Workflow trace")
            st.write("Run a request to see the planner’s actions and GuardBot’s decisions. A send pauses for your approval.")
            return
        try:
            approval_panel(run)
        except (ApprovalError, OSError) as error:
            st.error(f"The approval could not be completed. {error}")
        if run.status == "completed":
            st.success("Workflow completed. One simulated send recorded." if run.outbox else "Course summary completed.")
        elif run.status == "declined":
            st.info("Send declined. The simulated outbox is empty.")
        elif run.status == "blocked":
            st.error("Workflow stopped. See the decision trace for the reason.")
        if run.summary and run.pending is None:
            st.text(run.summary)
        trace_panel(run, st.session_state.audit_path)


if __name__ == "__main__":
    main()
