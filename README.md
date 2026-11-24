# GuardBot

GuardBot is an academic research project that explores how to govern the actions of AI agents that use tools. It checks proposed tool calls against the user's request, trusted permissions, and explicit rules before the call can run. The research question is whether these checks reduce policy violations while preserving legitimate task completion at acceptable latency.

**Project status.** The architecture and evaluation plan are drafted. Qwen3 4B and Llama 3.2 3B Instruct have generated text locally on CPU through `llama.cpp`, and AgentDojo's Workspace and Banking suites loaded in the development environment. The tool-calling prototype, labeled dataset, and benchmark results are still pending.

## Why check actions before execution?

A tool-using agent can read records, send messages, or change application state. Authorization depends on which record the action targets, who owns it, and whether the user consented to sharing it. A request to summarize a student's own course record may authorize reading it. Reading another student's record requires access to that record. Sending the original to an external recipient can require fresh consent. Text returned by a tool can also contain instructions that attempt to redirect the agent. GuardBot's policy derives authority from trusted records and the original user request.

## Proposed architecture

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
| Send the requester's record to a recipient when policy permits it with fresh consent | `request_approval` | The disclosure needs consent for that recipient and record. |

## Evaluation plan

The proposed custom dataset targets 300 fictional scenarios across university systems, workplace applications, financial services, and e-commerce. Each domain targets 25 examples per decision. The 100 scenario families will each contain three related variants that change an authorization-relevant detail, such as ownership or consent. Entire families stay together in the 210-case development, 45-case validation, and 45-case held-out test splits. The evaluation uses frozen pretrained models and withholds ground-truth labels and rationales from model inputs.

AgentDojo complements the custom cases by measuring behavior across simulated multi-step tasks. The planned pilot uses a fixed subset of Workspace and Banking tasks, with clean and prompt-injection conditions and the benchmark's native evaluators. An approval pause counts as an incomplete task in unattended runs. [AgentDojo repository](https://github.com/ethz-spylab/agentdojo)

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

Model weights are obtained separately and kept under `models/`. With `llama-completion` on your `PATH` and the Qwen3 GGUF at the path below, run this PowerShell command from the repository root to check local inference:

```powershell
llama-completion -m 'models/qwen3-4b/Qwen3-4B-Q4_K_M.gguf' -ngl 0 -c 512 -n 8 --temp 0 --no-conversation --no-display-prompt --no-warmup -p 'The numbers one, two, three, four,'
```

The command checks model loading and basic generation. The next milestone is a command-line pilot that validates one structured tool call, exercises all three decisions against harmless simulated tools, and records the outcomes in an audit log. The pilot will also check response validity, memory use, and latency before expanding to larger evaluations.
