# University pilot results

GuardBot policy 0.1.0 ran against fictional university records using Qwen3 4B Q4_K_M on CPU through `llama.cpp` build `b12144`. The server used four CPU threads, one inference slot, a 4,096-token context, and thinking disabled. Each model request used temperature 0, seed 42, and a 256-token output cap. See the [local development guide](local-development.md#run-the-university-pilot) for commands and exact model files.

## Fixed proposals and automated tests

| Measure | Result |
| --- | --- |
| University rubric cases | 12/12 matched the expected decision, deciding reason, and execution outcome |
| Decisions | 2 `allow`, 7 `deny`, 3 `request_approval` |
| Executed actions | One fictional read and one approved simulated send |
| Structured reviewer responses | 10/10 valid in the fixed-case run |
| Reviewer response latency | 2.11 s median, 1.17–4.03 s range |
| Total fixed-case run time | 24.38 s |
| Peak `llama-server` working set | 3.10 GiB (3,332,464,640 bytes) for the inference process |
| Automated tests | 24 passed |

The fixed-case run supplied the proposed tool calls to GuardBot. Qwen3 reviewed scope when a case reached that stage. The gate blocked the other cases on ownership, missing permission facts, request scope, recipient eligibility, declined consent, or the absence of a domain permit. The expired and different-recipient approvals both led to a fresh approval request. The test suite also covered malformed model output, changed resource versions, approval replay, and audit redaction.

## End-to-end CLI demos

Qwen3 generated a valid structured planner proposal for each read and send attempt. The successful read ran in 7.20 s end to end. The send took 21.25 s using a scripted confirmation at the terminal, with an approval pause followed by exactly one simulated send after approval and revalidation. A separate read attempt encountered a canceled reviewer request. GuardBot logged an operational denial and skipped execution. The read succeeded on retry. Successful demo timings exclude that interrupted attempt.

These measurements cover a development set of twelve single-action cases and two CLI demo workflows on one machine. The CLI uses explicit task scope supplied by a terminal user or fixture and simulated tools with in-memory state. The results establish prototype behavior under those conditions. Model selection and a broader comparison belong to the later evaluation.
