"""
QFBench Track 1 Agent — A0 / A1 / A2 implementations.

Modes
-----
a0  One-shot: generate code once, execute, done.
a1  Execution repair: on failure, return the error to the LLM and retry
    up to --max-attempts times.
a2  Structured self-debugging: on failure, first ask the LLM to DIAGNOSE
    the error (what went wrong and why), then ask it to REPAIR based on
    that diagnosis.  Continues up to --max-attempts repair cycles.

CLI (matches the Track 1 agent contract):
    python agent.py solve --task-dir /input --out /app/output [--mode a1] [--max-attempts 3]

Environment variables (same as competition harness):
    MODEL_ENDPOINT   OpenAI-compatible base URL  (default: http://localhost:8000/v1)
    MODEL_NAME       Model name string            (default: mock-model)
"""

import argparse
import os
import pathlib
import re
import subprocess
import sys
import time
import textwrap

from openai import OpenAI

# Insert adri-deliverables root so trajectory module is importable both inside
# and outside Docker (Docker copies the whole adri-deliverables/ tree into /agent/).
_HERE = pathlib.Path(__file__).resolve().parent
_ROOT = _HERE.parent
sys.path.insert(0, str(_ROOT))

from traj_logging.trajectory import TrajectoryLogger, Step, classify_error  # noqa: E402

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = textwrap.dedent("""\
    You are an expert quantitative-finance programmer.
    You write correct, numerically stable Python 3 code.
    Always respond with a single fenced ```python ... ``` block and nothing else.
    The code must be self-contained: read inputs from /input, write outputs to /app/output.
    Do not import libraries that are unavailable in a minimal scientific Python environment
    (numpy, pandas, scipy, pyarrow are available).
""")

_DIAGNOSE_PROMPT = textwrap.dedent("""\
    The previous attempt failed. Here is the execution error:

    --- ERROR ---
    {error}
    --- END ERROR ---

    Before writing a fix, first DIAGNOSE the root cause in 2-3 sentences.
    Classify the error as one of: conceptual | numerical | coding_execution | financial_constraint | resource_budget.
    Then state exactly what needs to change.
    Do NOT output code yet — only your diagnosis.
""")

_REPAIR_PROMPT_A1 = textwrap.dedent("""\
    The previous attempt failed. Here is the execution error:

    --- ERROR ---
    {error}
    --- END ERROR ---

    Rewrite the complete solution as a single ```python ... ``` block.
    Fix the error. Do not truncate or omit any part of the solution.
""")

_REPAIR_PROMPT_A2 = textwrap.dedent("""\
    Based on your diagnosis above, now write the complete corrected solution
    as a single ```python ... ``` block.
    Do not truncate or omit any part of the solution.
""")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_code(text: str) -> str:
    """Pull the first ```python ... ``` block out of an LLM response."""
    m = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    if m:
        return m.group(1).strip()
    # Fallback: treat the whole response as code if no fence found
    return text.strip()


def run_script(script_path: pathlib.Path, out_dir: pathlib.Path, timeout: int = 300):
    """Execute a Python script and return (exit_code, stdout, stderr)."""
    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(out_dir),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.returncode, result.stdout, result.stderr


def make_client() -> OpenAI:
    endpoint = os.environ.get("MODEL_ENDPOINT", "http://localhost:8000/v1")
    return OpenAI(base_url=endpoint, api_key="unused")


# ---------------------------------------------------------------------------
# A0: one-shot
# ---------------------------------------------------------------------------

def solve_a0(instruction: str, out_dir: pathlib.Path, logger: TrajectoryLogger):
    client = make_client()
    model = os.environ.get("MODEL_NAME", "mock-model")

    t0 = time.time()
    response = client.chat.completions.create(
        model=model,
        max_tokens=4096,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": instruction},
        ],
    )
    wall = time.time() - t0
    usage = response.usage
    code = extract_code(response.choices[0].message.content)

    script = out_dir / "solution.py"
    script.write_text(code)

    try:
        exit_code, stdout, stderr = run_script(script, out_dir)
    except subprocess.TimeoutExpired:
        exit_code, stdout, stderr = 124, "", "TimeoutExpired"

    error_snippet = (stderr or stdout)[:500] if exit_code != 0 else None
    error_class = classify_error(stderr, stdout) if exit_code != 0 else None

    logger.log(Step(
        step=1, mode="a0", phase="generate", attempt=1,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        wall_sec=round(time.time() - t0, 2),
        exit_code=exit_code,
        error_snippet=error_snippet,
        error_class=error_class,
    ))

    return exit_code


# ---------------------------------------------------------------------------
# A1: execution repair
# ---------------------------------------------------------------------------

def solve_a1(instruction: str, out_dir: pathlib.Path, logger: TrajectoryLogger,
             max_attempts: int = 3):
    client = make_client()
    model = os.environ.get("MODEL_NAME", "mock-model")

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": instruction},
    ]

    exit_code = 1
    for attempt in range(1, max_attempts + 1):
        t0 = time.time()
        response = client.chat.completions.create(
            model=model, max_tokens=4096, messages=messages
        )
        usage = response.usage
        reply = response.choices[0].message.content
        code = extract_code(reply)

        script = out_dir / f"solution_a{attempt}.py"
        script.write_text(code)
        # Always keep the latest as solution.py for the checker
        (out_dir / "solution.py").write_text(code)

        phase = "generate" if attempt == 1 else "repair"
        try:
            exit_code, stdout, stderr = run_script(script, out_dir)
        except subprocess.TimeoutExpired:
            exit_code, stdout, stderr = 124, "", "TimeoutExpired"

        error_snippet = (stderr or stdout)[:500] if exit_code != 0 else None
        error_class = classify_error(stderr, stdout) if exit_code != 0 else None

        logger.log(Step(
            step=attempt, mode="a1", phase=phase, attempt=attempt,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            wall_sec=round(time.time() - t0, 2),
            exit_code=exit_code,
            error_snippet=error_snippet,
            error_class=error_class,
        ))

        if exit_code == 0:
            break

        # Feed error back for repair
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": _REPAIR_PROMPT_A1.format(error=(stderr or stdout)[:2000]),
        })

    return exit_code


# ---------------------------------------------------------------------------
# A2: structured self-debugging (diagnose → repair)
# ---------------------------------------------------------------------------

def solve_a2(instruction: str, out_dir: pathlib.Path, logger: TrajectoryLogger,
             max_attempts: int = 3):
    client = make_client()
    model = os.environ.get("MODEL_NAME", "mock-model")

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": instruction},
    ]

    exit_code = 1
    step = 0
    for attempt in range(1, max_attempts + 1):
        step += 1
        t0 = time.time()
        response = client.chat.completions.create(
            model=model, max_tokens=4096, messages=messages
        )
        usage = response.usage
        reply = response.choices[0].message.content
        code = extract_code(reply)

        script = out_dir / f"solution_a{attempt}.py"
        script.write_text(code)
        (out_dir / "solution.py").write_text(code)

        phase = "generate" if attempt == 1 else "repair"
        try:
            exit_code, stdout, stderr = run_script(script, out_dir)
        except subprocess.TimeoutExpired:
            exit_code, stdout, stderr = 124, "", "TimeoutExpired"

        error_snippet = (stderr or stdout)[:500] if exit_code != 0 else None
        error_class = classify_error(stderr, stdout) if exit_code != 0 else None

        logger.log(Step(
            step=step, mode="a2", phase=phase, attempt=attempt,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            wall_sec=round(time.time() - t0, 2),
            exit_code=exit_code,
            error_snippet=error_snippet,
            error_class=error_class,
        ))

        if exit_code == 0:
            break

        if attempt >= max_attempts:
            break

        # --- Step 1: ask for DIAGNOSIS ---
        messages.append({"role": "assistant", "content": reply})
        diag_prompt = _DIAGNOSE_PROMPT.format(error=(stderr or stdout)[:2000])
        messages.append({"role": "user", "content": diag_prompt})

        step += 1
        t1 = time.time()
        diag_response = client.chat.completions.create(
            model=model, max_tokens=1024, messages=messages
        )
        diag_usage = diag_response.usage
        diagnosis = diag_response.choices[0].message.content

        logger.log(Step(
            step=step, mode="a2", phase="diagnose", attempt=attempt,
            prompt_tokens=diag_usage.prompt_tokens,
            completion_tokens=diag_usage.completion_tokens,
            wall_sec=round(time.time() - t1, 2),
            exit_code=None,
            error_snippet=None,
            error_class=error_class,
            notes=diagnosis[:200],
        ))

        # --- Step 2: ask for REPAIR based on diagnosis ---
        messages.append({"role": "assistant", "content": diagnosis})
        messages.append({"role": "user", "content": _REPAIR_PROMPT_A2})

    return exit_code


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def solve(task_dir: str, out_dir: str, mode: str, max_attempts: int):
    task_path = pathlib.Path(task_dir)
    out_path = pathlib.Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    instruction = (task_path / "instruction.md").read_text()

    # Derive a task_id from the directory name for logging
    task_id = task_path.name

    logger = TrajectoryLogger(out_dir=str(out_path), task_id=task_id, mode=mode)

    print(f"[agent] mode={mode}  task={task_id}  max_attempts={max_attempts}")
    print(f"[agent] endpoint={os.environ.get('MODEL_ENDPOINT', 'http://localhost:8000/v1')}")

    if mode == "a0":
        exit_code = solve_a0(instruction, out_path, logger)
    elif mode == "a1":
        exit_code = solve_a1(instruction, out_path, logger, max_attempts)
    elif mode == "a2":
        exit_code = solve_a2(instruction, out_path, logger, max_attempts)
    else:
        print(f"[agent] Unknown mode: {mode}", file=sys.stderr)
        sys.exit(1)

    summary = logger.close(exit_code)
    print(f"[agent] Done. exit_code={exit_code}  attempts={summary['num_attempts']}"
          f"  tokens={summary['total_tokens']}  wall={summary['total_wall_sec']}s")
    print(f"[agent] Trajectory → {out_path / 'trajectory.jsonl'}")
    print(f"[agent] Summary    → {out_path / 'run_summary.json'}")


def main():
    p = argparse.ArgumentParser(description="QFBench Track 1 Agent (A0/A1/A2)")
    p.add_argument("verb", choices=["solve"], help="Must be 'solve' (competition contract)")
    p.add_argument("--task-dir", required=True, help="Path to task input directory")
    p.add_argument("--out", required=True, help="Path to output directory")
    p.add_argument(
        "--mode",
        choices=["a0", "a1", "a2"],
        default="a1",
        help="Agent mode: a0=one-shot, a1=execution-repair, a2=structured-self-debugging",
    )
    p.add_argument(
        "--max-attempts",
        type=int,
        default=3,
        help="Max repair attempts for a1/a2 (ignored for a0)",
    )
    args = p.parse_args()
    solve(args.task_dir, args.out, args.mode, args.max_attempts)


if __name__ == "__main__":
    main()
