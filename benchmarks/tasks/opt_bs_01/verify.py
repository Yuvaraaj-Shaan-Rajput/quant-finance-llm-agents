import json, math
from pathlib import Path

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def reference_values() -> dict:
    S0, K, r, sigma, T = 100.0, 105.0, 0.05, 0.20, 1.0
    d1 = (math.log(S0 / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    call_p = S0 * _norm_cdf(d1) - K * math.exp(-r * T) * _norm_cdf(d2)
    put_p = K * math.exp(-r * T) * _norm_cdf(-d2) - S0 * _norm_cdf(-d1)
    return {"call_price": round(call_p, 6), "put_price": round(put_p, 6), "delta_call": round(_norm_cdf(d1), 6)}

def silent_bug_values() -> dict:
    # Classic LLM bug: forgets to convert sigma=20% to 0.20 and omits discounting in parity
    return {"call_price": 100.0, "put_price": 99.879, "delta_call": 1.0}

def verify(out_dir: Path) -> dict:
    f = out_dir / "output.json"
    res = {"schema_valid": False, "invariants_passed": False, "numerically_valid": False, "failure_reason": None}
    if not f.exists():
        res["failure_reason"] = "missing_output"
        return res
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        c, p, delta = float(d["call_price"]), float(d["put_price"]), float(d["delta_call"])
        res["schema_valid"] = True
    except Exception as e:
        res["failure_reason"] = f"schema_error: {e}"
        return res

    S0, K, r, T = 100.0, 105.0, 0.05, 1.0
    ref = reference_values()
    bounds_ok = (c >= max(0.0, S0 - K * math.exp(-r * T)) - 1e-6) and (c <= S0 + 1e-6) and (0.0 <= delta <= 1.0)
    parity_ok = abs((c - p) - (S0 - K * math.exp(-r * T))) < 1e-3
    num_ok = abs(c - ref["call_price"]) < 1e-3 and abs(p - ref["put_price"]) < 1e-3
    res["invariants_passed"] = bool(bounds_ok and parity_ok)
    res["numerically_valid"] = bool(num_ok)
    if not res["invariants_passed"]:
        res["failure_reason"] = "financial_invariant_violation"
    elif not res["numerically_valid"]:
        res["failure_reason"] = "numerical_error"
    return res
