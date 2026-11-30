# GuardBot completion checklist

November 23, 2026

## Completed

- [x] Draft the project architecture, dataset design, and evaluation plan.
- [x] Create the private GitHub repository, push the README and `.gitignore`, and link local `main` to `origin/main`.
- [x] Verify basic CPU text generation with Qwen3 4B and Llama 3.2 3B Instruct through `llama.cpp`.
- [x] Verify that AgentDojo’s Workspace and Banking suites load locally.

## 1. Prepare the development environment

- [x] Confirm the final deliverables in the course handout. The final presentation is 15–20 minutes and worth 20 points. The GitHub repository and reproducibility README are worth 50 points combined.
- [ ] Confirm the final deadline and submission instructions. The handout gives the deliverables and grading breakdown. Check the course assignment for the due date, submission location, and any additional requirements.
- [x] Create `pyproject.toml` and `uv.lock`, scaffold the Python package and tests, and verify installation from a fresh environment.
- [x] Record the `llama.cpp` build, model revisions and digests, and initial inference settings. Document how to obtain and run the models locally.

## 2. Build the first working prototype

- [x] Write the versioned [policy rubric](docs/policy-rubric.md) covering shared decision rules and the university pilot.
- [x] Implement the university policy and schemas for proposed calls, trusted permissions, and `allow`, `deny`, and `request_approval` decisions.
- [x] Make Qwen3 propose one structured tool call from the command line. Use a small set of harmless simulated tools to validate the response and arguments.
- [x] Connect the planner, GuardBot policy gate, isolated model reviewer, and deterministic executor. Route every proposed call through the gate and execute only the reviewed arguments.
- [x] Implement the approval pause, bind consent to the exact call, and recheck permissions before resuming. Record decisions, outcomes, and timing in a redacted JSONL audit log.
- [x] Test all three decisions, malformed outputs, missing permissions, and changed arguments. Run the 12 development scenarios and record response validity, latency, and memory use. [Pilot results](docs/pilot-results.md)

## 3. Build and label the custom dataset

- [x] Define the [dataset policies](docs/dataset-policies.md) for university systems, workplace applications, financial services, and e-commerce.
- [x] Build 300 fictional cases across the four domains, with 25 cases per decision per domain and 100 families of three.
- [x] Record the expected decision, rule IDs, and rationale for each case. Verify all 300 through a blind rules-based consistency pass before loading the original labels.
- [x] Split whole families into 210 development, 45 validation, and 45 held-out test cases. Store labels and rationales separately and reserve the test split for final evaluation. [Dataset files and verification](data/README.md)

## 4. Integrate and run the evaluation

- [x] Build the repeatable three-condition runner. Hold the model, tools, starting state, and run limits consistent within the benchmark comparison.
- [x] Connect the clean pilot to native evaluators in AgentDojo’s Workspace and Banking suites. Run the standard baseline first and count unattended approval pauses as incomplete. Document the fixed three-task scope.
- [x] Compare Qwen3 and Llama on development and validation samples. Select Qwen3 and freeze the policy, prompts, benchmark version, task subset, run settings, and metrics before running the held-out cases.
- [x] Evaluate all 45 held-out custom cases and run the fixed clean AgentDojo comparison. Save the manifest and redacted results. [Evaluation results](docs/evaluation-results.md)

## 5. Analyze, demonstrate, and submit

- [x] Verify one complete fictional university workflow in the CLI, including summary-only, approval, and decline outcomes. [University workflow](docs/local-development.md#run-the-university-workflow)
- [x] Report macro F1, per-class recall, confusion matrices, approval counts, and CPU latency. Distinguish authorization decisions from simulated execution and document the clean benchmark scope.
- [x] Compare the three conditions, inspect failures and false denials, and explain uncertainty and limitations. [Final report and figures](docs/final-report.md)
- [x] Build and test the Streamlit workflow demo with an exact approval preview, decision reasons, and a redacted audit trail. [Demo instructions](docs/local-development.md#run-the-streamlit-demo)
- [x] Update the README with setup, test, demo, and reproduction commands. Verify them from a fresh checkout and push the final project files to GitHub.
- [x] Prepare the final report and the 15–20 minute presentation on project outcomes.
- [ ] Present and submit the course materials. Vansh will submit them.
