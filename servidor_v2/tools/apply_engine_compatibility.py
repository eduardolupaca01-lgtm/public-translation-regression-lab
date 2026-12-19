"""Compose the isolated legacy policy after every existing motor overlay.

The approved source and engine files remain exactly as committed; only the
generated shared worker gets a narrowly checked runtime-policy switch.
"""
from __future__ import annotations
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[1]
FLAG_ANCHOR = "def native_quality_reason(lang,original,output):\n"
FLAG = "_IA_LEGACY_QUOTE_COMPAT = False\n\n"
QUOTE_ANCHOR = '    if _SIGLUS_QUOTE_RE.findall(original)!=_SIGLUS_QUOTE_RE.findall(output):\n'
QUOTE_REPLACEMENT = '    if not _IA_LEGACY_QUOTE_COMPAT and _SIGLUS_QUOTE_RE.findall(original)!=_SIGLUS_QUOTE_RE.findall(output):\n'
EARLY_ANCHOR = "def main():\n"
EARLY_REPLACEMENT = (
    "def main():\n"
    "    from engine_compatibility import early_legacy_quote_policy, legacy_quote_policy\n"
    "    global _IA_LEGACY_QUOTE_COMPAT\n"
    "    _IA_LEGACY_QUOTE_COMPAT = early_legacy_quote_policy(sys.argv[1:])\n"
)
DISPATCH_ANCHOR = "    args=p.parse_args()\n    try:\n"
DISPATCH_REPLACEMENT = (
    "    args=p.parse_args()\n"
    "    try:\n"
    "        # IA_ENGINE_COMPATIBILITY_V1: one engine per worker process.\n"
    "        _IA_LEGACY_QUOTE_COMPAT = legacy_quote_policy(args)\n"
)
PATCHES = (
    (FLAG_ANCHOR, FLAG + FLAG_ANCHOR),
    (QUOTE_ANCHOR, QUOTE_REPLACEMENT),
    (EARLY_ANCHOR, EARLY_REPLACEMENT),
    (DISPATCH_ANCHOR, DISPATCH_REPLACEMENT),
)

def apply_source(source):
    if all(after in source for _, after in PATCHES):
        return source
    if any(after in source for _, after in PATCHES):
        raise RuntimeError("IA_ENGINE_COMPATIBILITY_PARTIAL")
    original = source
    for anchor, replacement in PATCHES:
        if source.count(anchor) != 1:
            raise RuntimeError("IA_ENGINE_COMPATIBILITY_ANCHOR")
        source = source.replace(anchor, replacement, 1)
    # Prove that the overlay can be entirely reversed; no unrelated method
    # was edited, and the approved strict gate remains the default.
    restored = source
    for anchor, replacement in reversed(PATCHES):
        restored = restored.replace(replacement, anchor, 1)
    if restored != original:
        raise RuntimeError("IA_ENGINE_COMPATIBILITY_SCOPE")
    compile(source, "IATraductora.py", "exec")
    return source

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--worker", type=Path, default=ROOT/"worker"/"IATraductora.py")
    args = p.parse_args()
    source = args.worker.read_text(encoding="utf8")
    result = apply_source(source)
    if result != source:
        args.worker.write_text(result, encoding="utf8", newline="\n")
    print("IA_ENGINE_COMPATIBILITY_V1_VERIFIED")

if __name__ == "__main__":
    main()
