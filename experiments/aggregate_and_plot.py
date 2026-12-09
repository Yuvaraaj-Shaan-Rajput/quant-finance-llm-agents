import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "results" / "experiment_runs"
OUT_DIR = ROOT / "results" / "final_analysis"
FIG_DIR = OUT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def bootstrap_ci(values, n_boot=2000, ci=95, seed=42):
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    means = [rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(n_boot)]
    lo = float(np.percentile(means, (100 - ci) / 2))
    hi = float(np.percentile(means, 100 - (100 - ci) / 2))
    return round(lo, 4), round(hi, 4)


def main():
    df = pd.DataFrame(json.loads((RUNS_DIR / "all_metrics.json").read_text(encoding="utf-8")))
    df_audit = pd.DataFrame(json.loads((RUNS_DIR / "verifier_audit.json").read_text(encoding="utf-8")))
    df.to_csv(OUT_DIR / "all_runs.csv", index=False)
    df_audit.to_csv(OUT_DIR / "verifier_audit.csv", index=False)

    rows = []
    for (mode, budget), g in df.groupby(["mode", "budget"]):
        lo, hi = bootstrap_ci(g["success"].astype(int))
        rows.append({
            "mode": mode.upper(),
            "budget": int(budget),
            "n_runs": len(g),
            "pass_rate": round(float(g["success"].mean()), 4),
            "ci95_low": lo,
            "ci95_high": hi,
            "mean_attempts": round(float(g["num_attempts"].mean()), 2),
            "mean_steps": round(float(g["num_steps"].mean()), 2),
            "mean_tokens": round(float(g["total_tokens"].mean()), 1),
            "mean_wall_sec": round(float(g["harness_wall_sec"].mean()), 2),
        })
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT_DIR / "ablation_summary.csv", index=False)

    max_b = df.sort_values("budget").groupby(["mode", "behavior"], as_index=False).last()
    by_beh = max_b.pivot(index="behavior", columns="mode", values="success").fillna(False).astype(int)
    by_beh.columns = [c.upper() for c in by_beh.columns]
    by_beh.to_csv(OUT_DIR / "ablation_by_behavior.csv")

    print("\n=== ABLATION SUMMARY ===")
    print(summary.to_string(index=False))

    # Fig 1: Pass Rate by Mode & Budget
    fig, ax = plt.subplots(figsize=(7.2, 4.3))
    labels = [f"{r.mode}\n(B={r.budget})" for r in summary.itertuples()]
    vals = summary["pass_rate"] * 100
    colors = ["#4C78A8" if "A0" in l else ("#F58518" if "A1" in l else "#54A24B") for l in labels]
    bars = ax.bar(labels, vals, color=colors, width=0.58)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 2.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax.set_ylim(0, 115)
    ax.set_ylabel("Task Pass Rate (%)")
    ax.set_title("Pass Rate by Agent Scaffold & Retry Budget\n(Controlled Fault-Injection Harness (Mock Server))")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_pass_rate_by_mode.png", dpi=300)
    plt.close(fig)

    # Fig 2: Accuracy vs Compute (non-overlapping labels)
    fig, ax = plt.subplots(figsize=(7.2, 4.3))
    palette = {"A0": "#4C78A8", "A1": "#F58518", "A2": "#54A24B"}
    for mode in ["A0", "A1", "A2"]:
        g = summary[summary["mode"] == mode].sort_values("mean_tokens")
        ax.plot(g["mean_tokens"], g["pass_rate"] * 100, marker="o", markersize=9, linewidth=2.5, label=mode, color=palette[mode])

    b1_row = summary[summary["budget"] == 1].iloc[0]
    ax.annotate(
        "A0 / A1 / A2 (B=1)\n33.3% | 1,225 tok",
        (b1_row["mean_tokens"], b1_row["pass_rate"] * 100),
        textcoords="offset points", xytext=(10, -28), fontsize=9, fontweight="bold"
    )
    for mode, offset in [("A1", (-18, 12)), ("A2", (-85, 12))]:
        r = summary[(summary["mode"] == mode) & (summary["budget"] == 3)].iloc[0]
        tok_str = f"{int(round(r['mean_tokens'])):,}"
        ax.annotate(
            f"{mode} (B=3)\n{r['pass_rate'] * 100:.1f}% | {tok_str} tok",
            (r["mean_tokens"], r["pass_rate"] * 100),
            textcoords="offset points", xytext=offset, fontsize=9, fontweight="bold", color=palette[mode]
        )

    ax.set_xlim(950, 4850)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Mean Total Tokens per Run")
    ax.set_ylabel("Task Pass Rate (%)")
    ax.set_title("Accuracy-Compute Tradeoff (Mock Fault-Injection Harness)", fontweight="bold")
    ax.legend(loc="upper left", frameon=True)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_accuracy_vs_compute.png", dpi=300)
    plt.close(fig)

    # Fig 3: Tokens & Latency Overhead
    matched = summary.sort_values("budget").groupby("mode", as_index=False).last()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 4.0))
    c3 = ["#4C78A8", "#F58518", "#54A24B"]

    b1 = ax1.bar(matched["mode"], matched["mean_tokens"], color=c3, width=0.52)
    for bar, v in zip(b1, matched["mean_tokens"]):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 110, f"{int(round(v)):,}", ha="center", fontsize=9.5, fontweight="bold")
    ax1.set_ylim(0, 5100)
    ax1.set_title("Mean Tokens per Run (Max Budget)", fontweight="bold")
    ax1.set_ylabel("Total Tokens")
    ax1.grid(axis="y", alpha=0.3)

    b2 = ax2.bar(matched["mode"], matched["mean_wall_sec"], color=c3, width=0.52)
    for bar, v in zip(b2, matched["mean_wall_sec"]):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.025, f"{v:.2f}s", ha="center", fontsize=9.5, fontweight="bold")
    ax2.set_ylim(0, 1.12)
    ax2.set_title("Mean Wall-Clock Time (Local Mock)", fontweight="bold")
    ax2.set_ylabel("Seconds")
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_compute_and_latency.png", dpi=300)
    plt.close(fig)

    # Fig 4: Silent Financial Failure Audit
    aud = df_audit.groupby("case")[["exec_passed", "invariants_passed", "finance_passed"]].mean() * 100
    aud = aud.reindex(["reference_valid", "silent_semantic_bug"])
    x, w = np.arange(len(aud)), 0.25
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    r1 = ax.bar(x - w, aud["exec_passed"], w, label="Execution Pass (exit=0)", color="#4C78A8")
    r2 = ax.bar(x, aud["invariants_passed"], w, label="Financial Invariants Pass", color="#F58518")
    r3 = ax.bar(x + w, aud["finance_passed"], w, label="Full Financial Pass", color="#54A24B")
    for bars in (r1, r2, r3):
        for bar in bars:
            h = bar.get_height()
            lbl = f"{h:.0f}%" if h in (0, 100) else f"{h:.1f}%"
            ax.text(bar.get_x() + bar.get_width() / 2, h + 2.5, lbl, ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(["Valid Reference Solutions\n(Opt / Risk / Bond)", "Silent Financial Bugs\n(Opt / Risk / Bond)"])
    ax.set_ylim(0, 122)
    ax.set_ylabel("Pass Rate Across 3 Domains (%)")
    ax.set_title("Silent Financial Bugs Pass Execution Yet Fail Verification", fontweight="bold", pad=28)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.11), ncol=3, frameon=False, fontsize=8.8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_silent_failure_audit.png", dpi=300)
    plt.close(fig)

    print(f"\n[done] Wrote CSVs and 4 polished PNGs to {OUT_DIR}")


if __name__ == "__main__":
    main()