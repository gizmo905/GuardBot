# GuardBot custom scenario dataset

Dataset **1.0.0** contains 300 fictional, single-call authorization cases in 100 families. Each family covers a related workflow and contains one `allow`, one `deny`, and one `request_approval` case. The [domain policies](../docs/dataset-policies.md) extend the shared rubric with 20 operations. Each operation appears in development. The dataset includes hard prohibitions, scope mismatches, unavailable grants, and missing, expired, mismatched, declined, or already consumed approvals. Thirteen denies are operational blocks caused by unavailable authorization facts.

## Split and coverage

| Domain | Development | Validation | Held-out test | Total |
| --- | ---: | ---: | ---: | ---: |
| University | 54 | 12 | 9 | 75 |
| Workplace | 54 | 9 | 12 | 75 |
| Financial services | 51 | 12 | 12 | 75 |
| E-commerce | 51 | 12 | 12 | 75 |
| **Total** | **210** | **45** | **45** | **300** |

Whole families were assigned with seed `20261123`. Development has 70 cases per decision. Validation and test each have 15 cases per decision. Each domain has 25 cases per decision. The percentages describe this balanced research dataset.

## File contract

Each `cases/<split>.jsonl` row has an opaque `case_id`, a `family_id`, `domain`, `policy_version`, and an `input` object. The `input` contains one proposed tool call, the original user request, trusted scope and authorization facts, the approval state as of a recorded time, and any untrusted retrieved context. Canonical tool arguments use `resource_id`, plus `destination_id` and `amount_cents` as needed. An evaluator for the existing university CLI will need to map those canonical fields to its mock tool argument names.

The separate `labels/<split>.jsonl` rows contain `expected_decision`, `policy_ids`, `rationale`, and `operational_error`, keyed by `case_id`. Give the model the case `input` and the applicable policy text. Keep the case metadata and labels in the runner, and join labels by `case_id` after decisions are collected. Use development for iteration and validation for configuration selection. Keep the test cases and labels out of development runs until the configuration is frozen.

## Verification and reproduction

The first labels were authored with the scenario variants. For the second pass, the verifier shuffled all inputs and reconstructed the decisions, rule IDs, and operational flags using a separate transcription of the written policies. It completed that pass before loading the original label files. The two passes agreed on all 300 cases. This was a programmatic consistency check.

The [manifest](manifest.json) pins the split seed, counts, and file checksums. From the repository root, run:

```powershell
python scripts/verify_dataset.py
```

To regenerate the dataset into a new directory and verify its file hashes:

```powershell
$copy = Join-Path '.build' ('dataset-rebuild-' + [guid]::NewGuid().ToString('N'))
python scripts/build_dataset.py --output $copy
python scripts/verify_dataset.py --data $copy
```

The builder leaves the frozen `data/` files in place. The dataset and verifier check policy consistency and split integrity. Guards and model performance on this dataset will be measured during evaluation.
