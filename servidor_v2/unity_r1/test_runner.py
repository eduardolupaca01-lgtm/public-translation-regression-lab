from __future__ import annotations
import json, platform, sys, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_ROOT = ROOT.parent
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))
import unity_r1  # noqa: F401; registers the temporary legacy import alias for existing tests.
loader = unittest.TestLoader()
if len(sys.argv) > 1:
    # Focused CI mode: run only the regressions affected by the current change.
    # The full suite remains available locally with no arguments.
    suite = unittest.TestSuite()
    for test_name in sys.argv[1:]:
        suite.addTests(loader.loadTestsFromName(test_name))
else:
    suite = loader.discover(str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(SERVER_ROOT))
result = unittest.TestResult()
started = time.time()
suite.run(result)
receipt = {
    "schema": "unity-r1-ci-receipt-v1",
    "implementation_generation": "R1",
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
