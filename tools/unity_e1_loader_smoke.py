"""Download the pinned official BepInEx archive and exercise E1 install/restore in a temp game."""
from __future__ import annotations

import argparse
import hashlib
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unity_e1.loader_installer import install_bepinex5, restore_bepinex5


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--architecture", choices=("x86", "x64"), default="x64")
    args = parser.parse_args()

    plugin = Path(args.plugin).read_bytes()
    profile = {
        "state": "certified",
        "installable": True,
        "key": "platform=windows;unity=2022.3.17f1;backend=mono;arch={};loader=bepinex@5.4.23.6".format(args.architecture),
    }

    with tempfile.TemporaryDirectory(prefix="unity-e1-bepinex-smoke-") as td:
        root = Path(td)
        plugin_sha256 = hashlib.sha256(plugin).hexdigest()
        installed = install_bepinex5(root, args.architecture, plugin, profile, expected_plugin_sha256=plugin_sha256)
        if installed.get("loader_installed_by_e1") is not True:
            raise RuntimeError("E1 did not install the expected pinned BepInEx loader")
        if not (root / "BepInEx" / "core" / "BepInEx.dll").is_file():
            raise RuntimeError("BepInEx core DLL missing after installation")
        plugin_target = root / "BepInEx" / "plugins" / "IA Traductora" / "UnityE1.Mono.dll"
        if not plugin_target.is_file() or plugin_target.read_bytes() != plugin:
            raise RuntimeError("Unity E1 plugin missing or changed after installation")
        restored = restore_bepinex5(root, game_closed=True)
        if not restored.get("restored") or (root / "BepInEx").exists():
            raise RuntimeError("BepInEx install did not restore transactionally")
        print("UNITY_E1_BEPINEX_INSTALL_RESTORE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
