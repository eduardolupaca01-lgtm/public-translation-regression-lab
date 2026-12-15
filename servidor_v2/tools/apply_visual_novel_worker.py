#!/usr/bin/env python3
"""Apply Visual Novel worker mode after all legacy multi-engine source overlays."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "worker" / "IATraductora.py"

def once(source, old, new, code):
    if source.count(old) != 1:
        raise RuntimeError(code)
    return source.replace(old, new, 1)

def apply():
    source = WORKER.read_text("utf-8")

    source = once(
        source,
        "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False,hybrid_session=None):",
        "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False,hybrid_session=None,visual_novel_mode=False):",
        "IA_VISUAL_NOVEL_WORKER_SIGNATURE_MISMATCH",
    )

    source = once(
        source,
        "        self.web=web_mode\n",
        "        self.web=web_mode\n        self.visual_novel=False\n",
        "IA_VISUAL_NOVEL_WORKER_PROFILE_FLAG_ANCHOR_MISMATCH",
    )

    anchor = "        self.hybrid_session=hybrid_session\n        self.hybrid_parent=0\n        if hybrid_session is not None:\n"
    branch = '''        self.hybrid_session=hybrid_session
        self.hybrid_parent=0
        if visual_novel_mode:
            if self.halva or web_mode or rpgxp_mode or hybrid_session is not None:
                raise ValueError("IA_VISUAL_NOVEL_ARGUMENTOS_INVALIDOS")
            root=Path(game)
            if root.is_symlink():
                raise ValueError("IA_VISUAL_NOVEL_ROOT_INVALID")
            self.game=root.resolve(strict=True)
            if not self.game.is_dir():
                raise ValueError("IA_VISUAL_NOVEL_ROOT_INVALID")
            for rel in ("index.html","data/ENGINE.js","data/SCRIPTS.js","nw.dll","node.dll","data/lib/boot.js"):
                file=self.game/rel
                if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=64*1024*1024:
                    raise ValueError("IA_VISUAL_NOVEL_PROFILE_INVALID")
            self.content=self.game
            self.visual_novel=True
            expected=self.game/"IA Traductora"/".local"/"VisualNovel"/"engine"
            if engine.absolute()!=expected.absolute():
                raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
        elif hybrid_session is not None:
'''
    source = once(source, anchor, branch, "IA_VISUAL_NOVEL_WORKER_MODE_ANCHOR_MISMATCH")

    source = once(
        source,
        '        self.memory=TranslationMemory(self.game)\n',
        '        self.memory=TranslationMemory(self.game,namespace="VisualNovel" if visual_novel_mode else "SiglusBeta" if getattr(self,"siglus",False) else "Rpg")\n',
        "IA_VISUAL_NOVEL_WORKER_NAMESPACE_ANCHOR_MISMATCH",
    )

    source = once(
        source,
        '    p.add_argument("--game-root",type=Path)\n',
        '    p.add_argument("--game-root",type=Path)\n    p.add_argument("--visual-novel-root",type=Path)\n',
        "IA_VISUAL_NOVEL_WORKER_CLI_ANCHOR_MISMATCH",
    )

    anchor = "        if args.rpg_hybrid_session is not None:\n"
    mode = '''        if args.visual_novel_root is not None:
            if (args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.renpy_root is not None or args.godot_root is not None or args.unity_ra_exe is not None or
                args.siglus_live or args.siglus_batch or args.rpgxp_lab or args.mv_json_pilot or args.mv_json_direct or
                args.rpg_hybrid_session is not None or args.parent_pid<=0 or os.name!="nt"):
                raise ValueError("IA_VISUAL_NOVEL_ARGUMENTOS_INVALIDOS")
            vn_root=args.visual_novel_root
            if vn_root.is_symlink() or not vn_root.is_dir():
                raise ValueError("IA_VISUAL_NOVEL_ROOT_INVALID")
            vn_engine=vn_root/"IA Traductora"/".local"/"VisualNovel"/"engine"
            if vn_engine.is_symlink() or not vn_engine.is_dir():
                raise ValueError("IA_VISUAL_NOVEL_MODELOS_NO_INSTALADOS")
            for name in ("IATraductora.exe",
                         "models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
                         "models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
                         "models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json",
                         "models/opus_ja_es/OPUS_LICENSE.txt",
                         "models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
                         "models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
                         "models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json",
                         "models/opus_en_es/OPUS_LICENSE.txt"):
                item=vn_engine/name
                if item.is_symlink() or not item.is_file() or item.stat().st_size<=0:
                    raise ValueError("IA_VISUAL_NOVEL_MODELOS_INCOMPLETOS")
            service=Service(vn_root,vn_engine,visual_novel_mode=True)
            write_startup_code(args.diagnostic_file,"IA_VISUAL_NOVEL_WORKER_VALIDADO")
            run(service,args.parent_pid,args.diagnostic_file)
            return
        if args.rpg_hybrid_session is not None:
'''
    source = once(source, anchor, mode, "IA_VISUAL_NOVEL_WORKER_MAIN_ANCHOR_MISMATCH")

    source = once(
        source,
        '        if namespace not in ("Rpg","SiglusBeta"):',
        '        if namespace not in ("Rpg","SiglusBeta","VisualNovel"):',
        "IA_VISUAL_NOVEL_CACHE_NAMESPACE_ANCHOR_MISMATCH",
    )

    source = once(
        source,
        '    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA|SIGLUS)_[A-Z0-9_]{1,64}",str(error)):return str(error)',
        '    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA|SIGLUS|VISUAL_NOVEL)_[A-Z0-9_]{1,64}",str(error)):return str(error)',
        "IA_VISUAL_NOVEL_SAFE_DIAGNOSTIC_ANCHOR_MISMATCH",
    )

    source = once(
        source,
        "        dest=publish(service,http.server_port)\n        monitor_game_lifetime(http,parent_pid)\n",
        "        dest=publish(service,http.server_port)\n        if getattr(service,\"visual_novel\",False):\n            write_startup_code(diagnostic_file,\"IA_VISUAL_NOVEL_SESSION_READY\")\n        monitor_game_lifetime(http,parent_pid)\n",
        "IA_VISUAL_NOVEL_SESSION_READY_ANCHOR_MISMATCH",
    )

    source = once(
        source,
        '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore:\\n            # Emit only a stable diagnostic code; never print paths, model\\n            # configuration, or extracted game dialogue to the console pipe.\\n            sys.stderr.write(code+"\\\\n")\\n            sys.stderr.flush()',
        '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore or args.visual_novel_root is not None:\\n            # Emit only a stable diagnostic code; never print paths, model\\n            # configuration, or extracted game dialogue to the console pipe.\\n            sys.stderr.write(code+"\\\\n")\\n            sys.stderr.flush()',
        "IA_VISUAL_NOVEL_ERROR_LOG_ANCHOR_MISMATCH",
    )

    WORKER.write_text(source, encoding="utf-8", newline="\n")
    compile(source, str(WORKER), "exec")
    print("IA_VISUAL_NOVEL_WORKER_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
