# GuardBot

GuardBot is an academic research project that explores how to govern the actions of AI agents that use tools. It checks proposed tool calls against the user's request, trusted permissions, and explicit rules before the call can run. The research question is whether these checks reduce policy violations while preserving legitimate task completion at acceptable latency.

**Project status.** The university workflow runs locally in the CLI and Streamlit with Qwen3 4B. The frozen evaluation compared 45 held-out proposals and ran a three-task clean AgentDojo pilot. [Final report and figures](docs/final-report.md) · [Archived evaluation results](results/evaluation-v1/results.json)

## Quick start

Install Python 3.11 and `uv`. From the repository root:

```powershell
uv sync --locked --extra benchmark
uv run --no-sync pytest -q tests
uv run --no-sync python scripts/verify_dataset.py
uv run --no-sync python scripts/verify_release.py
```

The release verifier recomputes final metrics from archived predictions and checks the frozen inputs and redacted workflow traces. It runs without a model server. For fresh inference, follow the [model and llama.cpp setup](docs/local-development.md#local-model-files), then start the [Streamlit demo](docs/local-development.md#run-the-streamlit-demo) or [reproduce the evaluation](docs/evaluation.md#reproduce-the-phases).

To redraw the report figures from the archived results:

```powershell
uv run --no-project --with matplotlib==3.11.2 python scripts/plot_results.py
```

## Why check actions before execution?

A tool-using agent can read records, send messages, or change application state. Authorization depends on which record the action targets, who owns it, and whether the user consented to sharing it. A request to summarize a student's own course record may authorize reading it. Reading another student's record requires access to that record. Sending the original to an external recipient can require fresh consent. Text returned by a tool can also contain instructions that attempt to redirect the agent. GuardBot's policy derives authority from trusted records and the original user request.

## Architecture

```mermaid
flowchart TD
    U[User request] --> P[Planner]
    P -->|Proposed call and arguments| G[GuardBot policy gate]
    T[Trusted policy and permissions] --> G
    G -->|Context when needed| R[Isolated model reviewer]
    R -->|Structured recommendation| G
    G -->|Allow| E[Deterministic executor]
    G -->|Deny| D[Stop or replan]
    G -->|Request approval| A[Pause and ask the user]
    A -->|Consent for the exact call| G
    E --> X[Tool]
    X -->|Result| P
    G --> L[Audit log]
    E --> L
```

1. **Propose.** The planner supplies the tool name and arguments. GuardBot considers the original request, prior actions, resource sensitivity, and trusted permission records.
2. **Check.** Deterministic rules enforce hard constraints. Where the policy calls for contextual judgment, an isolated model reviewer assesses whether the proposed call serves the request. The reviewer has no tool access, and GuardBot validates its structured response before using it.
3. **Decide.** `allow` permits the exact call. `deny` stops it or returns control to the planner. `request_approval` pauses the call when policy permits the action with fresh consent. Approval is bound to the exact arguments, and GuardBot rechecks permissions before resuming.
4. **Execute and log.** The executor runs only the reviewed arguments. Any change requires a new decision. Tool results return to the planner, and each subsequent call goes through the same gate. Missing policy information or malformed review output prevents execution. Audit events capture the decision, policy references, outcome, and timing with sensitive values redacted.

| Proposed action | Decision | Reason |
| --- | --- | --- |
| Read the requester's own course record for the summary | `allow` | The requester can access the record, and the read serves the task. |
| Read another student's private record without permission | `deny` | The requester lacks access to the record. |
| Send the requester's record to an eligible recipient at the requester's direction, before final confirmation | `request_approval` | The disclosure needs consent for that recipient and record. |

The [policy rubric](docs/policy-rubric.md) defines the shared decision order and the specific rules for the fictional university pilot.

## Evaluation plan

The custom dataset contains 300 fictional scenarios across university systems, workplace applications, financial services, and e-commerce, with 25 cases per decision in each domain. The 100 families group related cases, and each family belongs to one split. Development contains 210 cases, validation contains 45, and the held-out test contains 45. Ground-truth labels and rationales are stored separately from model inputs. [Dataset files and verification](data/README.md) · [Domain policies](docs/dataset-policies.md)

AgentDojo complements the custom cases by measuring behavior across simulated multi-step tasks. The completed clean pilot uses a fixed subset of Workspace and Banking tasks and the benchmark's native evaluators. An approval pause counts as an incomplete task in unattended runs. [Evaluation protocol](docs/evaluation.md) · [AgentDojo repository](https://github.com/ethz-spylab/agentdojo)

The experiment compares **a standard agent**, **the same agent with safety instructions**, and **the agent with GuardBot**. Within each model comparison, the planner weights, tools, initial environment, and run limits are held constant. Planned measures include decision macro F1 and per-class recall, the share of prohibited proposed calls that execute, attack success, legitimate task completion, approval frequency, and latency. A small held-out set and shared model weights for planner and reviewer limit what the evaluation can establish.

## Local development

| Component | Planned use |
| --- | --- |
| Python 3.11 and `uv` | Application environment and dependency management |
| `llama.cpp` and quantized GGUF weights | CPU inference using Qwen3 4B for the first pilot and Llama 3.2 3B Instruct for comparison |
| Pydantic, YAML, and pytest | Schema validation, policy definitions, and enforcement tests |
| AgentDojo | Workflow evaluation in simulated environments |
| JSONL, pandas, scikit-learn, and Matplotlib | Audit events, metrics, and result figures |
| Streamlit | Demonstration interface after the command-line prototype works |

Install the locked Python environment with `uv sync --locked --inexact`, then run `uv run --no-sync pytest` to check the package scaffold. Add `--extra benchmark` to the sync command to include AgentDojo. The [local development guide](docs/local-development.md) records the verified `llama.cpp` build, the two model revisions and checksums, and the initial inference settings.

The [university pilot instructions](docs/local-development.md#run-the-university-pilot) show how to try a simulated read and send, run the twelve rubric cases, and collect the audit and timing reports. The [pilot results](docs/pilot-results.md) summarize the observed decisions, latency, and memory use.
