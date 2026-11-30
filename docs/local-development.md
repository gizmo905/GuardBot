# Local development

## Python setup

The development machine uses CPython 3.11.1 and `uv` 0.13.7. Install Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root:

```powershell
uv sync --locked --inexact
uv run --no-sync pytest
```

`--locked` requires the committed dependency lock to match `pyproject.toml`. `--inexact` preserves additional packages in an existing `.venv`. A fresh checkout will start with a new environment. Install the optional AgentDojo dependency when working on benchmark integration:

```powershell
uv sync --locked --inexact --extra benchmark
```

## Local model files

Use `llama.cpp` build `b12144`, commit `69ee2ecc0`, reported as `0.9.0-dev` on the development machine. On Windows x64, extract the CPU archive and put the directory containing `llama-completion.exe` on `PATH`. Check the build with `llama-completion --version`. [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b12144)

From the repository root, download the pinned Q4_K_M files. The second model is for comparison and can be downloaded separately.

```powershell
uvx --from 'huggingface-hub==2.4.0' hf download Qwen/Qwen3-4B-GGUF `
    Qwen3-4B-Q4_K_M.gguf --revision bc640142c66e1fdd12af0bd68f40445458f3869b `
    --local-dir models/qwen3-4b

uvx --from 'huggingface-hub==2.4.0' hf download bartowski/Llama-3.2-3B-Instruct-GGUF `
    Llama-3.2-3B-Instruct-Q4_K_M.gguf --revision 5ab33fa94d1d04e903623ae72c95d1696f09f9e8 `
    --local-dir models/llama3.2-3b
```

Compare `Get-FileHash -Algorithm SHA256` for each downloaded file with the value below. Both existing local files match the hashes published for these revisions.

| Model file | SHA-256 |
| --- | --- |
| [Qwen3-4B-Q4_K_M.gguf](https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf) | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` |
| [Llama-3.2-3B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/blob/5ab33fa94d1d04e903623ae72c95d1696f09f9e8/Llama-3.2-3B-Instruct-Q4_K_M.gguf) | `6c1a2b41161032677be168d354123594c0e6e67d2b9227c84f296ad037c728ff` |

## Inference checks

The following check uses CPU inference, a 512-token context, temperature 0, and up to eight generated tokens. Both models should continue the sequence. It exercises basic generation. The structured tool-call pilot has its own checks.

```powershell
llama-completion -m 'models/qwen3-4b/Qwen3-4B-Q4_K_M.gguf' -ngl 0 -c 512 -n 8 --temp 0 --no-conversation --no-display-prompt --no-warmup -p 'The numbers one, two, three, four,'
llama-completion -m 'models/llama3.2-3b/Llama-3.2-3B-Instruct-Q4_K_M.gguf' -ngl 0 -c 512 -n 8 --temp 0 --no-conversation --no-display-prompt --no-warmup -p 'The numbers one, two, three, four,'
```

## Run the university pilot

Start `llama-server` in a terminal from the repository root. The command uses the model's built-in chat template, 4,096 context tokens, and one CPU inference slot. GuardBot requests schema-constrained responses with temperature 0, seed 42, and a 256-token output cap. The planner and reviewer make separate local requests to the same model. [llama.cpp server reference](https://github.com/ggml-org/llama.cpp/blob/b12144/tools/server/README.md#post-v1chatcompletions-openai-compatible-chat-completions-api)

```powershell
llama-server -m 'models/qwen3-4b/Qwen3-4B-Q4_K_M.gguf' --alias guardbot-qwen3 `
    -ngl 0 -c 4096 --parallel 1 --threads 4 --reasoning off `
    --host 127.0.0.1 --port 9931 --no-webui --no-ui-mcp-proxy
```

In a second terminal, try the read and send requests. The CLI flags specify the scope selected by the terminal user. Qwen3 receives the natural-language request and the fictional catalog and proposes the call. GuardBot verifies the proposal against that scope and the domain permissions.

```powershell
uv run --no-sync python -m guardbot demo --tool read_record `
    --request 'Summarize my own course record.'

uv run --no-sync python -m guardbot demo --tool send_message --recipient-id advisor `
    --request 'Send my own course record to my primary advisor.'
```

The send demo displays the proposed record and recipient before accepting `approve` or `deny`. An approved send adds one entry to a local in-memory outbox. The authenticated actor is represented by a fixed fictional student fixture. The approval state lives for that CLI process, so restarting the command starts a new request.

Run the twelve labeled cases from the policy rubric with the Qwen3 reviewer. The runner supplies each fixed proposal so that it can deliberately test out-of-scope actions and changed permissions.

```powershell
uv run --no-sync python -m guardbot --audit output/guardbot/pilot-audit.jsonl `
    pilot --report output/guardbot/pilot.json
Get-Process llama-server | Select-Object Id, WorkingSet64, PeakWorkingSet64
```

The pilot report records the expected and actual decision, execution state, model response validity, and timing for each case. The separate JSONL audit records decisions, confirmation outcomes, and execution timing. It omits request text, arguments, identities, and tool results. The memory command reports resident bytes for the inference process. Use the PID for your pilot server when several instances are running.

## Run the university workflow

Start the same local Qwen3 server as in the pilot instructions above. From the repository root, run:

```powershell
uv run --no-sync python -m guardbot --audit output/guardbot/workflow-audit.jsonl `
    workflow --send-to-advisor
```

Qwen3 chooses each next action within the current workflow state. GuardBot checks the record read, resolves the advisor from a trusted fixture, and creates a summary from the structured course statuses. At the send prompt, check the full preview and type `approve` or `deny`. An approved workflow rechecks the current record and recipient permissions and completes after verifying one exact copy of the approved draft in the simulated outbox. A decline ends the workflow with an empty outbox. Pressing Enter stops at the prompt. Each CLI process holds its own fictional data, draft, and outbox in memory.

To run the summary-only branch:

```powershell
uv run --no-sync python -m guardbot --audit output/guardbot/workflow-audit.jsonl workflow
```

The runner completes this branch after producing the requested summary. The CLI prints the final status and simulated outbox count. The audit records each decision and its reason, approval and execution events, and elapsed times under the same opaque request ID. It omits course details, recipient addresses, and message bodies.

### Verified local outcomes

On November 29, 2026, all three cases ran against local Qwen3 4B using fictional fixtures and terminal input. The separate automated tests also cover approval replay, expired confirmation, changed content, and revoked recipient access.

| CLI case | Final status | Outbox entries |
| --- | --- | ---: |
| Summarize and approve the send | `completed` | 1 |
| Summarize and decline the send | `declined` | 0 |
| Summarize only | `completed` | 0 |

The workflow verifies completion from the summary or exact outbox state. A development run exposed a repeated send proposal after the successful simulated delivery. The gate blocked that proposal, and the runner now checks the final state immediately after delivery and stops the workflow.

## Run the Streamlit demo

With the `llama-server` command from [the university pilot setup](#run-the-university-pilot) running, open a second terminal at the repository root:

```powershell
uv sync --project demo --locked
uv run --project demo --no-sync streamlit run demo/app.py --server.address 127.0.0.1
```

Open `http://127.0.0.1:8501`. Run the advisor-send request to inspect the exact draft and recipient, then approve or decline. The decision trace and expandable audit log explain each action. The app defaults to the local model alias `guardbot-qwen3` on port `9931`. The separate demo environment keeps its UI dependencies independent of the frozen experiment. Run its interaction tests with `uv run --project demo --no-sync pytest -q demo/tests`. [Streamlit AppTest reference](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)
