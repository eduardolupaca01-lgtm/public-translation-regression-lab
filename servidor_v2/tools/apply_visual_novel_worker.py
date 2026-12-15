#!/usr/bin/env python3
"""Apply Visual Novel worker changes after legacy source composition."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "worker" / "IATraductora.py"
BEGIN = "# IA_VISUAL_NOVEL_WORKER_NAMESPACE_BEGIN"
END = "# IA_VISUAL_NOVEL_WORKER_NAMESPACE_END"

def apply():
    source = WORKER.read_text("utf-8")
    signature = "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False):"
    updated_signature = "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False,visual_novel_mode=False):"
    if updated_signature not in source:
        if source.count(signature) != 1:
            raise RuntimeError("IA_VISUAL_NOVEL_WORKER_SIGNATURE_MISMATCH")
        source = source.replace(signature, updated_signature)
    if BEGIN not in source or END not in source:
        anchor = "        self.memory=TranslationMemory(self.game)\n"
        if source.count(anchor) != 1:
            raise RuntimeError("IA_VISUAL_NOVEL_WORKER_NAMESPACE_ANCHOR_MISMATCH")
        replacement = (
            "        " + BEGIN + "\n"
            "        self.memory=TranslationMemory(self.game,namespace="
            "\"VisualNovel\" if visual_novel_mode else \"SiglusBeta\" if getattr(self,\"siglus\",False) else \"Rpg\")\n"
            "        " + END + "\n"
        )
        source = source.replace(anchor, replacement)
    WORKER.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_WORKER_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
