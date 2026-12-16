from pathlib import Path
import re


def apply(source: str) -> str:
    match = re.search(r"^def build\(([^\n]+)\):$", source, re.M)
    if not match:
        raise SystemExit("IA_VISUAL_NOVEL_PACK_BUILD_SIGNATURE_MISSING")
    signature = match.group(1)
    for name in ("visual_novel_bridge", "visual_novel_launcher"):
        if name + "=" not in signature:
            signature += "," + name + "=None"
    source = source[:match.start(1)] + signature + source[match.end(1):]

    files_anchor = ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n'
    if 'files["visual-novel/visual_novel_live.js"]' not in source:
        if source.count(files_anchor) != 1:
            raise SystemExit("IA_VISUAL_NOVEL_PACK_FILES_ANCHOR:" + str(source.count(files_anchor)))
        source = source.replace(files_anchor, files_anchor + ''' if (visual_novel_bridge is None)!=(visual_novel_launcher is None):
  raise ValueError("IA_VISUAL_NOVEL_PAQUETE_INCOMPLETO")
 if visual_novel_bridge is not None:
  if visual_novel_bridge.is_symlink() or not visual_novel_bridge.is_file() or not 0<visual_novel_bridge.stat().st_size<=256*1024:
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_ASSET_INVALIDO")
  bridge=visual_novel_bridge.read_bytes()
  if not bridge.startswith(b"(function (root)") or b"ia-visual-novel-live-v1" not in bridge:
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_NO_VERIFICADO")
  bridge.decode("utf-8",errors="strict")
  files["visual-novel/visual_novel_live.js"]=visual_novel_bridge
 if visual_novel_launcher is not None:
  if visual_novel_launcher.is_symlink() or not visual_novel_launcher.is_file() or not 1024<=visual_novel_launcher.stat().st_size<=16*1024*1024:
   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_ASSET_INVALIDO")
  if not visual_novel_launcher.read_bytes().startswith(b"MZ"):
   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_PE_INVALIDO")
  files["visual-novel/Visual Novel IA.exe"]=visual_novel_launcher
''', 1)

    cli_anchor = "a.add_argument('--siglus-live-hook',type=Path)"
    if "a.add_argument('--visual-novel-bridge'" not in source:
        if source.count(cli_anchor) != 1:
            raise SystemExit("IA_VISUAL_NOVEL_PACK_CLI_ANCHOR:" + str(source.count(cli_anchor)))
        source = source.replace(cli_anchor, cli_anchor + "\n a.add_argument('--visual-novel-bridge',type=Path)\n a.add_argument('--visual-novel-launcher',type=Path)", 1)

    call_anchor = "siglus_live_hook=args.siglus_live_hook"
    if "visual_novel_bridge=args.visual_novel_bridge" not in source:
        if source.count(call_anchor) != 1:
            raise SystemExit("IA_VISUAL_NOVEL_PACK_CALL_ANCHOR:" + str(source.count(call_anchor)))
        source = source.replace(call_anchor, call_anchor + ",visual_novel_bridge=args.visual_novel_bridge,visual_novel_launcher=args.visual_novel_launcher", 1)
    return source


def main() -> None:
    path = Path(__file__).with_name("pack.py")
    source = path.read_text(encoding="utf-8")
    updated = apply(source)
    if updated == source:
        raise SystemExit("IA_VISUAL_NOVEL_PACK_NO_CHANGE")
    compile(updated, str(path), "exec")
    path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
