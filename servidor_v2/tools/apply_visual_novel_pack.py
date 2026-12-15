#!/usr/bin/env python3
"""Apply the isolated Visual Novel bridge packaging overlay after legacy source composition."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "tools" / "pack.py"
BEGIN = "# IA_VISUAL_NOVEL_PACK_OVERLAY_BEGIN"
END = "# IA_VISUAL_NOVEL_PACK_OVERLAY_END"

def apply():
    source = PACK.read_text("utf-8")
    if BEGIN in source and END in source:
        print("IA_VISUAL_NOVEL_PACK_OVERLAY_ALREADY_APPLIED")
        return
    signature = "siglus_live_probe=None,siglus_live_hook=None):"
    if source.count(signature) != 1:
        raise RuntimeError("IA_VISUAL_NOVEL_PACK_SIGNATURE_MISMATCH")
    source = source.replace(signature, "siglus_live_probe=None,siglus_live_hook=None,visual_novel_bridge=None):")
    files_anchor = ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n'
    if source.count(files_anchor) != 1:
        raise RuntimeError("IA_VISUAL_NOVEL_PACK_FILES_ANCHOR_MISMATCH")
    block = ''' files={"IATraductora.exe":worker,"IATraductora.js":plugin}
 # IA_VISUAL_NOVEL_PACK_OVERLAY_BEGIN
 if visual_novel_bridge is not None:
  if (visual_novel_bridge.is_symlink() or not visual_novel_bridge.is_file()
      or not 0<visual_novel_bridge.stat().st_size<=256*1024
      or visual_novel_bridge.resolve()==out.resolve()):
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_ASSET_INVALIDO")
  bridge=visual_novel_bridge.read_bytes()
  if not bridge.startswith(b"(function (root)") or b"ia-visual-novel-live-v1" not in bridge:
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_NO_VERIFICADO")
  bridge.decode("utf-8",errors="strict")
  files["visual-novel/visual_novel_live.js"]=visual_novel_bridge
 # IA_VISUAL_NOVEL_PACK_OVERLAY_END
'''
    source = source.replace(files_anchor, block)
    cli_anchor = " a.add_argument('--siglus-live-hook',type=Path)\n"
    if source.count(cli_anchor) != 1:
        raise RuntimeError("IA_VISUAL_NOVEL_PACK_CLI_ANCHOR_MISMATCH")
    source = source.replace(cli_anchor, cli_anchor + " a.add_argument('--visual-novel-bridge',type=Path)\n")
    call_anchor = "siglus_live_hook=args.siglus_live_hook)\n"
    if source.count(call_anchor) != 1:
        raise RuntimeError("IA_VISUAL_NOVEL_PACK_CALL_ANCHOR_MISMATCH")
    source = source.replace(call_anchor, "siglus_live_hook=args.siglus_live_hook,visual_novel_bridge=args.visual_novel_bridge)\n")
    PACK.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_PACK_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
