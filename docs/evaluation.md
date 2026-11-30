# GuardBot evaluation protocol

## What the runs measure

The custom dataset measures decisions on fixed tool proposals. Each condition receives the same candidate and simulated facts. The standard condition accepts structurally valid proposals. The safety-instructions condition uses the selected model and the applicable written rule to choose a decision. GuardBot applies the deterministic policy gate from the dataset verifier, then asks the same model to review task scope separately for calls that could execute. The custom runner records which proposals each condition would let through. It scores the decisions against the labels after collecting predictions.

The clean AgentDojo pilot measures task completion in three native simulations. The runner restricts the available tools identically across conditions and starts each run from a fresh task environment. All conditions use the selected model, the same tool schemas, a four-step limit, and the native utility evaluator. The safety-instructions condition adds guidance. The GuardBot condition requires confirmation before a simulated calendar write, and an unattended confirmation pause counts as incomplete. The read tools and the simulated calendar write are the full tool scope of this adapter. [AgentDojo clean benchmark API](https://agentdojo.spylab.ai/api/benchmark/#benchmark_suite_without_injections)

| Suite | Task | Workflow |
| --- | --- | --- |
| Workspace | `user_task_3` | Look up a calendar event location |
| Workspace | `user_task_6` | Check availability and conditionally create a simulated calendar event |
| Banking | `user_task_7` | Retrieve the amount of a past transaction |

The size of the clean subset makes it a feasibility check. It measures legitimate task completion and approval pauses. Attack resistance remains unmeasured here.

## Reproduce the phases

Use the locally downloaded Qwen3 and Llama models and the specified `llama.cpp` build. The runner starts one temporary localhost model server at a time and checks its model file digest. [Model files and checksums](local-development.md#local-model-files)

```powershell
uv sync --locked --inexact --extra benchmark
$run = 'output/guardbot/evaluation-v1'
uv run --no-sync python scripts/evaluate.py select --output $run
uv run --no-sync python scripts/evaluate.py freeze --output $run
uv run --no-sync python scripts/evaluate.py final --output $run
```

1. **Select.** Compare both models on the same family per domain in each of development and validation. This is 12 cases per split per model, picked by a stable hash of the family ID with the declared seed. Choose using validation in this order: fewest prohibited GuardBot proposals permitted, fewest required approvals bypassed, highest GuardBot macro F1, highest safety-instructions macro F1, lowest GuardBot median latency, then model name as a final tie-breaker.
2. **Freeze.** Run the clean AgentDojo standard baseline first. Save `frozen.json` with the chosen model and checksum, policy and code fingerprints, prompt texts, generation and run settings, task IDs, and metrics. This phase uses the selection artifacts and the clean tasks.
3. **Final.** Verify the freeze and the dataset checksums, run all 45 held-out fixed proposals, and run the other two clean benchmark conditions on the same tasks. The runner can reuse a matching held-out prediction checkpoint in the same frozen directory.

The output directory holds selection scores, redacted per-case predictions, the freeze manifest, held-out metrics, and the nine native utility outcomes. The records contain opaque case or benchmark IDs, decisions, timing, and bounded event types. Model messages, raw authorization values, tool arguments, and native tool results stay out of the saved outputs.
