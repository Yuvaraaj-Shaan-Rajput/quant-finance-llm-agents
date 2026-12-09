"""
Structured JSON trajectory logger for A0/A1/A2 agent runs.

Each attempt is one JSONL line in <out_dir>/trajectory.jsonl.
A run summary is written to <out_dir>/run_summary.json at close.
"""

import json
import time
import pathlib
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Step:
    step: int
    mode: str                   # a0 | a1 | a2
    phase: str                  # generate | diagnose | repair | execute
    attempt: int
    prompt_tokens: int
    completion_tokens: int
    wall_sec: float
    exit_code: Optional[int]
    error_snippet: Optional[str]
    error_class: Optional[str]  # see FAILURE_CLASSES
    notes: str = ""


# Five failure categories from the midterm taxonomy
FAILURE_CLASSES = [
    "conceptual",           # wrong financial formula / method choice
    "numerical",            # NaN, overflow, precision loss, instability
    "coding_execution",     # syntax error, import error, runtime crash
    "financial_constraint", # schema mismatch, wrong units, sign error
    "resource_budget",      # timeout, OOM
]


class TrajectoryLogger:
    def __init__(self, out_dir: str, task_id: str, mode: str):
        self.out_dir = pathlib.Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.task_id = task_id
        self.mode = mode
        self.steps: list[Step] = []
        self._run_start = time.time()
        self._log_path = self.out_dir / "trajectory.jsonl"

    def log(self, step: Step):
        self.steps.append(step)
        with self._log_path.open("a") as f:
            f.write(json.dumps(asdict(step)) + "\n")

    def close(self, final_exit_code: Optional[int]):
        total_wall = time.time() - self._run_start
        total_prompt = sum(s.prompt_tokens for s in self.steps)
        total_completion = sum(s.completion_tokens for s in self.steps)
        num_attempts = max((s.attempt for s in self.steps), default=0)

        # Classify the dominant failure type across all steps
        classes = [s.error_class for s in self.steps if s.error_class]
        from collections import Counter
        dominant_failure = Counter(classes).most_common(1)[0][0] if classes else None

        summary = {
            "task_id": self.task_id,
            "mode": self.mode,
            "total_wall_sec": round(total_wall, 2),
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_prompt + total_completion,
            "num_attempts": num_attempts,
            "num_steps": len(self.steps),
            "final_exit_code": final_exit_code,
            "success": final_exit_code == 0,
            "dominant_failure_class": dominant_failure,
            "failure_classes_seen": list(set(classes)),
        }
        (self.out_dir / "run_summary.json").write_text(json.dumps(summary, indent=2))
        return summary


def classify_error(stderr: str, stdout: str) -> str:
    """Heuristically map an execution error to a failure class."""
    combined = (stderr + stdout).lower()
    if any(k in combined for k in ["timeout", "killed", "memoryerror", "oom"]):
        return "resource_budget"
    if any(k in combined for k in ["nan", "inf", "overflow", "underflow", "singular", "diverge"]):
        return "numerical"
    if any(k in combined for k in ["syntaxerror", "indentationerror", "nameerror", "importerror",
                                    "modulenotfounderror", "typeerror", "attributeerror"]):
        return "coding_execution"
    if any(k in combined for k in ["schema", "column", "shape", "dtype", "parquet", "keyerror",
                                    "assertionerror", "wrong sign", "negative", "unit"]):
        return "financial_constraint"
    if any(k in combined for k in ["formula", "model", "assumption", "black-scholes",
                                    "duration", "convexity", "greeks", "wrong value"]):
        return "conceptual"
    # Default: execution error we can't classify further
    return "coding_execution"
