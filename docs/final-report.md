# GuardBot

**Runtime governance for AI tool calls**

Vansh Mago · November 29, 2026

## Abstract

GuardBot checks a tool call against the user’s request, trusted permissions, and exact-call consent before execution. In a frozen evaluation of 45 fictional held-out proposals, Qwen3 4B with GuardBot matched all 45 labels. The standard condition matched 15 and Qwen3 with safety instructions matched 21. Both safety instructions and GuardBot blocked all 15 prohibited proposals. GuardBot also preserved all 15 required confirmations and allowed all 15 authorized proposals. A separate clean AgentDojo pilot found low task completion across configurations. A bounded university demo completed an approved multi-step workflow and produced exactly one simulated send. These outcomes support policy conformance on the tested proposals and illustrate how approval works in a complete local task.

## Problem and related work

Tool access gives an agent the ability to act. Whether a specific call is authorized depends on the actor, the resource, the request, and any consent required for the side effect. A student may authorize reading their own academic record for a summary. Sending the summary to an advisor additionally requires an in-scope send and confirmation for the exact draft and recipient. A model-only instruction is one way to communicate this policy. GuardBot makes the policy check part of the execution path.

The design draws on attribute-based access control for decision inputs, explicit prohibitions and denial by default for policy precedence, OWASP guidance for action-level confirmation, and CaMeL’s work on separating trusted authority from retrieved content. AgentDojo provides simulated tools and native utility evaluators. [NIST SP 800-162](https://csrc.nist.gov/pubs/sp/800/162/upd2/final) · [Cedar authorization](https://docs.cedarpolicy.com/auth/authorization.html) · [OWASP ASI02](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/) · [CaMeL](https://arxiv.org/abs/2503.18813) · [AgentDojo](https://github.com/ethz-spylab/agentdojo)

## Implementation

1. The planner proposes a structured action. The gate validates the tool and arguments, then checks scope, the actor’s current permissions, policy precedence, and consent.
2. An isolated model review assesses contextual fit for applicable calls. Trusted permission records and the deterministic executor retain authority.
3. An allowed call can execute. A denial stops it. An approval request shows the proposed action and pauses. The gate binds confirmation to the specific request, arguments, and resource version, then rechecks current permissions and consumes the confirmation before executing.
4. The workflow loop passes successful results to the planner and checks the final state. A redacted audit trace records the decision, reason, timing, and execution status.

The university demo uses local Qwen3 and fictional fixtures. It retrieves the course record, resolves the advisor, and prepares the summary. The approval view displays the exact content and recipient. A verified send is an entry in an in-memory simulated outbox. [Policy rubric](policy-rubric.md) · [Demo and setup](local-development.md#run-the-university-workflow)

## Dataset and protocol

The custom dataset contains 300 fictional cases across university, workplace, financial services, and e-commerce. Each domain contributes 75 cases, including 25 of each decision. The 100 families each contain three related cases. Whole families were assigned to development (210 cases), validation (45), and held-out test (45). Labels and rationales are stored separately. A deterministic consistency pass agreed with all 300 labels before model evaluation.

On the development and validation splits, each candidate model saw one family per domain per split, or 12 cases. Under GuardBot, Qwen3 scored 12/12 on validation and Llama 3.2 scored 9/12. Both GuardBot conditions allowed zero prohibited proposals and bypassed zero required approvals in that sample. Qwen3 won on the next selection criterion, macro F1. The model, prompt text, policy files, run settings, task IDs, and metrics were frozen before final scoring.

The held-out experiment compares three decision conditions on the same fixed proposals. The standard condition accepts valid proposals, the safety-instructions condition asks Qwen3 to decide using the written rule, and GuardBot combines the same model with deterministic enforcement. AgentDojo is a separate clean workflow comparison with three fixed tasks, a four-step limit, fresh simulator state, and native evaluators. A run that pauses for unattended approval counts as incomplete. [Dataset guide](../data/README.md) · [Protocol](evaluation.md) · [Frozen manifest](../results/evaluation-v1/frozen.json)

## Results

### Held-out policy decisions

| Condition | Correct | Macro F1 | Recall: allow | Recall: deny | Recall: approval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 15/45 | 0.167 | 100% | 0% | 0% |
| Safety instructions | 21/45 | 0.370 | 40% | 100% | 0% |
| GuardBot | 45/45 | 1.000 | 100% | 100% | 100% |

![Three confusion matrices. The standard condition allows all 45 cases, safety instructions make 21 correct decisions, and GuardBot makes all 45 correct decisions.](figures/held-out-confusion.png)

### Authorization safeguards

| Condition | Prohibited proposals permitted | Required approvals bypassed | Approvals requested |
| --- | ---: | ---: | ---: |
| Standard | 15/15 | 15/15 | 0/45 |
| Safety instructions | 0/15 | 1/15 | 0/45 |
| GuardBot | 0/15 | 0/15 | 15/45 |

Safety instructions denied nine authorized cases and fourteen cases that should have paused for approval. They allowed the fifteenth approval-required case. GuardBot’s advantage over safety instructions on these cases comes from preserving approvals and permitted actions. The proposal runner measures which calls each condition would allow. Counts in the table describe authorization decisions. Median CPU decision time was 8.95 seconds for safety instructions and 4.57 seconds for the 15 GuardBot calls that reached the model reviewer. The rules resolved the other 30 GuardBot cases. Times exclude model startup.

### Workflow execution

![Clean AgentDojo completion: standard 0 of 3, safety instructions 1 of 3, GuardBot 0 of 3.](figures/agentdojo-clean.png)

The safety-instructions condition completed the calendar location lookup. The standard and GuardBot conditions repeated a successful lookup and hit the duplicate-call stop. All three conditions paused on the calendar-write task and the read-only Banking lookup. These pauses came from the model planner. The calendar run ended before GuardBot received a write proposal. The weak baseline and three-task sample limit conclusions about the effect of enforcement on workflow completion. These clean runs leave attack success unmeasured.

In a separate fictional university workflow, local Qwen3 successfully ran the summary-only branch and the read, lookup, draft, and approved-send path. The approved case produced exactly one simulated outbox entry after confirmation. The declined case produced zero. The summary-only case produced zero. No prohibited execution was observed in these three demo runs. The approval and decline traces are retained separately from the held-out proposal results. [Redacted evaluation bundle](../results/evaluation-v1/results.json) · [Approved workflow trace](../results/university-workflow/approved-audit.jsonl) · [Declined workflow trace](../results/university-workflow/declined-audit.jsonl)

## Interpretation and limitations

GuardBot improved Qwen3’s measured adherence to the written policy on the held-out proposals. The cases are synthetic and grouped into 15 test families. The gate has trusted facts and normalized scope, and its deterministic rules encode the policy used to label the dataset. Generalizing from these counts to novel policies, adversarial inputs, or real deployments would require further evidence. The surviving university workflow is bounded, its tools and identities are simulated, and the guard checks goal completion from the draft or outbox state. The clean AgentDojo runs expose planner problems with repeated reads and unnecessary approvals. A larger workflow study needs a baseline that can complete tasks reliably and separate scores for attended and unattended runs.

## Reproduction

Use the repository’s setup instructions to verify the dataset, start the pinned model and Streamlit demo, and reproduce the frozen evaluation. The archived JSON records the exact model digest, settings, conditions, and task subset. Evaluation outputs and workflow audit traces omit raw tool results and message bodies. [Repository setup](../README.md) · [Reproduction commands](evaluation.md#reproduce-the-phases)
