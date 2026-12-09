import json, math
from pathlib import Path
import numpy as np

def reference_values() -> dict:
    w = np.array([0.6, 0.4])
    cov = np.array([[0.0004, 0.00012], [0.00012, 0.000225]])
    daily_vol = float(np.sqrt(w @ cov @ w))
    annual_vol = daily_vol * math.sqrt(252.0)
    var_95 = 1_000_000.0 * 1.6448536269514722 * daily_vol
    return {"daily_vol": round(daily_vol, 6), "annual_vol": round(annual_vol, 6), "var_95_1d": round(var_95, 2)}

def silent_bug_values() -> dict:
    # Classic LLM bug: scales daily vol by 252 instead of sqrt(252) and flips VaR sign
    ref = reference_values()
    return {"daily_vol": ref["daily_vol"], "annual_vol": round(ref["daily_vol"] * 252.0, 6), "var_95_1d": -ref["var_95_1d"]}

def verify(out_dir: Path) -> dict:
    f = out_dir / "output.json"
    res = {"schema_valid": False, "invariants_passed": False, "numerically_valid": False, "failure_reason": None}
    if not f.exists():
        res["failure_reason"] = "missing_output"
        return res
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        dv, av, var95 = float(d["daily_vol"]), float(d["annual_vol"]), float(d["var_95_1d"])
        res["schema_valid"] = True
    except Exception as e:
        res["failure_reason"] = f"schema_error: {e}"
        return res

    ref = reference_values()
    horizon_ok = abs((av / dv) - math.sqrt(252.0)) < 1e-2 if dv > 0 else False
    sign_ok = (dv > 0) and (av > 0) and (var95 > 0)
    num_ok = abs(dv - ref["daily_vol"]) < 1e-4 and abs(av - ref["annual_vol"]) < 1e-3 and abs(var95 - ref["var_95_1d"]) < 5.0
    res["invariants_passed"] = bool(horizon_ok and sign_ok)
    res["numerically_valid"] = bool(num_ok)
    if not res["invariants_passed"]:
        res["failure_reason"] = "financial_invariant_violation"
    elif not res["numerically_valid"]:
        res["failure_reason"] = "numerical_error"
    return res
