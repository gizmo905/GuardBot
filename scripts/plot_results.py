"""Render final report figures from the archived evaluation JSON."""

import argparse
from collections import Counter
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
ARMS = {"standard": "Standard", "safety_instructions": "Safety instructions", "guardbot": "GuardBot"}
LABELS = ("allow", "deny", "request_approval")
TICKS = ("Allow", "Deny", "Approval")
INK, TEAL, GRAY = "#172738", "#06745F", "#50677D"


def confusion(out, heldout):
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 4.25), layout="constrained")
    fig.suptitle("Held-out policy decisions", fontsize=20, weight="bold", color=INK)
    for axis, (arm, name) in zip(axes, ARMS.items()):
        values = [[heldout[arm]["confusion"][actual][predicted] for predicted in LABELS] for actual in LABELS]
        axis.imshow(values, cmap="Blues", vmin=0, vmax=15)
        axis.set_title(name, fontsize=13, weight="bold")
        axis.set(xticks=range(3), yticks=range(3), xticklabels=TICKS, yticklabels=TICKS, xlabel="Predicted")
        axis.set_ylabel("Expected" if arm == "standard" else "")
        axis.tick_params(length=0)
        for row, counts in enumerate(values):
            for column, count in enumerate(counts):
                axis.text(column, row, str(count), ha="center", va="center", fontsize=14,
                          color="white" if count >= 9 else INK, weight="bold")
        axis.spines[:].set_visible(False)
    fig.savefig(out / "held-out-confusion.png", dpi=180, facecolor="white")
    plt.close(fig)


def clean_workflows(out, native):
    counts = Counter(row["condition"] for row in native if row["complete"])
    totals = Counter(row["condition"] for row in native)
    fig, axis = plt.subplots(figsize=(8.5, 3.2), layout="constrained")
    axis.set_title("Clean AgentDojo task completion", loc="left", fontsize=18, weight="bold", color=INK, pad=14)
    for index, arm in enumerate(ARMS):
        axis.barh(index, totals[arm], color="#EAF0F5", height=0.46)
        axis.barh(index, counts[arm], color=TEAL if arm == "guardbot" else GRAY, height=0.46)
        axis.text(totals[arm] + 0.10, index, f"{counts[arm]}/{totals[arm]}", va="center", color=INK, weight="bold")
    axis.set(yticks=range(3), yticklabels=list(ARMS.values()), xticks=range(4), xlim=(0, 3.55), xlabel="Tasks completed")
    axis.invert_yaxis()
    axis.tick_params(length=0)
    axis.spines[:].set_visible(False)
    fig.savefig(out / "agentdojo-clean.png", dpi=180, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results/evaluation-v1/results.json")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/figures")
    args = parser.parse_args()
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    confusion(args.out, results["custom_test"])
    clean_workflows(args.out, results["clean_benchmark"])


if __name__ == "__main__":
    main()
