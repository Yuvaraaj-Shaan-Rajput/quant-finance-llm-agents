import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent

def wait_for_port(port: int, timeout: float = 8.0) -> bool:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.15)
    return False

def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def parse_adri_logs(run_dir: Path) -> dict:
    out = {
        "agent_wall_sec": 0.0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "num_attempts": 0,
        "num_steps": 0,
        "final_exit_code": -1,
        "success": False,
        "dominant_failure_class": None,
        "failure_classes_seen": [],
    }
    summary_p = run_dir / "run_summary.json"
    if summary_p.exists():
        s = json.loads(summary_p.read_text(encoding="utf-8"))
        out["agent_wall_sec"] = float(s.get("total_wall_sec", 0.0))
        out["prompt_tokens"] = int(s.get("total_prompt_tokens", 0))
        out["completion_tokens"] = int(s.get("total_completion_tokens", 0))
        out["total_tokens"] = int(s.get("total_tokens", 0))
        out["num_attempts"] = int(s.get("num_attempts", 0))
        out["num_steps"] = int(s.get("num_steps", 0))
        out["final_exit_code"] = int(s.get("final_exit_code", -1))
        out["success"] = bool(s.get("success", False))
        out["dominant_failure_class"] = s.get("dominant_failure_class")
        out["failure_classes_seen"] = list(s.get("failure_classes_seen") or [])
    return out

def run_agent_cell(cfg: dict, task_id: str, domain: str, task_dir: Path,
                   mode: str, max_attempts: int, behavior: str, port: int, seed: int) -> dict:
    run_id = f"{task_id}__{behavior}__{mode}__B{max_attempts}__s{seed}"
    run_dir = ROOT / cfg["paths"]["output_root"] / run_id
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    mock_proc = None
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)

    try:
        if cfg["runner_mode"] == "mock":
            mock_cmd = [
                sys.executable, str(ROOT / cfg["paths"]["mock_server"]),
                "--port", str(port), "--behavior", behavior
            ]
            mock_proc = subprocess.Popen(
                mock_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            if not wait_for_port(port):
                raise RuntimeError(f"Mock server failed to start on port {port}")
            env["MODEL_ENDPOINT"] = f"http://127.0.0.1:{port}/v1"
            env["MODEL_NAME"] = "mock-model"
            env["OPENAI_API_KEY"] = "unused"
        else:
            env["MODEL_ENDPOINT"] = cfg["model"]["endpoint"]
            env["MODEL_NAME"] = cfg["model"]["name"]

        agent_cmd = [
            sys.executable, str(ROOT / cfg["paths"]["agent_script"]),
            "solve",
            "--task-dir", str(task_dir),
            "--out", str(run_dir),
            "--mode", mode,
            "--max-attempts", str(max_attempts),
        ]

        t0 = time.perf_counter()
        timed_out = False
        proc_rc = -1
        try:
            proc = subprocess.run(
                agent_cmd, env=env, capture_output=True, text=True,
                timeout=cfg["task_timeout_sec"], encoding="utf-8", errors="replace"
            )
            proc_rc = proc.returncode
            (run_dir / "stdout.log").write_text(proc.stdout, encoding="utf-8")
            (run_dir / "stderr.log").write_text(proc.stderr, encoding="utf-8")
        except subprocess.TimeoutExpired:
            timed_out = True

        harness_wall = round(time.perf_counter() - t0, 3)
        parsed = parse_adri_logs(run_dir)

        metrics = {
            "run_id": run_id,
            "runner_mode": cfg["runner_mode"],
            "task_id": task_id,
            "domain": domain,
            "behavior": behavior,
            "mode": mode,
            "budget": max_attempts,
            "seed": seed,
            "process_exit_code": proc_rc,
            "timed_out": timed_out,
            "harness_wall_sec": harness_wall,
            **parsed,
        }
        (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        return metrics
    finally:
        if mock_proc is not None and mock_proc.poll() is None:
            mock_proc.terminate()
            try:
                mock_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                mock_proc.kill()

def run_domain_verifier_audit(manifest: dict, out_root: Path) -> list:
    """Tests each financial domain verifier on both a valid reference output and a silent-semantic-bug output."""
    audit_rows = []
    audit_tmp = out_root / "_verifier_audit_tmp"
    audit_tmp.mkdir(parents=True, exist_ok=True)

    for task in manifest["domain_tasks"]:
        mod = load_module(ROOT / task["verifier"], f"v_{task['task_id']}")
        for case_name, payload in [("reference_valid", mod.reference_values()),
                                   ("silent_semantic_bug", mod.silent_bug_values())]:
            case_dir = audit_tmp / f"{task['task_id']}_{case_name}"
            case_dir.mkdir(parents=True, exist_ok=True)
            (case_dir / "output.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            v = mod.verify(case_dir)
            audit_rows.append({
                "task_id": task["task_id"],
                "domain": task["domain"],
                "case": case_name,
                "exec_passed": True,
                "schema_valid": v["schema_valid"],
                "invariants_passed": v["invariants_passed"],
                "numerically_valid": v["numerically_valid"],
                "finance_passed": v["schema_valid"] and v["invariants_passed"] and v["numerically_valid"],
                "failure_reason": v["failure_reason"],
            })
    return audit_rows

def main():
    cfg = yaml.safe_load((ROOT / "experiments/config.yaml").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / cfg["paths"]["manifest"]).read_text(encoding="utf-8"))
    out_root = ROOT / cfg["paths"]["output_root"]
    out_root.mkdir(parents=True, exist_ok=True)

    all_metrics = []
    port = int(cfg["base_mock_port"])

    if cfg["runner_mode"] == "mock":
        u = manifest["official_unit"]
        task_dir = (ROOT / u["task_dir"]).resolve()
        for behavior in cfg["mock_behaviors"]:
            for mode in cfg["modes"]:
                budgets = [1] if mode == "a0" else cfg["budgets"]
                for b in budgets:
                    for seed in cfg["seeds"]:
                        print(f"[run] behavior={behavior:<11} mode={mode} budget={b} ...", flush=True)
                        m = run_agent_cell(cfg, u["task_id"], u["domain"], task_dir, mode, b, behavior, port, seed)
                        port += 1
                        print(f"      -> success={m['success']} attempts={m['num_attempts']} "
                              f"tokens={m['total_tokens']} wall={m['harness_wall_sec']}s", flush=True)
                        all_metrics.append(m)
    else:
        for task in manifest["domain_tasks"]:
            task_dir = (ROOT / task["task_dir"]).resolve()
            ver_mod = load_module(ROOT / task["verifier"], f"v_{task['task_id']}")
            for mode in cfg["modes"]:
                budgets = [1] if mode == "a0" else cfg["budgets"]
                for b in budgets:
                    for seed in cfg["seeds"]:
                        print(f"[live] task={task['task_id']} mode={mode} budget={b} ...", flush=True)
                        m = run_agent_cell(cfg, task["task_id"], task["domain"], task_dir, mode, b, "live", port, seed)
                        v = ver_mod.verify(out_root / m["run_id"])
                        m.update({f"ver_{k}": val for k, val in v.items()})
                        all_metrics.append(m)

    (out_root / "all_metrics.json").write_text(json.dumps(all_metrics, indent=2), encoding="utf-8")

    audit_rows = run_domain_verifier_audit(manifest, out_root)
    (out_root / "verifier_audit.json").write_text(json.dumps(audit_rows, indent=2), encoding="utf-8")
    print(f"\n[done] Saved {len(all_metrics)} runs and {len(audit_rows)} domain verifier audit cases to {out_root}")

if __name__ == "__main__":
    main()
