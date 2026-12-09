import base64
import html
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "results" / "final_analysis"
FIG_DIR = OUT_DIR / "figures"
DASH_PATH = OUT_DIR / "dashboard.html"


def b64_img(name):
    p = FIG_DIR / name
    if not p.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def badge(ok):
    return '<span class="b ok">PASS</span>' if ok else '<span class="b no">FAIL</span>'


def main():
    summary = pd.read_csv(OUT_DIR / "ablation_summary.csv")
    runs = pd.read_csv(OUT_DIR / "all_runs.csv").fillna("")
    audit = pd.read_csv(OUT_DIR / "verifier_audit.csv").fillna("")
    cfg = html.escape((ROOT / "experiments" / "config.yaml").read_text(encoding="utf-8"))

    f1 = b64_img("fig1_pass_rate_by_mode.png")
    f2 = b64_img("fig2_accuracy_vs_compute.png")
    f3 = b64_img("fig3_compute_and_latency.png")
    f4 = b64_img("fig4_silent_failure_audit.png")

    ab_rows = "".join(
        f"<tr><td><b>{r.mode}</b></td><td>B={int(r.budget)}</td><td>{int(r.n_runs)}</td>"
        f"<td><b>{r.pass_rate*100:.1f}%</b></td><td>[{r.ci95_low*100:.0f}%, {r.ci95_high*100:.0f}%]</td>"
        f"<td>{r.mean_attempts:.1f}</td><td>{r.mean_steps:.1f}</td>"
        f"<td>{int(round(r.mean_tokens)):,}</td><td>{r.mean_wall_sec:.2f}s</td></tr>"
        for r in summary.itertuples()
    )

    au_rows = "".join(
        f"<tr><td><code>{r.task_id}</code></td><td>{r.domain}</td>"
        f"<td>{'Valid Reference' if r.case == 'reference_valid' else 'Silent Financial Bug'}</td>"
        f"<td>{badge(bool(r.exec_passed))}</td><td>{badge(bool(r.invariants_passed))}</td>"
        f"<td>{badge(bool(r.finance_passed))}</td>"
        f"<td><code>{html.escape(str(r.failure_reason) or 'none')}</code></td></tr>"
        for r in audit.itertuples()
    )

    runs_js = json.dumps(runs.to_dict(orient="records")).replace("</", "<\\/")

    css = (
        "body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#f4f7fb;color:#1e232d}"
        "header{background:#0f2041;color:#fff;padding:22px 30px}"
        "header h1{margin:0 0 6px;font-size:23px}header p{margin:0;color:#b8d0f2;font-size:14px}"
        ".wrap{max-width:1200px;margin:0 auto;padding:22px}"
        ".kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:18px}"
        ".kpi{background:#fff;border-radius:10px;padding:16px;border-left:5px solid #2463af;box-shadow:0 2px 6px rgba(0,0,0,.06)}"
        ".kpi .v{font-size:26px;font-weight:700;color:#0f2041}.kpi .l{font-size:13px;color:#5f6978;margin-top:4px}"
        ".note{background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;padding:11px 15px;font-size:13.5px;color:#9a3412;margin-bottom:16px}"
        ".tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px;border-bottom:2px solid #dde3ec;padding-bottom:10px}"
        ".tb{background:#fff;border:1px solid #dde3ec;padding:8px 15px;border-radius:8px;cursor:pointer;font-weight:600;color:#5f6978}"
        ".tb.on{background:#0f2041;color:#fff;border-color:#0f2041}"
        ".p{display:none}.p.on{display:block}"
        ".g2{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:16px}"
        ".card{background:#fff;border-radius:10px;padding:16px 18px;border:1px solid #dde3ec;margin-bottom:16px}"
        ".card h2{margin:0 0 10px;font-size:16.5px;color:#0f2041}"
        ".cap{margin:8px 0 0;font-size:13px;color:#5f6978}"
        "img{width:100%;height:auto;border-radius:6px;border:1px solid #edf0f5}"
        "table{width:100%;border-collapse:collapse;font-size:13.5px}"
        "th,td{text-align:left;padding:9px 11px;border-bottom:1px solid #dde3ec}"
        "th{background:#eef3fa;color:#0f2041}"
        ".b{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;font-weight:700}"
        ".b.ok{background:#dcfce7;color:#166534}.b.no{background:#fee2e2;color:#991b1b}"
        "pre{background:#0f172a;color:#e2e8f0;padding:14px;border-radius:8px;overflow-x:auto;font-size:13px}"
        "code{background:#eef3fa;padding:2px 5px;border-radius:4px;font-size:12.5px}"
        "select{padding:6px 10px;border-radius:6px;border:1px solid #dde3ec;margin-right:10px}"
    )

    js = (
        "const RUNS=" + runs_js + ";"
        "function tab(e,id){document.querySelectorAll('.p').forEach(x=>x.classList.remove('on'));"
        "document.querySelectorAll('.tb').forEach(x=>x.classList.remove('on'));"
        "document.getElementById(id).classList.add('on');e.target.classList.add('on');}"
        "function draw(){var m=document.getElementById('fm').value,b=document.getElementById('fb').value;"
        "var rows=RUNS.filter(r=>(m==='all'||r.mode===m)&&(b==='all'||r.behavior===b));"
        "document.getElementById('rc').textContent='Showing '+rows.length+' of '+RUNS.length+' runs';"
        "document.getElementById('rb').innerHTML=rows.map(r=>"
        "'<tr><td><code>'+r.run_id+'</code></td><td><b>'+String(r.mode).toUpperCase()+'</b></td>'"
        "+'<td>'+r.behavior+'</td><td>B='+r.budget+'</td><td>'+r.num_attempts+'</td>'"
        "+'<td>'+Number(r.total_tokens).toLocaleString()+'</td><td>'+Number(r.harness_wall_sec).toFixed(2)+'s</td>'"
        "+'<td><span class=\"b '+(r.success?'ok':'no')+'\">'+(r.success?'PASS':'FAIL')+'</span></td></tr>').join('');}"
        "draw();"
    )

    doc = [
        "<!DOCTYPE html><html><head><meta charset='UTF-8'><title>Quant Finance Agent Dashboard</title><style>",
        css, "</style></head><body>",
        "<header><h1>Quantitative Finance LLM Agents — Experiment Dashboard</h1>",
        "<p>Aviral Chanchal • Controlled A0/A1/A2 Ablation, Instrumentation &amp; Financial-Invariant Verifiers</p></header>",
        "<div class='wrap'><div class='kpis'>",
        "<div class='kpi'><div class='v'>15 Runs</div><div class='l'>Isolated scaffold trials (3 modes x 3 fault regimes)</div></div>",
        "<div class='kpi'><div class='v'>33.3% &rarr; 66.7%</div><div class='l'>Pass rate lift (+33.4 pp) at budget B=3</div></div>",
        "<div class='kpi'><div class='v'>+63% Tokens</div><div class='l'>A2 overhead vs A1 (4,388 vs 2,695) at equal pass</div></div>",
        "<div class='kpi'><div class='v'>100% &rarr; 0%</div><div class='l'>Silent financial bugs pass exit=0 but fail verification</div></div>",
        "</div><div class='note'><b>Evidence Boundary:</b> Runs below executed on an isolated local fault-injection harness (mock_server.py), reported separately from the sealed Agenthon 2026 competition score (0.08).</div>",
        "<div class='tabs'>",
        "<button class='tb on' onclick=\"tab(event,'t1')\">1. Figures</button>",
        "<button class='tb' onclick=\"tab(event,'t2')\">2. Ablation Table</button>",
        "<button class='tb' onclick=\"tab(event,'t3')\">3. Silent-Bug Audit</button>",
        "<button class='tb' onclick=\"tab(event,'t4')\">4. Run Explorer (15)</button>",
        "<button class='tb' onclick=\"tab(event,'t5')\">5. Config &amp; Repro</button></div>",
        "<div id='t1' class='p on'><div class='g2'>",
        f"<div class='card'><h2>Fig 1. Pass Rate by Mode &amp; Budget</h2><img src='{f1}'><p class='cap'>B=3 doubles recovery from 33.3% to 66.7% on fail_once faults.</p></div>",
        f"<div class='card'><h2>Fig 2. Accuracy-Compute Tradeoff</h2><img src='{f2}'><p class='cap'>A1 dominates Pareto frontier; A2 burns +63% tokens for identical recovery.</p></div>",
        f"<div class='card'><h2>Fig 3. Compute &amp; Latency Overhead</h2><img src='{f3}'><p class='cap'>Tokens scale 2.2x (A1) and 3.6x (A2) vs A0.</p></div>",
        f"<div class='card'><h2>Fig 4. Independent Verifier Audit</h2><img src='{f4}'><p class='cap'>100% of silent bugs exit 0; invariants catch Risk/Bond, reference catches Option.</p></div>",
        "</div></div>",
        "<div id='t2' class='p'><div class='card'><h2>Scaffold Ablation Summary (Bootstrap 95% CIs)</h2>",
        "<table><thead><tr><th>Mode</th><th>Budget</th><th>Runs</th><th>Pass Rate</th><th>95% CI</th><th>Attempts</th><th>Steps</th><th>Tokens</th><th>Wall Time</th></tr></thead>",
        f"<tbody>{ab_rows}</tbody></table></div></div>",
        "<div id='t3' class='p'><div class='card'><h2>Independent Domain Verifiers (3 Domains)</h2>",
        "<table><thead><tr><th>Task</th><th>Domain</th><th>Case</th><th>Exec (exit=0)</th><th>Invariants</th><th>Full Finance</th><th>Reason</th></tr></thead>",
        f"<tbody>{au_rows}</tbody></table></div></div>",
        "<div id='t4' class='p'><div class='card'><h2>Interactive 15-Run Explorer</h2><div style='margin-bottom:12px'>",
        "<select id='fm' onchange='draw()'><option value='all'>All Modes</option><option value='a0'>A0</option><option value='a1'>A1</option><option value='a2'>A2</option></select>",
        "<select id='fb' onchange='draw()'><option value='all'>All Faults</option><option value='pass'>pass</option><option value='fail_once'>fail_once</option><option value='always_fail'>always_fail</option></select>",
        "<span id='rc' style='font-size:13px;color:#5f6978;font-weight:600'></span></div>",
        "<table><thead><tr><th>Run ID</th><th>Mode</th><th>Fault</th><th>Budget</th><th>Attempts</th><th>Tokens</th><th>Wall</th><th>Result</th></tr></thead>",
        "<tbody id='rb'></tbody></table></div></div>",
        "<div id='t5' class='p'><div class='card'><h2>Reproduce From Scratch</h2>",
        "<pre>pip install -r requirements_aviral.txt\npython experiments/run_experiments.py\npython experiments/aggregate_and_plot.py\npython experiments/build_dashboard.py</pre></div>",
        f"<div class='card'><h2>experiments/config.yaml</h2><pre>{cfg}</pre></div></div>",
        "</div><script>", js, "</script></body></html>",
    ]

    DASH_PATH.write_text("\n".join(doc), encoding="utf-8")
    print(f"[done] Built dashboard -> {DASH_PATH}")


if __name__ == "__main__":
    main()