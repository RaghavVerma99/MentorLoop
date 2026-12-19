from __future__ import annotations

import json
from pathlib import Path


def main() -> int:
    cases = Path("evals/cases.jsonl")
    baseline = Path("evals/baseline.json")
    if not cases.exists() or not baseline.exists():
        print("eval scaffold: evals/cases.jsonl and evals/baseline.json not found yet")
        print("status: not_run (no eval dataset/baseline)")
        return 0

    case_count = sum(1 for line in cases.read_text().splitlines() if line.strip())
    data = json.loads(baseline.read_text())
    print(f"eval scaffold: cases={case_count} baseline_keys={sorted(data.keys())}")
    print("status: not_run (retrieval pipeline not implemented)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
