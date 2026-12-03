#!/usr/bin/env python3
"""RA07 CI: validate an integration package and its deliberate release denial.

The auditor's exit 1 is a success ONLY for the precise expected certificate
denial, after a valid positive audit. The wrapper returns 0 in that case.
This prevents the PowerShell Actions wrapper from propagating an expected
negative-test exit code as a failed step. No audit is bypassed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SCHEMA = "unity-ra-package-audit-v1"
DENIED = "IA_UNITY_RA_AUDIT_UNITY_CERTIFICATION_INCOMPLETE"
FIELDS = {"schema", "mode", "verified_files", "shared_engine_files",
          "mono_profiles", "il2cpp_profiles", "unity_enabled"}
CODE = re.compile(r"IA_UNITY_RA_[A-Z0-9_]{1,80}\Z")


def fail(code):
    raise RuntimeError(code)


def invoke(argv, package, require=False):
    args = [*argv, "--unity-ra-package-audit", "--package", str(package)]
    if require:
        args.append("--unity-ra-require-certified")
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=180, check=False)
    except subprocess.TimeoutExpired:
        fail("RA07_AUDIT_TIMEOUT")
    except OSError:
        fail("RA07_AUDITOR_LAUNCH")
    if len(p.stdout) > 8192 or len(p.stderr) > 8192:
        fail("RA07_AUDIT_OUTPUT_LIMIT")
    try:
        return p.returncode, p.stdout.decode("utf-8").strip(), p.stderr.decode("utf-8").strip()
    except UnicodeError:
        fail("RA07_AUDIT_OUTPUT_ENCODING")


def category(stderr):
    # Keep the exact safe error category, without paths or raw output.
    return stderr if CODE.fullmatch(stderr) else "UNCLASSIFIED"


def integration_audit(argv, package, experimental=False):
    code, stdout, stderr = invoke(argv, package)
    if code != 0 or stderr:
        fail("RA07_POSITIVE_AUDIT_FAILED:" + category(stderr))
    try:
        result = json.loads(stdout)
    except ValueError:
        fail("RA07_POSITIVE_AUDIT_JSON")
    if not isinstance(result, dict) or set(result) != (FIELDS | {"experimental_profiles"} if experimental else FIELDS):
        fail("RA07_POSITIVE_AUDIT_SCHEMA")
    if (result["schema"] != SCHEMA or result["mode"] != ("experimental-catalog-package" if experimental else "integration-only")
        or result["unity_enabled"] is not experimental
        or experimental and (type(result.get("experimental_profiles")) is not int or result["experimental_profiles"] != 2)
        or type(result["mono_profiles"]) is not int or result["mono_profiles"] != 0
        or type(result["il2cpp_profiles"]) is not int or result["il2cpp_profiles"] != 0):
        fail("RA07_CATALOG_EXPECTATION")
    if (type(result["verified_files"]) is not int
        or type(result["shared_engine_files"]) is not int
        or not 11 <= result["shared_engine_files"] <= 19
        or not result["shared_engine_files"] <= result["verified_files"] <= 1100):
        fail("RA07_AUDIT_COUNTS")
    print("RA07_POSITIVE_PACKAGE_AUDIT_PASS", flush=True)

    code, stdout, stderr = invoke(argv, package, require=True)
    if code == 0:
        fail("RA07_FALSE_RELEASE")
    if code != 1 or stdout or stderr != DENIED:
        fail("RA07_NEGATIVE_AUDIT_UNEXPECTED:" + category(stderr))
    print("RA07_EXPECTED_RELEASE_DENIAL_PASS " + DENIED, flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--package", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--experimental", action="store_true")
    args = p.parse_args()
    try:
        if not args.audit.is_file() or not args.package.is_file():
            fail("RA07_AUDIT_INPUT_MISSING")
        result = integration_audit([str(args.audit.resolve())], args.package.resolve(), args.experimental)
        # Bind the sanitized report to the actual package; no game paths,
        # tokens or weights are published.
        with args.package.open("rb") as f:
            result["package_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        with args.report.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, sort_keys=True)
            f.write("\n")
        return 0
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    except OSError:
        print("RA07_AUDIT_REPORT_IO", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
