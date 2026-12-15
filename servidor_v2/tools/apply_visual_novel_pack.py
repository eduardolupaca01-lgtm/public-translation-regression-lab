from pathlib import Path


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"IA_VISUAL_NOVEL_PACK_ANCHOR_{label}:{count}")
    return source.replace(old, new, 1)


def apply(source: str) -> str:
    source = once(
        source,
        "siglus_live_hook=None):",
        "siglus_live_hook=None,visual_novel_bridge=None,visual_novel_launcher=None):",
        "SIGNATURE",
    )
    source = once(
        source,
        ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n',
        ' files={"IATraductora.exe":worker,"IATraductora.js":plugin}\n'
        ' if visual_novel_bridge is not None:\n'
        '  if visual_novel_bridge.is_symlink() or not visual_novel_bridge.is_file() or not 0<visual_novel_bridge.stat().st_size<=256*1024:\n'
        '   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_ASSET_INVALIDO")\n'
        '  bridge=visual_novel_bridge.read_bytes()\n'
        '  if not bridge.startswith(b"(function (root)") or b"ia-visual-novel-live-v1" not in bridge:\n'
        '   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_NO_VERIFICADO")\n'
        '  bridge.decode("utf-8",errors="strict")\n'
        '  files["visual-novel/visual_novel_live.js"]=visual_novel_bridge\n'
        ' if visual_novel_launcher is not None:\n'
        '  if visual_novel_launcher.is_symlink() or not visual_novel_launcher.is_file() or not 1024<=visual_novel_launcher.stat().st_size<=16*1024*1024:\n'
        '   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_ASSET_INVALIDO")\n'
        '  if not visual_novel_launcher.read_bytes().startswith(b"MZ"):\n'
        '   raise ValueError("IA_VISUAL_NOVEL_LAUNCHER_PE_INVALIDO")\n'
        '  files["visual-novel/Visual Novel IA.exe"]=visual_novel_launcher\n',
        "ASSET_MAP",
    )
    source = once(
        source,
        " a.add_argument('--siglus-live-hook',type=Path)\n",
        " a.add_argument('--siglus-live-hook',type=Path)\n"
        " a.add_argument('--visual-novel-bridge',type=Path)\n"
        " a.add_argument('--visual-novel-launcher',type=Path)\n",
        "CLI_ARGUMENTS",
    )
    source = once(
        source,
        "siglus_live_hook=args.siglus_live_hook",
        "siglus_live_hook=args.siglus_live_hook,visual_novel_bridge=args.visual_novel_bridge,visual_novel_launcher=args.visual_novel_launcher",
        "BUILD_CALL",
    )
    return source


def main() -> None:
    path = Path(__file__).with_name("pack.py")
    source = path.read_text(encoding="utf-8")
    updated = apply(source)
    if updated == source:
        raise SystemExit("IA_VISUAL_NOVEL_PACK_NO_CHANGE")
    compile(updated, str(path), "exec")
    path.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
