from pathlib import Path


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"IA_VISUAL_NOVEL_PACK_ANCHOR_{label}:{count}")
    return source.replace(old, new, 1)


def apply(source: str) -> str:
    source = once(
        source,
        "    siglus_live_hook=None,\n",
        "    siglus_live_hook=None,\n    visual_novel_bridge=None,\n",
        "SIGNATURE",
    )
    source = once(
        source,
        "    if siglus_live_hook is not None:\n        files['siglus-live/siglus_live.js'] = siglus_live_hook\n",
        "    if siglus_live_hook is not None:\n        files['siglus-live/siglus_live.js'] = siglus_live_hook\n"
        "    if visual_novel_bridge is not None:\n"
        "        files['visual-novel/visual_novel_live.js'] = visual_novel_bridge\n",
        "ASSET_MAP",
    )
    source = once(
        source,
        "    parser.add_argument('--siglus-live-hook', type=Path)\n",
        "    parser.add_argument('--siglus-live-hook', type=Path)\n"
        "    parser.add_argument('--visual-novel-bridge', type=Path)\n",
        "CLI_ARGUMENT",
    )
    source = once(
        source,
        "        siglus_live_hook=args.siglus_live_hook,\n",
        "        siglus_live_hook=args.siglus_live_hook,\n"
        "        visual_novel_bridge=args.visual_novel_bridge,\n",
        "BUILD_CALL",
    )
    if "Visual Novel IA.exe" in source or "visual_novel_launcher" in source:
        raise SystemExit("IA_VISUAL_NOVEL_SEPARATE_LAUNCHER_FORBIDDEN")
    return source


def main() -> None:
    path = Path(__file__).with_name("pack.py")
    source = path.read_text(encoding="utf-8")
    updated = apply(source)
    if updated == source:
        raise SystemExit("IA_VISUAL_NOVEL_PACK_NO_CHANGE")
    path.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
