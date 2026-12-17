#!/usr/bin/env python3
"""Add the dedicated x86 BGI launcher and GDI hook to the signed package."""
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
        raise RuntimeError("IA_BGI_PACK_BUILD_SIGNATURE_MISSING")
    signature = match.group(1)
    for name in ("bgi_launcher", "bgi_hook"):
        if name + "=" not in signature:
            signature += "," + name + "=None"
    source = source[:match.start(1)] + signature + source[match.end(1):]

    anchor = ' files["visual-novel/Visual Novel IA.exe"]=visual_novel_launcher\n'
    block = ''' if (bgi_launcher is None)!=(bgi_hook is None):
  raise ValueError("IA_BGI_PAQUETE_INCOMPLETO")
 if bgi_launcher is not None:
  for source,limit,code in ((bgi_launcher,16*1024*1024,"IA_BGI_LAUNCHER_ASSET_INVALIDO"),
                            (bgi_hook,32*1024*1024,"IA_BGI_HOOK_ASSET_INVALIDO")):
   if source.is_symlink() or not source.is_file() or not 1024<=source.stat().st_size<=limit or source.resolve()==out.resolve():
    raise ValueError(code)
   raw=source.read_bytes()
   if raw[:2]!=b"MZ":
    raise ValueError("IA_BGI_PE_INVALIDO")
   offset=int.from_bytes(raw[0x3c:0x40],"little")
   if offset<64 or offset+26>len(raw) or raw[offset:offset+4]!=b"PE\\\\0\\\\0" or int.from_bytes(raw[offset+4:offset+6],"little")!=0x14c or int.from_bytes(raw[offset+24:offset+26],"little")!=0x10b:
    raise ValueError("IA_BGI_X86_INVALIDO")
  files["bgi/BGI IA.exe"]=bgi_launcher
  files["bgi/bgi_live.dll"]=bgi_hook
'''
    source = once(source, anchor, anchor + block, "IA_BGI_PACK_ASSET_ANCHOR_MISMATCH")

    cli_anchor = "a.add_argument('--visual-novel-launcher',type=Path)"
    source = once(source, cli_anchor, cli_anchor +
                  "\n a.add_argument('--bgi-launcher',type=Path)\n a.add_argument('--bgi-hook',type=Path)",
                  "IA_BGI_PACK_CLI_ANCHOR_MISMATCH")

    call_anchor = "visual_novel_launcher=args.visual_novel_launcher"
    source = once(source, call_anchor, call_anchor +
                  ",bgi_launcher=args.bgi_launcher,bgi_hook=args.bgi_hook",
                  "IA_BGI_PACK_CALL_ANCHOR_MISMATCH")

    compile(source, str(PACK), "exec")
    PACK.write_text(source, encoding="utf-8", newline="\n")
    print("IA_BGI_PACKAGE_OVERLAY_APPLIED")


if __name__ == "__main__":
    apply()
