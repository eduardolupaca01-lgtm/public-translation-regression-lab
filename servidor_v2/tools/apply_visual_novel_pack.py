#!/usr/bin/env python3
"""Apply Visual Novel bridge and launcher assets after legacy pack composition."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "tools" / "pack.py"

def once(source, old, new, code):
    if source.count(old) != 1:
        raise RuntimeError(code)
    return source.replace(old, new, 1)

def apply():
    source = PACK.read_text("utf-8")
    match = re.search(r"^def build\(([^\n]+)\):$", source, re.M)
    if not match:
        raise RuntimeError("IA_VISUAL_NOVEL_PACK_BUILD_DECLARATION_MISMATCH")
    signature = match.group(1)
    if "visual_novel_bridge=" not in signature:
        signature += ",visual_novel_bridge=None"
    if "visual_novel_launcher=" not in signature:
        signature += ",visual_novel_launcher=None"
    source = source[:match.start(1)] + signature + source[match.end(1):]

    bridge_line = '  files["visual-novel/visual_novel_live.js"]=visual_novel_bridge\n'
    if bridge_line not in source:
        files_anchor = ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n'
        block = ''' files={"IATraductora.exe":worker,"IATraductora.js":plugin}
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
'''
        source = once(source, files_anchor, block, "IA_VISUAL_NOVEL_PACK_FILES_ANCHOR_MISMATCH")
    if 'files["visual-novel/Visual Novel IA.exe"]' not in source:
        source = source.replace(
            bridge_line,
            bridge_line + ''' if visual_novel_launcher is not None:
  if (visual_novel_launcher.is_symlink() or not visual_novel_launcher.is_file()
      or not 1024<=visual_novel_launcher.stat().st_size<=16*1024*1024
      or visual_novel_launcher.resolve()==out.resolve()):
   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_ASSET_INVALIDO")
  raw=visual_novel_launcher.read_bytes()
  if not raw.startswith(b"MZ"):
   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_PE_INVALIDO")
  files["visual-novel/Visual Novel IA.exe"]=visual_novel_launcher
'''
        )

    cli = " a.add_argument('--siglus-live-hook',type=Path)\n"
    if "a.add_argument('--visual-novel-bridge'" not in source:
        if source.count(cli) != 1:
            raise RuntimeError("IA_VISUAL_NOVEL_PACK_CLI_ANCHOR_MISMATCH")
        source = source.replace(cli, cli + " a.add_argument('--visual-novel-bridge',type=Path)\n")
    if "a.add_argument('--visual-novel-launcher'" not in source:
        bridge_cli = " a.add_argument('--visual-novel-bridge',type=Path)\n"
        source = once(source, bridge_cli, bridge_cli + " a.add_argument('--visual-novel-launcher',type=Path)\n",
                      "IA_VISUAL_NOVEL_PACK_LAUNCHER_CLI_ANCHOR_MISMATCH")

    call = "siglus_live_hook=args.siglus_live_hook"
    if "visual_novel_bridge=args.visual_novel_bridge" not in source:
        source = once(source, call, call + ",visual_novel_bridge=args.visual_novel_bridge",
                      "IA_VISUAL_NOVEL_PACK_CALL_ANCHOR_MISMATCH")
    if "visual_novel_launcher=args.visual_novel_launcher" not in source:
        source = once(source, "visual_novel_bridge=args.visual_novel_bridge",
                      "visual_novel_bridge=args.visual_novel_bridge,visual_novel_launcher=args.visual_novel_launcher",
                      "IA_VISUAL_NOVEL_PACK_LAUNCHER_CALL_ANCHOR_MISMATCH")

    compile(source, str(PACK), "exec")
    PACK.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_PACK_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
