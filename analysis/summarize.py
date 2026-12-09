"""
Reads run_summary.json files from multiple agent runs and produces:

  1. ablation_table.json  — A0 vs A1 vs A2 comparison (success, tokens, attempts, wall time)
  2. ablation_table.txt   — pretty-printed ASCII table for copy-paste into slides
  3. failure_breakdown.json — failure class counts across all runs

Usage:
    python summarize.py --runs-dir /tmp/qfbench_local_test --out-dir /tmp/qfbench_analysis

    --runs-dir expects a directory whose immediate subdirectories are named by mode
    (a0/, a1/, a2/) and each contain a run_summary.json.

    For multi-task runs, pass --runs-dir pointing at a directory structured as:
        <runs-dir>/<task-id>/<mode>/run_summary.json
    and add --multi-task.
"""

import argparse
import json
import pathlib
from collections import defaultdict


MODES = ["a0", "a1", "a2"]
MODE_LABELS = {
    "a0": "A0 One-shot",
    "a1": "A1 Exec-Repair",
    "a2": "A2 Struct-Debug",
}


def load_summaries_flat(runs_dir: pathlib.Path):
    """Load summaries from <runs-dir>/<mode>/run_summary.json."""
    rows = []
    for mode in MODES:
        p = runs_dir / mode / "run_summary.json"
        if p.exists():
            s = json.loads(p.read_text())
            s["mode"] = mode
            rows.append(s)
    return rows


def load_summaries_multi(runs_dir: pathlib.Path):
    """Load summaries from <runs-dir>/<task-id>/<mode>/run_summary.json."""
    rows = []
    for task_dir in sorted(runs_dir.iterdir()):
        if not task_dir.is_dir():
            continue
        for mode in MODES:
            p = task_dir / mode / "run_summary.json"
            if p.exists():
                s = json.loads(p.read_text())
                s["mode"] = mode
                s["task_id"] = task_dir.name
                rows.append(s)
    return rows


def build_ablation_table(rows: list[dict]) -> list[dict]:
    """Aggregate per-mode stats."""
    from collections import defaultdict
    buckets: dict[str, list] = defaultdict(list)
    for r in rows:
        buckets[r["mode"]].append(r)

    table = []
    for mode in MODES:
        runs = buckets.get(mode, [])
        if not runs:
            continue
        n = len(runs)
        successes = sum(1 for r in runs if r.get("success"))
        table.append({
            "mode": mode,
            "label": MODE_LABELS[mode],
            "n_runs": n,
            "success_rate": round(successes / n, 3),
            "avg_attempts": round(sum(r.get("num_attempts", 1) for r in runs) / n, 2),
            "avg_total_tokens": round(sum(r.get("total_tokens", 0) for r in runs) / n),
            "avg_wall_sec": round(sum(r.get("total_wall_sec", 0) for r in runs) / n, 1),
        })
    return table


def build_failure_breakdown(rows: list[dict]) -> dict:
    counts: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        mode = r.get("mode", "?")
        for fc in r.get("failure_classes_seen", []):
            counts[mode][fc] += 1
    return {m: dict(v) for m, v in counts.items()}


def render_ascii_table(table: list[dict]) -> str:
    headers = ["Mode", "N", "Pass@1", "Avg Attempts", "Avg Tokens", "Avg Wall(s)"]
    rows = []
    for t in table:
        rows.append([
            t["label"],
            str(t["n_runs"]),
            f"{t['success_rate']*100:.1f}%",
            str(t["avg_attempts"]),
            str(t["avg_total_tokens"]),
            str(t["avg_wall_sec"]),
        ])

    widths = [max(len(h), max((len(r[i]) for r in rows), default=0))
              for i, h in enumerate(headers)]
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in widths) + " |"

    lines = [sep, fmt.format(*headers), sep]
    for row in rows:
        lines.append(fmt.format(*row))
    lines.append(sep)
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="Summarize agent run results into ablation table")
    p.add_argument("--runs-dir", required=True, help="Directory containing run outputs")
    p.add_argument("--out-dir", required=True, help="Where to write analysis outputs")
    p.add_argument("--multi-task", action="store_true",
                   help="Expect <runs-dir>/<task-id>/<mode>/run_summary.json structure")
    args = p.parse_args()

    runs_dir = pathlib.Path(args.runs_dir)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = load_summaries_multi(runs_dir) if args.multi_task else load_summaries_flat(runs_dir)

    if not rows:
        print(f"[summarize] No run_summary.json files found under {runs_dir}")
        print("[summarize] Run the agent first:  bash baselines/agent/run_local.sh")
        return

    ablation = build_ablation_table(rows)
    failure_breakdown = build_failure_breakdown(rows)

    (out_dir / "ablation_table.json").write_text(json.dumps(ablation, indent=2))
    (out_dir / "failure_breakdown.json").write_text(json.dumps(failure_breakdown, indent=2))

    ascii_table = render_ascii_table(ablation)
    (out_dir / "ablation_table.txt").write_text(ascii_table)

    print("\n=== ABLATION TABLE ===")
    print(ascii_table)

    print("\n=== FAILURE BREAKDOWN BY MODE ===")
    for mode, counts in failure_breakdown.items():
        print(f"  {MODE_LABELS.get(mode, mode)}: {counts}")

    print(f"\n[summarize] Outputs written to {out_dir}/")
    print(f"  ablation_table.json")
    print(f"  ablation_table.txt")
    print(f"  failure_breakdown.json")
    print(f"\n[summarize] Open the dashboard to visualize:")
    print(f"  Open baselines/analysis/dashboard.html in your browser,")
    print(f"  then load the files from {out_dir}/")


if __name__ == "__main__":
    main()
