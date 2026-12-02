from __future__ import annotations
import json, platform, sys, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
suite = unittest.TestLoader().discover(str(ROOT / "unity_e1" / "tests"), pattern="test_*.py", top_level_dir=str(ROOT))
result = unittest.TestResult()
started = time.time()
suite.run(result)
receipt = {
    "schema": "unity-r1-ci-receipt-v1",
    "implementation_generation": "E1",
    "platform": platform.platform(),
    "python": platform.python_version(),
    "started_unix": started,
    "duration_seconds": round(time.time() - started, 3),
    "tests_run": result.testsRun,
    "failures": len(result.failures),
    "errors": len(result.errors),
    "skipped": len(result.skipped),
    "status": "passed" if result.wasSuccessful() else "failed",
}
(ROOT / "unity-r1-test-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
for test, detail in result.failures:
    print("FAIL:", test)
    print(detail)
for test, detail in result.errors:
    print("ERROR:", test)
    print(detail)
sys.exit(0 if result.wasSuccessful() else 1)
