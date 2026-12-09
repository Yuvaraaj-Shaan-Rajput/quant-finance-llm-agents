"""
Local mock OpenAI-compatible server for testing A0/A1/A2 without a live model endpoint.

Runs a minimal HTTP server that accepts /v1/chat/completions requests and returns
canned Python code responses. This lets you verify the agent loop mechanics
(retry logic, trajectory logging, error classification) without Docker networking.

Usage:
    python mock_server.py [--port 8000] [--behavior <pass|fail_once|always_fail>]

Behaviors:
  pass         First attempt always produces valid code (exit 0).
  fail_once    First attempt produces broken code; second attempt passes.
  always_fail  All attempts produce broken code (tests max-retry logic).
"""

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

# --------------------------------------------------------------------------
# Canned responses keyed by behavior
# --------------------------------------------------------------------------

_PASS_CODE = """\
```python
import pathlib, json
out = pathlib.Path("/app/output")
out.mkdir(parents=True, exist_ok=True)

# Minimal valid solution: write a placeholder parquet-style CSV
# In a real run the agent would produce actual financial computations.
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
print("Mock solution written.")
```
"""

_FAIL_CODE = """\
```python
# Intentionally broken: NameError to trigger repair loop
result = undefined_variable + 1
print(result)
```
"""

_DIAGNOSE_PREFIX = (
    "DIAGNOSIS: The previous attempt failed because `undefined_variable` was "
    "never defined. This is a coding/execution error. The fix is to define the "
    "variable before use.\n\n"
)

_REPAIR_CODE = """\
```python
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
```
"""

# --------------------------------------------------------------------------


class MockHandler(BaseHTTPRequestHandler):
    attempt_counter: dict[str, int] = {}

    def log_message(self, fmt, *args):
        print(f"[mock] {fmt % args}")

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))

        # Count attempts per session via user message fingerprint
        messages = body.get("messages", [])
        key = "session"
        MockHandler.attempt_counter[key] = MockHandler.attempt_counter.get(key, 0) + 1
        attempt = MockHandler.attempt_counter[key]

        behavior = self.server.behavior

        # Determine what to return
        if behavior == "pass":
            content = _PASS_CODE
        elif behavior == "fail_once":
            if attempt == 1:
                content = _FAIL_CODE
            else:
                # Check if this is an A2 diagnosis request (system prompt mentions "DIAGNOSE")
                last_user = next(
                    (m["content"] for m in reversed(messages) if m["role"] == "user"), ""
                )
                # Diagnose phase: prompt explicitly says "Do NOT output code yet"
                if "do not output code" in last_user.lower():
                    content = _DIAGNOSE_PREFIX
                else:
                    content = _REPAIR_CODE
        else:  # always_fail
            content = _FAIL_CODE

        response = {
            "id": f"mock-{attempt}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "mock-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": len(str(messages)) // 4,
                "completion_tokens": len(content) // 4,
                "total_tokens": (len(str(messages)) + len(content)) // 4,
            },
        }

        data = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class MockServer(HTTPServer):
    def __init__(self, addr, behavior):
        self.behavior = behavior
        super().__init__(addr, MockHandler)


def main():
    p = argparse.ArgumentParser(description="Mock OpenAI-compatible model server")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument(
        "--behavior",
        choices=["pass", "fail_once", "always_fail"],
        default="fail_once",
        help="pass=always works, fail_once=fails first then repairs, always_fail=tests max retries",
    )
    args = p.parse_args()

    print(f"[mock] Starting mock model server on http://localhost:{args.port}/v1")
    print(f"[mock] Behavior: {args.behavior}")
    print(f"[mock] Press Ctrl+C to stop.\n")
    server = MockServer(("", args.port), args.behavior)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[mock] Stopped.")


if __name__ == "__main__":
    main()
