#!/usr/bin/env python3
"""Real OPUS acceptance for SIGLUS dialogue, choices and cache persistence."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
SPANISH = re.compile(r"\b(hola|buenos|buen|gracias|agradezco|agradecemos|ayuda|asistencia|usa|elige|algo|guste|agrada|desagrada|disgusta)\b", re.I)
CHOICE_LIKES = re.compile(r"\b(gusta|guste|agrade|agrada|prefiera|encante)\b", re.I)
CHOICE_DISLIKES = re.compile(r"\b(no\s+le\s+gusta|no\s+le\s+guste|no\s+le\s+agrada|no\s+le\s+agrade|desagrada|disgusta|detesta)\b", re.I)
CHOICE_ENGLISH = re.compile(r"\b(use|something|likes?|dislikes?)\b", re.I)


def fail(code: str, detail: str = "") -> int:
    print(code + (": " + detail if detail else ""), file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    worker_group = parser.add_mutually_exclusive_group(required=True)
    worker_group.add_argument("--worker", type=Path)
    worker_group.add_argument("--source-worker", type=Path)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()

    source_mode = args.source_worker is not None
    worker = (args.source_worker if source_mode else args.worker).resolve()
    worker_command = [sys.executable, str(worker)] if source_mode else [str(worker)]
    models = args.models.resolve()
    cache = args.cache.resolve()
    if not worker.is_file() or worker.is_symlink():
        return fail("IA_SIGLUS_REAL_WORKER_MISSING")
    if not models.is_dir() or models.is_symlink():
        return fail("IA_SIGLUS_REAL_MODELS_MISSING")

    target_models = worker.parent / "models"
    target_models.mkdir(parents=True, exist_ok=True)
    for language in ("opus_ja_es", "opus_en_es"):
        source = models / language
        destination = target_models / language
        if not (source / "model.bin").is_file() or not (source / "source.spm").is_file():
            return fail("IA_SIGLUS_MODEL_INCOMPLETE", language)
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination)

    cache.mkdir(parents=True, exist_ok=True)
    items = [
        {"id": 1, "text": "こんにちは。"},
        {"id": 2, "text": "Thank you for your help."},
        {"id": 3, "text": "こんにちは。Thank you for your help."},
        {"id": 4, "text": r"こんにちは%s\n{player}"},
        {"id": 5, "text": "Use something she likes"},
        {"id": 6, "text": "Use something she dislikes"},
    ]
    request = json.dumps(
        {"items": items}, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["OMP_WAIT_POLICY"] = "PASSIVE"
    try:
        completed = subprocess.run(
            worker_command + [
                "--siglus-batch",
                "--siglus-cache-root",
                str(cache),
            ],
            input=request + b"\n" + request + b"\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=600,
            check=False,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return fail("IA_SIGLUS_REAL_WORKER_TIMEOUT")
    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", "replace")[-3000:]
        stdout = completed.stdout.decode("utf-8", "replace")[-1500:]
        status = f"exit={completed.returncode} ntstatus=0x{completed.returncode & 0xFFFFFFFF:08X}"
        detail = " | ".join(part for part in (status, stderr, stdout) if part)
        return fail("IA_SIGLUS_REAL_WORKER_EXIT", detail)

    try:
        lines = [line for line in completed.stdout.decode("utf-8").splitlines() if line.strip()]
        if len(lines) != 2:
            return fail("IA_SIGLUS_REAL_WORKER_RESPONSE_COUNT", str(len(lines)))
        first, second = (json.loads(line)["results"] for line in lines)
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return fail("IA_SIGLUS_REAL_WORKER_JSON_INVALID", str(exc))
    if len(first) != len(items) or len(second) != len(items):
        return fail("IA_SIGLUS_REAL_WORKER_RESULT_COUNT")
    if first != second:
        return fail("IA_SIGLUS_REAL_WORKER_CACHE_MISMATCH")

    outputs = {row["id"]: row.get("translated", "") for row in first}
    if any(not value for value in outputs.values()):
        errors = {
            row["id"]: row.get("error", "IA_SIGLUS_TRANSLATION_RESULT_MISSING")
            for row in first if not row.get("translated")
        }
        safe_errors = json.dumps(errors, ensure_ascii=True, sort_keys=True)
        return fail("IA_SIGLUS_REAL_WORKER_TRANSLATION_REJECTED", safe_errors)
    if JAPANESE.search(outputs[1]) or not SPANISH.search(outputs[1]):
        return fail("IA_SIGLUS_REAL_JA_ES_QUALITY", outputs[1])
    if "Thank you" in outputs[2] or "help" in outputs[2].lower() or not SPANISH.search(outputs[2]):
        return fail("IA_SIGLUS_REAL_EN_ES_QUALITY", outputs[2])
    if JAPANESE.search(outputs[3]) or "Thank you" in outputs[3] or not SPANISH.search(outputs[3]):
        return fail("IA_SIGLUS_REAL_MIXED_LANGUAGE_QUALITY", outputs[3])
    if "%s" not in outputs[4] or r"\n" not in outputs[4] or "{player}" not in outputs[4]:
        return fail("IA_SIGLUS_REAL_PLACEHOLDER_PRESERVATION", outputs[4])
    if CHOICE_ENGLISH.search(outputs[5]) or not SPANISH.search(outputs[5]) or not CHOICE_LIKES.search(outputs[5]):
        return fail("IA_SIGLUS_REAL_CHOICE_LIKES_QUALITY", outputs[5])
    if CHOICE_ENGLISH.search(outputs[6]) or not SPANISH.search(outputs[6]) or not CHOICE_DISLIKES.search(outputs[6]):
        return fail("IA_SIGLUS_REAL_CHOICE_DISLIKES_QUALITY", outputs[6])

    database = cache / "IA Traductora" / ".local" / "SiglusBeta" / "cache" / "translation-memory-v2.sqlite3"
    if not database.is_file() or database.stat().st_size == 0:
        return fail("IA_SIGLUS_REAL_MEMORY_NOT_PERSISTED")
    print("IA_SIGLUS_REAL_OPUS_JA_ES_EN_ES_MIXED_CHOICES_PLACEHOLDERS_AND_SQLITE_CACHE_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
