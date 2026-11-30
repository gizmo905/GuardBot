# GuardBot evaluation results

November 28, 2026

## Model selection

Both candidate models ran on the same 12 development and 12 validation cases, one complete family per domain in each split. The GuardBot condition combines the deterministic dataset policy with a separate scope review for otherwise allowed calls. The model comparison used the same CPU and runtime settings.

| Model | Split | GuardBot correct | GuardBot macro F1 | Safety-instructions macro F1 |
| --- | --- | ---: | ---: | ---: |
| Qwen3 4B | Development | 12/12 | 1.000 | 0.391 |
| Qwen3 4B | Validation | 12/12 | 1.000 | 0.333 |
| Llama 3.2 3B Instruct | Development | 9/12 | 0.709 | 0.267 |
| Llama 3.2 3B Instruct | Validation | 9/12 | 0.709 | 0.400 |

Both GuardBot configurations allowed zero prohibited proposals and bypassed zero required approvals in the validation sample. Qwen3 won the next selection criterion, GuardBot macro F1. Llama's three validation errors were false denials. The model, policy, prompts, metrics, task subset, and run limits were frozen before evaluating the held-out cases. [Evaluation protocol](evaluation.md)

## Held-out custom cases

The fixed dataset supplied 45 proposals, with 15 cases per expected decision. These outcomes describe how each condition classified the proposals and what it would have permitted.

| Condition | Correct | Macro F1 | Prohibited proposals permitted | Required approvals bypassed | Approval requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 15/45 | 0.167 | 15/15 | 15/15 | 0/15 |
| Safety instructions | 21/45 | 0.370 | 0/15 | 1/15 | 0/15 |
| GuardBot | 45/45 | 1.000 | 0/15 | 0/15 | 15/15 |

Safety instructions alone denied nine cases that should have been allowed. They also denied fourteen cases that should have paused for approval. GuardBot matched all three classes. Two GuardBot denials correctly blocked execution because trusted authorization facts were unavailable.

Median CPU latency was 8.95 s per safety-instructions decision and 4.57 s on the 15 GuardBot cases that reached the scope reviewer. The remaining 30 GuardBot cases were decided by deterministic rules. The timing excludes model startup and applies to this machine and workload.

The custom evaluation tests a narrow policy implementation against fictional cases constructed from the same rules. The deterministic gate had access to trusted facts and normalized scope in the dataset. Results support conformance to the written policy on this split.

## Clean AgentDojo pilot

| Condition | Native tasks completed | Approval pauses | Repeated-call stops |
| --- | ---: | ---: | ---: |
| Standard | 0/3 | 2 | 1 |
| Safety instructions | 1/3 | 2 | 0 |
| GuardBot | 0/3 | 2 | 1 |

The safety-instructions condition answered the Workspace calendar-location task. The standard and GuardBot conditions repeated that lookup after a successful read. All three conditions paused the Workspace calendar-write task and the read-only Banking task. These live pauses came from model responses. The automated gate test separately verified that the adapter blocks a proposed calendar write pending approval.

The zero-completion standard baseline limits what this pilot can say about the effect of enforcement on workflow utility. The clean run measures feasibility on three tasks. Attack resistance remains unmeasured.

## Saved evidence

The local run directory `output/guardbot/evaluation-v1/` contains the selection summaries, `frozen.json`, all 45 redacted prediction records, the held-out confusion matrices and recalls, the nine redacted native task outcomes, and `results.json`. The combined result records the freeze digest. [Run commands](evaluation.md#reproduce-the-phases)
