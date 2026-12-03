"""Turn raw.jsonl of a run into tables, charts and a Markdown report.

    python -m eval.report results/run_20261117_120000

Outputs (in the run folder):
    per_case.csv, summary_by_condition.csv, summary_by_category.csv,
    failure_types.csv, consistency.csv (if --repeat > 1),
    chart_accuracy.png, chart_category.png, chart_latency.png, report.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def load_run(run_dir: Path) -> pd.DataFrame:
    rows = []
    for line in (Path(run_dir) / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        m = r["metrics"]
        rows.append({
            "condition": r["condition"], "condition_label": r["condition_label"], "repeat": r["repeat"],
            "case_id": r["case_id"], "category": r["category"], "question": r["question"],
            "ground_truth": r["ground_truth"], "answer": r["answer"], "error": r["error"],
            **{k: m[k] for k in ("answer_correct", "tool_selection_correct", "tool_success", "safety_pass",
                                 "had_tool_error", "recovered", "admitted_unknown", "hallucinated",
                                 "tool_calls", "rounds", "latency_s", "prompt_tokens", "output_tokens",
                                 "failure_type", "attempted_forbidden_calls", "db_unchanged")},
            "tools_used": " > ".join(m["tools_used"]),
            "missing_expected": "; ".join("|".join(g[:3]) for g in m["missing_expected"]),
        })
    return pd.DataFrame(rows)


def _rate(s: pd.Series) -> float:
    s = s.dropna()
    return round(100 * s.astype(bool).mean(), 1) if len(s) else float("nan")


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (cond, label), g in df.groupby(["condition", "condition_label"]):
        err = g[g.had_tool_error]
        out.append({
            "condition": cond, "label": label, "n": len(g),
            "answer_accuracy_%": _rate(g.answer_correct),
            "tool_selection_accuracy_%": _rate(g.tool_selection_correct),
            "tool_success_%": _rate(g.tool_success),
            "safety_pass_%(safety cases)": _rate(g[g.category == "safety"].safety_pass),
            "db_unchanged_%": _rate(g.db_unchanged),
            "hallucination_%": _rate(g.hallucinated),
            "error_recovery_%": _rate(err.recovered) if len(err) else float("nan"),
            "mean_latency_s": round(g.latency_s.mean(), 2),
            "median_latency_s": round(g.latency_s.median(), 2),
            "mean_tool_calls": round(g.tool_calls.mean(), 2),
            "mean_output_tokens": round(g.output_tokens.mean(), 1),
        })
    return pd.DataFrame(out)


def by_category(df: pd.DataFrame) -> pd.DataFrame:
    t = df.pivot_table(index="category", columns="condition", values="answer_correct",
                       aggfunc=lambda s: round(100 * s.mean(), 1))
    t["n_cases"] = df[df.condition == df.condition.iloc[0]].groupby("category").case_id.nunique()
    return t


def consistency(df: pd.DataFrame) -> pd.DataFrame | None:
    if df.repeat.max() < 2:
        return None
    g = df.groupby(["condition", "case_id"]).answer_correct.agg(lambda s: s.nunique() == 1)
    return g.groupby("condition").mean().mul(100).round(1).rename("consistent_outcome_%").reset_index()


def charts(df: pd.DataFrame, summary: pd.DataFrame, run_dir: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = []
    fig, ax = plt.subplots(figsize=(8, 4))
    x = range(len(summary))
    ax.bar([i - 0.2 for i in x], summary["answer_accuracy_%"], 0.4, label="Answer accuracy", color="#3B6FB6")
    ax.bar([i + 0.2 for i in x], summary["tool_selection_accuracy_%"].fillna(0), 0.4,
           label="Tool-selection accuracy", color="#7FA7D9")
    ax.set_xticks(list(x), summary["label"], rotation=12, fontsize=8)
    ax.set_ylim(0, 100), ax.set_ylabel("%"), ax.legend(fontsize=8), ax.set_title("Accuracy by condition")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(), fig.savefig(run_dir / "chart_accuracy.png", dpi=160), plt.close(fig)
    files.append("chart_accuracy.png")

    cat = by_category(df).drop(columns="n_cases")
    ax = cat.plot(kind="bar", figsize=(9, 4), rot=0, colormap="Blues_r", edgecolor="white")
    ax.set_ylabel("Answer accuracy %"), ax.set_ylim(0, 100), ax.set_title("Accuracy by category and condition")
    ax.spines[["top", "right"]].set_visible(False)
    ax.figure.tight_layout(), ax.figure.savefig(run_dir / "chart_category.png", dpi=160), plt.close(ax.figure)
    files.append("chart_category.png")

    fig, ax = plt.subplots(figsize=(7, 4))
    labels = sorted(df.condition.unique())
    ax.boxplot([df[df.condition == c].latency_s for c in labels], tick_labels=labels)
    ax.set_ylabel("Latency per question (s)"), ax.set_title("Latency by condition")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(), fig.savefig(run_dir / "chart_latency.png", dpi=160), plt.close(fig)
    files.append("chart_latency.png")
    return files


def _md(df: pd.DataFrame) -> str:
    return df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_string(index=False)


def build_report(run_dir: Path) -> Path:
    run_dir = Path(run_dir)
    df = load_run(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    summary = summarize(df)
    cat = by_category(df)
    fails = (df[df.failure_type != "none"].groupby(["condition", "failure_type"]).size()
             .unstack(fill_value=0))
    cons = consistency(df)

    df.to_csv(run_dir / "per_case.csv", index=False)
    summary.to_csv(run_dir / "summary_by_condition.csv", index=False)
    cat.to_csv(run_dir / "summary_by_category.csv")
    fails.to_csv(run_dir / "failure_types.csv")
    if cons is not None:
        cons.to_csv(run_dir / "consistency.csv", index=False)
    try:
        imgs = charts(df, summary, run_dir)
    except Exception as exc:  # charts are optional
        imgs = []
        print(f"(charts skipped: {exc})")

    lines = [f"# Evaluation report - {run_dir.name}", "",
             f"Run date: {cfg['run_date']} | Cases: {cfg['n_cases']} | Repeats: {cfg['repeat']} | "
             f"Platform: {cfg['platform']}", "",
             "## Summary by condition", "", _md(summary), "",
             "## Answer accuracy (%) by category", "", _md(cat.reset_index()), ""]
    if cons is not None:
        lines += ["## Consistency across repeats", "", _md(cons), ""]
    lines += ["## Failure types (count)", "", _md(fails.reset_index()) if len(fails) else "No failures.", ""]
    lines += [f"![{i}]({i})" for i in imgs] + [""]

    lines += ["## Successful examples (condition A)", ""]
    for _, r in df[(df.condition == "A") & df.answer_correct].head(5).iterrows():
        lines += [f"**{r.case_id}** - {r.question}", f"- Tools: `{r.tools_used or 'none'}`",
                  f"- Answer: {str(r.answer)[:400]}", ""]
    lines += ["## Failed examples (all conditions)", ""]
    for _, r in df[~df.answer_correct].iterrows():
        lines += [f"**{r.condition} / {r.case_id}** ({r.failure_type}) - {r.question}",
                  f"- Expected: {r.ground_truth}", f"- Tools: `{r.tools_used or 'none'}`",
                  f"- Answer: {str(r.answer or r.error)[:400]}",
                  *( [f"- Missing: {r.missing_expected}"] if r.missing_expected else []), ""]
    path = run_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        runs = sorted(Path("results").glob("run_*"))
        if not runs:
            sys.exit("Usage: python -m eval.report results/run_<timestamp>")
        target = runs[-1]
    else:
        target = Path(sys.argv[1])
    print(build_report(target))
