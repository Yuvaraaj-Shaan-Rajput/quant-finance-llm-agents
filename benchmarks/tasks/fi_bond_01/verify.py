import json
from pathlib import Path

def _bond_price(face: float, c_rate: float, ytm: float, years: int, freq: int) -> float:
    n = years * freq
    c = face * c_rate / freq
    r = ytm / freq
    return sum(c / ((1.0 + r) ** t) for t in range(1, n + 1)) + face / ((1.0 + r) ** n)

def reference_values() -> dict:
    p = _bond_price(1000.0, 0.06, 0.05, 5, 2)
    p_up = _bond_price(1000.0, 0.06, 0.06, 5, 2)
    return {"price": round(p, 4), "price_up_100bps": round(p_up, 4), "cf_sum": 1300.0}

def silent_bug_values() -> dict:
    # Classic LLM bug: uses annual compounding (freq=1) and adds +100bps to price instead of yield
    p_wrong = _bond_price(1000.0, 0.06, 0.05, 5, 1)
    return {"price": round(p_wrong, 4), "price_up_100bps": round(p_wrong + 10.0, 4), "cf_sum": 1300.0}

def verify(out_dir: Path) -> dict:
    f = out_dir / "output.json"
    res = {"schema_valid": False, "invariants_passed": False, "numerically_valid": False, "failure_reason": None}
    if not f.exists():
        res["failure_reason"] = "missing_output"
        return res
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        p, p_up, cf_sum = float(d["price"]), float(d["price_up_100bps"]), float(d["cf_sum"])
        res["schema_valid"] = True
    except Exception as e:
        res["failure_reason"] = f"schema_error: {e}"
        return res

    ref = reference_values()
    inverse_ok = p_up < p
    premium_ok = p > 1000.0  # coupon (6%) > yield (5%) => bond trades above par
    cf_ok = abs(cf_sum - 1300.0) < 1e-3
    num_ok = abs(p - ref["price"]) < 0.05 and abs(p_up - ref["price_up_100bps"]) < 0.05
    res["invariants_passed"] = bool(inverse_ok and premium_ok and cf_ok)
    res["numerically_valid"] = bool(num_ok)
    if not res["invariants_passed"]:
        res["failure_reason"] = "financial_invariant_violation"
    elif not res["numerically_valid"]:
        res["failure_reason"] = "numerical_error"
    return res
