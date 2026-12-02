from __future__ import annotations
import json, platform, sys, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_ROOT = ROOT.parent
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))
import unity_r1  # noqa: F401; ensure the R1 package is importable for test discovery.
loader = unittest.TestLoader()
discovered = loader.discover(str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(SERVER_ROOT))
def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


all_tests = list(flatten(discovered))
if len(sys.argv) > 1 and sys.argv[1] == "--exclude":
    # CI continuation mode: run the full suite except test IDs already
    # executed successfully in the preceding focused contract job.
    exclusions = sys.argv[2:]
    if not exclusions:
        raise SystemExit("UNITY_TEST_RUNNER_EXCLUDE_REQUIRES_TEST_IDS")
    excluded = [
        test for test in all_tests
        if any(test.id() == selector or test.id().endswith(selector) for selector in exclusions)
    ]
    missing = [selector for selector in exclusions if not any(
        test.id() == selector or test.id().endswith(selector) for test in excluded
    )]
    if missing:
        raise SystemExit("UNITY_TEST_RUNNER_EXCLUDED_TEST_NOT_FOUND: " + ", ".join(missing))
    excluded_ids = {test.id() for test in excluded}
    suite = unittest.TestSuite([test for test in all_tests if test.id() not in excluded_ids])
elif len(sys.argv) > 1:
    # Focused CI mode: discover definitions but execute only the named test IDs.
    selectors = sys.argv[1:]
    selected = [
        test for test in all_tests
        if any(test.id() == selector or test.id().endswith(selector) for selector in selectors)
    ]
    missing = [selector for selector in selectors if not any(
        test.id() == selector or test.id().endswith(selector) for test in selected
    )]
    if missing:
        raise SystemExit("UNITY_TEST_RUNNER_FOCUSED_TEST_NOT_FOUND: " + ", ".join(missing))
    suite = unittest.TestSuite(selected)
else:
    suite = discovered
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
