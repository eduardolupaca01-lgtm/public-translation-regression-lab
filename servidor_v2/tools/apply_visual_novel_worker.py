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

            nw_profile=(self.game/"nw.dll").is_file() and (self.game/"node.dll").is_file()
            if nw_profile:
                content=self.game
                for rel in ("index.html","data/ENGINE.js","data/SCRIPTS.js","data/lib/boot.js","nw.dll","node.dll"):
                    file=content/rel
                    if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=(1024 if rel=="nw.dll" else 256 if rel=="node.dll" else 64)*1024*1024:
                        raise ValueError("IA_VISUAL_NOVEL_PROFILE_INVALID")
            else:
                resources=self.game/"resources"
                content=resources/"app"
                for part in (resources,content):
                    if part.is_symlink() or not part.is_dir() or getattr(part.lstat(),"st_file_attributes",0)&0x400:
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_LAYOUT_INVALID")
                content=content.resolve(strict=True)
                if not content.is_relative_to(self.game):
                    raise ValueError("IA_VISUAL_NOVEL_ELECTRON_LAYOUT_INVALID")
                for rel in ("index.html","data/ENGINE.js","data/SCRIPTS.js","data/lib/boot.js","package.json"):
                    file=content/rel
                    if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=64*1024*1024:
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_PROFILE_INVALID")
                try:
                    package=json.loads((content/"package.json").read_text("utf-8"))
                    main=package.get("main")
                    main_path=Path(main) if isinstance(main,str) else Path("")
                    if (not isinstance(main,str) or not main or main_path.is_absolute() or
                        ".." in main_path.parts or ":" in main or "\\" in main):
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_PACKAGE_INVALID")
                    main_file=content.joinpath(*main_path.parts)
                    if main_file.is_symlink() or not main_file.is_file() or main_file.stat().st_size>4*1024*1024:
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_MAIN_INVALID")
                    main_source="".join(main_file.read_text("utf-8",errors="strict").lower().split())
                    if (not ("require('electron')" in main_source or 'require("electron")' in main_source) or
                        "browserwindow" not in main_source or "nodeintegration:true" not in main_source or
                        "contextisolation:false" not in main_source or "loadfile('index.html')" not in main_source):
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_RENDERER_UNAVAILABLE")
                except (OSError,ValueError,TypeError,json.JSONDecodeError) as exc:
                    if str(exc).startswith("IA_VISUAL_NOVEL_"):
                        raise
                    raise ValueError("IA_VISUAL_NOVEL_ELECTRON_PACKAGE_INVALID") from exc
                icu=self.game/"icudtl.dat"
                snapshots=(self.game/"v8_context_snapshot.bin",self.game/"snapshot_blob.bin")
                if icu.is_symlink() or not icu.is_file() or not 0<icu.stat().st_size<=128*1024*1024:
                    raise ValueError("IA_VISUAL_NOVEL_ELECTRON_RUNTIME_INVALID")
                if not any(not item.is_symlink() and item.is_file() and 0<item.stat().st_size<=64*1024*1024 for item in snapshots):
                    raise ValueError("IA_VISUAL_NOVEL_ELECTRON_RUNTIME_INVALID")
                for part in (content,content.parent,content.parent.parent):
                    if part.is_symlink() or getattr(part.lstat(),"st_file_attributes",0)&0x400:
                        raise ValueError("IA_VISUAL_NOVEL_ELECTRON_REPARSE_POINT")

            self.content=content.resolve(strict=True)
            self.visual_novel=True
            expected=self.game/"IA Traductora"/".local"/"VisualNovel"/"engine"
            if not engine.samefile(expected) or engine.resolve(strict=True)!=expected or engine.is_symlink():
                raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
            if any(getattr(p.lstat(),"st_file_attributes",0)&0x400 for p in
                   (expected,expected.parent,expected.parent.parent,expected.parent.parent.parent)):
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

    # Dispatch before all other modes, including SIGLUS self-test and the JSON pilot.
    anchor = "    args=p.parse_args()\n    try:\n"
    mode = anchor + '''        if args.visual_novel_root is not None:
            allowed={"visual_novel_root","parent_pid","diagnostic_file"}
            if (args.parent_pid<=0 or os.name!="nt" or
                any(k not in allowed and v!=p.get_default(k) for k,v in vars(args).items())):
                raise ValueError("IA_VISUAL_NOVEL_ARGUMENTOS_INVALIDOS")
            vn_root=args.visual_novel_root
            if vn_root.is_symlink() or not vn_root.is_dir():
                raise ValueError("IA_VISUAL_NOVEL_ROOT_INVALID")
            vn_engine=vn_root/"IA Traductora"/".local"/"VisualNovel"/"engine"
            if not vn_engine.is_dir():
                raise ValueError("IA_VISUAL_NOVEL_MODELOS_NO_INSTALADOS")
            # NTFS can present long paths and 8.3 aliases for the same file.
            # Verify identity against the installed worker and refuse junctions.
            for part in (vn_engine, vn_engine.parent, vn_engine.parent.parent, vn_engine.parent.parent.parent):
                if part.is_symlink() or getattr(part.lstat(),"st_file_attributes",0)&0x400:
                    raise ValueError("IA_VISUAL_NOVEL_ENGINE_REPARSE_POINT")
            if getattr(sys,"frozen",False) and not Path(sys.executable).samefile(vn_engine/"IATraductora.exe"):
                raise ValueError("IA_VISUAL_NOVEL_WORKER_LOCATION_INVALID")
            vn_root=vn_root.resolve(strict=True)
            vn_engine=vn_engine.resolve(strict=True)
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
        "        dest=publish(service,http.server_port)\n        monitor_game_lifetime(http,parent_pid)\n",
        "        monitor_game_lifetime(http,parent_pid)\n        dest=publish(service,http.server_port)\n        if getattr(service,\"visual_novel\",False):\n            write_startup_code(diagnostic_file,\"IA_VISUAL_NOVEL_SESSION_READY\")\n",
        "IA_VISUAL_NOVEL_SESSION_READY_ANCHOR_MISMATCH",
    )



    source = once(
        source,
        "        code=safe_startup_code(exc)\n        write_startup_code(args.diagnostic_file,code)\n",
        "        code=safe_startup_code(exc)\n        if args.visual_novel_root is not None and re.fullmatch(r\"IA_VISUAL_NOVEL_[A-Z0-9_]{1,64}\",str(exc)): code=str(exc)\n        write_startup_code(args.diagnostic_file,code)\n        if args.visual_novel_root is not None and sys.stderr is not None:\n            sys.stderr.write(code+\"\\n\")\n            sys.stderr.flush()\n",
        "IA_VISUAL_NOVEL_ERROR_DIAGNOSTIC_ANCHOR_MISMATCH",
    )

    source = once(
        source,
        '        filename=directory/"translation-memory-v2.sqlite3"\n',
        '''        filename=directory/"translation-memory-v2.sqlite3"
        if namespace=="VisualNovel":
            for part in (root.parent.parent, root.parent, root, directory):
                if part.is_symlink() or getattr(part.lstat(),"st_file_attributes",0)&0x400:
                    raise RuntimeError("IA_CACHE_RUTA_NO_SEGURA")
            for suffix in ("","-wal","-shm","-journal"):
                target=directory/(filename.name+suffix)
                if target.is_symlink() or (target.exists() and
                        (not target.is_file() or target.stat().st_nlink!=1 or
                         getattr(target.lstat(),"st_file_attributes",0)&0x400)):
                    raise RuntimeError("IA_CACHE_ARCHIVO_AJENO")
''',
        "IA_VISUAL_NOVEL_CACHE_PATH_ANCHOR_MISMATCH",
    )
    compile(source, str(WORKER), "exec")
    WORKER.write_text(source, encoding="utf-8", newline="\n")
    print("IA_VISUAL_NOVEL_WORKER_OVERLAY_APPLIED")

if __name__ == "__main__":
    apply()
