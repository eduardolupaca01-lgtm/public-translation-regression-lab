#!/usr/bin/env python3
"""Apply the isolated Visual Novel bridge packaging overlay after legacy source composition."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "tools" / "pack.py"
BEGIN = "# IA_VISUAL_NOVEL_PACK_OVERLAY_BEGIN"
END = "# IA_VISUAL_NOVEL_PACK_OVERLAY_END"

def once(source, old, new, code):
    if source.count(old) != 1:
        raise RuntimeError(code)
    return source.replace(old, new, 1)

def apply():
    source = PACK.read_text("utf-8")
    if BEGIN not in source or END not in source:
        lines = source.splitlines(keepends=True)
        build_defs = [i for i,line in enumerate(lines) if line.startswith("def build(")]
        if len(build_defs) != 1:
            raise RuntimeError("IA_VISUAL_NOVEL_PACK_BUILD_DECLARATION_MISMATCH")
        i = build_defs[0]
        if "visual_novel_bridge=" not in lines[i]:
            line = lines[i]
            ending = line.rfind("):")
            if ending < 0:
                raise RuntimeError("IA_VISUAL_NOVEL_PACK_BUILD_SIGNATURE_UNSUPPORTED")
            lines[i] = line[:ending] + ",visual_novel_bridge=None" + line[ending:]
        source = "".join(lines)

        files_anchor = ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n'
        if BEGIN not in source:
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
            source = once(source, files_anchor, block, "IA_VISUAL_NOVEL_PACK_FILES_ANCHOR_MISMATCH")

        if "a.add_argument('--visual-novel-bridge'" not in source:
            lines = source.splitlines(keepends=True)
            cli_lines = [i for i,line in enumerate(lines) if "a.add_argument('--siglus-live-hook'" in line]
            if len(cli_lines) != 1:
                raise RuntimeError("IA_VISUAL_NOVEL_PACK_CLI_ANCHOR_MISMATCH")
            lines.insert(cli_lines[0]+1, "  a.add_argument('--visual-novel-bridge',type=Path)\n")
            source = "".join(lines)

        if "visual_novel_bridge=args.visual_novel_bridge" not in source:
            lines = source.splitlines(keepends=True)
            call_lines = [i for i,line in enumerate(lines) if line.lstrip().startswith("build(args.bootstrap,")]
            if len(call_lines) != 1:
                raise RuntimeError("IA_VISUAL_NOVEL_PACK_CALL_ANCHOR_MISMATCH")
            line = lines[call_lines[0]]
            close = line.rfind(")")
            if close < 0:
                raise RuntimeError("IA_VISUAL_NOVEL_PACK_CALL_SYNTAX")
            prefix = line[:close]
            separator = "" if prefix.rstrip().endswith(",") else ","
            lines[call_lines[0]] = prefix + separator + "visual_novel_bridge=args.visual_novel_bridge" + line[close:]
            source = "".join(lines)

        PACK.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_PACK_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
