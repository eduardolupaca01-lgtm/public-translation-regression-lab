#!/usr/bin/env python3
"""Apply Visual Novel worker-only namespace overlay after legacy source composition."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "worker" / "IATraductora.py"
BEGIN = "# IA_VISUAL_NOVEL_WORKER_NAMESPACE_BEGIN"
END = "# IA_VISUAL_NOVEL_WORKER_NAMESPACE_END"

def apply():
    source = WORKER.read_text("utf-8")
    if BEGIN in source and END in source:
        print("IA_VISUAL_NOVEL_WORKER_NAMESPACE_ALREADY_APPLIED")
        return
    anchor = "        self.memory=TranslationMemory(self.game)\n"
    if source.count(anchor) != 1:
        raise RuntimeError("IA_VISUAL_NOVEL_WORKER_NAMESPACE_ANCHOR_MISMATCH")
    replacement = (
        "        # " + BEGIN + "\n"
        "        self.memory=TranslationMemory(self.game,namespace="
        "\"VisualNovel\" if visual_novel_mode else \"SiglusBeta\" if getattr(self,\"siglus\",False) else \"Rpg\")\n"
        "        # " + END + "\n"
    )
    source = source.replace(anchor, replacement)
    WORKER.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_WORKER_NAMESPACE_APPLIED")

if __name__ == "__main__":
    apply()
