# Self-Correcting and Verifiable LLM Agents for Quantitative Finance

**Team:** Qirong Zhang, Adri Katyayan, Aviral Chanchal
**Course:** Graduate Quantitative Finance / AI Systems Project (Fall 2026)

## 1. Repository & Frozen Version

- **Repository URL:** https://github.com/Yuvaraaj-Shaan-Rajput/quant-finance-llm-agents
- **Frozen Submission Tag:** `v1.0-final` (see Git tag `v1.0-final` for the exact frozen commit)
- **Evidence Boundary:** This repository contains our local A0/A1/A2 agent scaffolds, JSONL trajectory logger, controlled mock fault-injection harness, three finance-domain verifiers, CSV results, PNG figures, and interactive HTML dashboards. Our Agenthon 2026 Track 1 submission (verified score: **7.14%**, placement **14th-28th / 61 teams**) ran in the organizer's sealed sandbox without per-task trajectory logs and is reported strictly separately from local mock runs.

## 2. Architecture & Execution Path

Directory layout:

    quant-finance-llm-agents/
    ├── agent/                  # A0/A1/A2 agent.py, mock_server.py, Dockerfile, run_local scripts
    ├── traj_logging/           # trajectory.py (per-step JSONL logger + run_summary.json)
    ├── benchmarks/             # manifest.json + 3 domain tasks & verify.py (opt, risk, bond)
    ├── experiments/            # config.yaml, run_experiments.py, aggregate_and_plot.py, build_dashboard.py
    ├── analysis/               # Adri's summarize.py + interactive dashboard.html
    ├── units/                  # Bundled Agenthon Track 1 example unit (t1-EXAMPLE-bs-greeks-pde)
    ├── results/                # Raw logs (experiment_runs/) + CSVs, 4 PNGs & dashboard (final_analysis/)
    ├── docs/                   # Proposal, midterm check-in, presentation slides
    └── requirements.txt        # Python dependencies

Execution path:

1. `experiments/config.yaml` pins `runner_mode` (`mock` or `live`), `modes` (`a0`, `a1`, `a2`), `budgets` (`1`, `3`), `mock_behaviors` (`pass`, `fail_once`, `always_fail`), `seeds` (`42`), `task_timeout_sec` (`120`), and `max_output_tokens` (`4000`).
2. `experiments/run_experiments.py` iterates across all 15 `(behavior, mode, budget, seed)` cells, starting an isolated `agent/mock_server.py` on a fresh port per run and invoking `agent/agent.py solve`. Each run logs per-step JSONL traces via `traj_logging/trajectory.py` and saves `metrics.json`.
3. `experiments/run_experiments.py` then audits all 3 domain verifiers (`benchmarks/tasks/*/verify.py`) on valid references and adversarial silent-bug payloads (6 cases), writing `all_metrics.json` and `verifier_audit.json`.
4. `experiments/aggregate_and_plot.py` outputs tidy CSVs, 2,000-resample bootstrap 95% CIs (seed 42), and 4 PNG charts in `results/final_analysis/figures/`.
5. `experiments/build_dashboard.py` bundles all figures, tables, and a filterable 15-run explorer into `results/final_analysis/dashboard.html`.

## 3. Environment & Dependencies

- **OS Tested:** Windows 11 (PowerShell) and Linux/macOS (Bash)
- **Python Version:** Python 3.12 (compatible with 3.10-3.12)
- **Dependencies (`requirements.txt`):** `openai`, `pandas`, `pyarrow`, `numpy`, `scipy`, `matplotlib`, `pyyaml` (Docker image pins `openai==1.40.0` on `finance-bench-sandbox:latest`).

Installation:

    git clone https://github.com/Yuvaraaj-Shaan-Rajput/quant-finance-llm-agents.git
    cd quant-finance-llm-agents
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt

## 4. Reproduction Procedure

Reproduce all 15 runs, 6 verifier audits, CSV tables, 4 PNG figures, and the interactive dashboard (~20 seconds):

    python experiments/run_experiments.py
    python experiments/aggregate_and_plot.py
    python experiments/build_dashboard.py

Mapping to report artifacts:
- Table 5 (Scaffold Ablation + Bootstrap 95% CIs): `results/final_analysis/ablation_summary.csv`
- Table 6 (Fault-Recovery Matrix): `results/final_analysis/ablation_by_behavior.csv`
- Table 7 (3-Domain Silent-Bug Audit): `results/final_analysis/verifier_audit.csv`
- Figure 2 (Accuracy-Compute Tradeoff): `results/final_analysis/figures/fig2_accuracy_vs_compute.png`
- Figure 3 (Silent Financial Failure Audit): `results/final_analysis/figures/fig4_silent_failure_audit.png`
- Interactive Dashboards: `results/final_analysis/dashboard.html` and `analysis/dashboard.html`

Single-unit smoke test (Windows PowerShell):

    powershell -ExecutionPolicy Bypass -File agent\run_local.ps1

Live LLM mode (future work): set `runner_mode: "live"` in `experiments/config.yaml`, set `model.name`, `model.endpoint`, and `OPENAI_API_KEY`, then run `python experiments/run_experiments.py`.

## 5. Verification & Ownership

Verification:
- Re-running the pipeline deterministically reproduces `A0(B=1)=33.3%`, `A1(B=3)=66.7%` (2,695.0 mean tokens), and `A2(B=3)=66.7%` (4,388.0 mean tokens).
- Verifier audit confirms 3/3 pass on valid references and 0/3 full financial pass on silent-bug payloads despite 3/3 `exit=0` execution (invariants catch `risk_var_01` and `fi_bond_01`; `opt_bs_01` requires the numerical reference check because volatility misspecification preserves put-call parity).

Individual Ownership:
- **Qirong Zhang:** Initial Agenthon Track 1 competition agents (`simple-agent`, `repair-agent` with error fingerprinting, duplicate detection, strategy reset) and Docker submission (7.14% verified score); literature review; 5-class failure taxonomy & recovery matrix; Black-Scholes vega/parity insufficiency proof; Agenthon runtime audit; 5-stage reliability framework; midterm report & D2/D5 report sections.
- **Adri Katyayan:** Core A0/A1/A2 agent scaffolds (`agent/agent.py`, `agent/Dockerfile`, `agent/mock_server.py`, `agent/run_local.sh`); JSONL trajectory logger (`traj_logging/trajectory.py`); single-unit ablation summarizer (`analysis/summarize.py`) and trajectory/taxonomy dashboard (`analysis/dashboard.html`); `repair-agent` vs. A2 comparison.
- **Aviral Chanchal:** Reproducible experimental pipeline (`experiments/config.yaml`, `experiments/run_experiments.py`); benchmark manifest & 3 finance-domain tasks with independent analytical/invariant verifiers (`benchmarks/`); Windows runner (`agent/run_local.ps1`); token/wall-time instrumentation, bootstrap CI aggregation & 4 figures (`experiments/aggregate_and_plot.py`); standalone experiment dashboard (`experiments/build_dashboard.py`); final 10-minute slides, 3-speaker script, unified GitHub packaging & report integration.