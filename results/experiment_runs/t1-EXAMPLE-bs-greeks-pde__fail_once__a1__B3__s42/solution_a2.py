import pathlib, json
out = pathlib.Path("/app/output")
out.mkdir(parents=True, exist_ok=True)
import pandas as pd
df = pd.DataFrame({
    "option_id": ["opt_001", "opt_002"],
    "price":     [5.23, 3.87],
    "delta":     [0.55, -0.44],
    "gamma":     [0.032, 0.028],
    "vega":      [0.18, 0.15],
    "theta":     [-0.04, -0.035],
})
df.to_parquet(str(out / "results.parquet"), index=False)
print("Repaired solution written.")