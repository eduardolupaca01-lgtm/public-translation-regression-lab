#!/usr/bin/env python3
"""Apply the isolated BGI/Ethornell worker profile after the VNM overlay."""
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
        "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False,hybrid_session=None,visual_novel_mode=False):",
        "    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False,hybrid_session=None,visual_novel_mode=False,bgi_mode=False):",
        "IA_BGI_WORKER_SIGNATURE_MISMATCH",
    )
    source = once(
        source,
        "        self.visual_novel=False\n",
        "        self.visual_novel=False\n        self.bgi=False\n",
        "IA_BGI_WORKER_PROFILE_FLAG_MISMATCH",
    )

    helper_anchor = "class Service:\n"
    helper = r'''def _bgi_worker_regular(path, limit):
    try:
        info = path.lstat()
        return (stat.S_ISREG(info.st_mode)
                and not (getattr(info, "st_file_attributes", 0) & 0x400)
                and 0 < info.st_size <= limit)
    except OSError:
        return False


def _bgi_worker_archive(path):
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & 0x400
                or info.st_size < 16):
            return False
        with path.open("rb") as stream:
            header = stream.read(16)
        if len(header) != 16:
            return False
        if header[:4] == b"Pack" and header[4:12] == b"File    ":
            entry_size = 0x20
        elif header[:12] == b"BURIKO ARC20":
            entry_size = 0x80
        else:
            return False
        count = int.from_bytes(header[12:16], "little")
        return 0 < count <= 0xfffff and 16 + count * entry_size <= info.st_size
    except OSError:
        return False


def _bgi_worker_root(game):
    root = Path(game)
    try:
        root_info = root.lstat()
    except OSError:
        raise ValueError("IA_BGI_ROOT_INVALID") from None
    if (root.is_symlink() or not stat.S_ISDIR(root_info.st_mode)
            or getattr(root_info, "st_file_attributes", 0) & 0x400):
        raise ValueError("IA_BGI_ROOT_INVALID")
    root = root.resolve(strict=True)
    receipt_path = root / ".ia-bgi-install-v1"
    if not _bgi_worker_regular(receipt_path, 16 * 1024):
        raise ValueError("IA_BGI_RECEIPT_INVALID")
    try:
        receipt = json.loads(receipt_path.read_text("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ValueError("IA_BGI_RECEIPT_INVALID") from None
    if not isinstance(receipt, dict) or receipt.get("schema") != "ia-bgi-install-v1":
        raise ValueError("IA_BGI_RECEIPT_INVALID")
    name = receipt.get("game_exe")
    if (not isinstance(name, str) or not name or Path(name).name != name
            or not name.lower().endswith(".exe") or name in (".", "..")):
        raise ValueError("IA_BGI_GAME_EXE_INVALID")
    executable = root / name
    if not _bgi_worker_regular(executable, 128 * 1024 * 1024):
        raise ValueError("IA_BGI_GAME_EXE_INVALID")
    raw = executable.read_bytes()
    if len(raw) < 128 or raw[:2] != b"MZ":
        raise ValueError("IA_BGI_GAME_EXE_INVALID")
    offset = int.from_bytes(raw[60:64], "little")
    if (offset < 64 or offset > 1024 * 1024 or offset + 26 > len(raw)
            or raw[offset:offset+4] != b"PE\0\0"
            or int.from_bytes(raw[offset+4:offset+6], "little") != 0x14c
            or int.from_bytes(raw[offset+24:offset+26], "little") != 0x10b):
        raise ValueError("IA_BGI_GAME_EXE_INVALID")
    lower = raw.lower()
    if b"ethornell" not in lower and b"buriko general interpreter" not in lower:
        raise ValueError("IA_BGI_ENGINE_MARKER_MISSING")
    if b"gdi32.dll" not in lower or b"TextOutA" not in raw:
        raise ValueError("IA_BGI_TEXT_API_UNSUPPORTED")
    expected_sha = receipt.get("game_sha256")
    if (not isinstance(expected_sha, str) or
            not re.fullmatch(r"[0-9a-f]{64}", expected_sha) or
            hashlib.sha256(raw).hexdigest() != expected_sha):
        raise ValueError("IA_BGI_GAME_EXE_CHANGED")
    archives = 0
    for directory in (root, root / "data", root / "Data"):
        try:
            info = directory.lstat()
            if (not stat.S_ISDIR(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & 0x400):
                continue
            for item in directory.iterdir():
                if item.suffix.lower() == ".arc" and _bgi_worker_archive(item):
                    archives += 1
        except OSError:
            continue
    if archives == 0:
        raise ValueError("IA_BGI_ARC_ARCHIVE_MISSING")
    return root


'''
    source = once(source, helper_anchor, helper + helper_anchor, "IA_BGI_WORKER_HELPER_ANCHOR_MISMATCH")

    branch_anchor = "        elif hybrid_session is not None:\n"
    branch = '''        elif bgi_mode:
            if self.halva or web_mode or rpgxp_mode or hybrid_session is not None or visual_novel_mode:
                raise ValueError("IA_BGI_ARGUMENTOS_INVALIDOS")
            self.game=_bgi_worker_root(game)
            self.content=self.game
            self.bgi=True
            expected=self.game/"IA Traductora"/".local"/"BGI"/"engine"
            if engine.is_symlink() or engine.resolve(strict=True)!=expected.resolve(strict=True):
                raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
            for part in (expected,expected.parent,expected.parent.parent,expected.parent.parent.parent):
                if part.is_symlink() or getattr(part.lstat(),"st_file_attributes",0)&0x400:
                    raise ValueError("IA_BGI_ENGINE_REPARSE_POINT")
        elif hybrid_session is not None:
'''
    source = once(source, branch_anchor, branch, "IA_BGI_WORKER_MODE_ANCHOR_MISMATCH")

    source = once(
        source,
        '        self.memory=TranslationMemory(self.game,namespace="VisualNovel" if visual_novel_mode else "SiglusBeta" if getattr(self,"siglus",False) else "Rpg")\n',
        '        self.memory=TranslationMemory(self.game,namespace="BGI" if bgi_mode else "VisualNovel" if visual_novel_mode else "SiglusBeta" if getattr(self,"siglus",False) else "Rpg")\n',
        "IA_BGI_WORKER_NAMESPACE_MISMATCH",
    )

    source = once(
        source,
        '        if namespace not in ("Rpg","SiglusBeta","VisualNovel"):',
        '        if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI"):',
        "IA_BGI_WORKER_CACHE_NAMESPACE_MISMATCH",
    )

    source = once(
        source,
        '        if namespace=="VisualNovel":',
        '        if namespace in ("VisualNovel","BGI"):',
        "IA_BGI_WORKER_CACHE_PATH_SAFETY_MISMATCH",
    )

    publish_anchor = 'def publish(service,port):\n    folder=service.game/"IA Traductora"/".local"/"Rpg" if (getattr(service,"halva",False) or getattr(service,"vxace",False) or getattr(service,"rpgxp",False)) else service.content/"data"/"IATraductora"\n'
    publish_new = 'def publish(service,port):\n    folder=(service.game/"IA Traductora"/".local"/"BGI" if getattr(service,"bgi",False) else service.game/"IA Traductora"/".local"/"Rpg" if (getattr(service,"halva",False) or getattr(service,"vxace",False) or getattr(service,"rpgxp",False)) else service.content/"data"/"IATraductora")\n'
    source = once(source, publish_anchor, publish_new, "IA_BGI_WORKER_PUBLISH_ANCHOR_MISMATCH")

    source = once(
        source,
        '    p.add_argument("--visual-novel-root",type=Path)\n',
        '    p.add_argument("--visual-novel-root",type=Path)\n    p.add_argument("--bgi-root",type=Path)\n',
        "IA_BGI_WORKER_CLI_ANCHOR_MISMATCH",
    )

    dispatch_anchor = "        if args.visual_novel_root is not None:\n"
    dispatch = '''        if args.bgi_root is not None:
            allowed={"bgi_root","parent_pid","diagnostic_file"}
            if (args.parent_pid<=0 or os.name!="nt" or
                any(k not in allowed and v!=p.get_default(k) for k,v in vars(args).items())):
                raise ValueError("IA_BGI_ARGUMENTOS_INVALIDOS")
            bgi_root=_bgi_worker_root(args.bgi_root)
            bgi_engine=bgi_root/"IA Traductora"/".local"/"BGI"/"engine"
            if not bgi_engine.is_dir() or bgi_engine.is_symlink():
                raise ValueError("IA_BGI_MODELOS_NO_INSTALADOS")
            for name in ("IATraductora.exe","bgi_live.dll",
                         "models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
                         "models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
                         "models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json",
                         "models/opus_ja_es/OPUS_LICENSE.txt",
                         "models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
                         "models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
                         "models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json",
                         "models/opus_en_es/OPUS_LICENSE.txt"):
                item=bgi_engine/name
                if item.is_symlink() or not item.is_file() or item.stat().st_size<=0:
                    raise ValueError("IA_BGI_MODELOS_INCOMPLETOS")
            service=Service(bgi_root,bgi_engine,bgi_mode=True)
            write_startup_code(args.diagnostic_file,"IA_BGI_WORKER_VALIDADO")
            run(service,args.parent_pid,args.diagnostic_file)
            return
        if args.visual_novel_root is not None:
'''
    source = once(source, dispatch_anchor, dispatch, "IA_BGI_WORKER_DISPATCH_ANCHOR_MISMATCH")

    diagnostic_anchor = '''        code=safe_startup_code(exc)
        if args.visual_novel_root is not None and re.fullmatch(r"IA_VISUAL_NOVEL_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)
        write_startup_code(args.diagnostic_file,code)
        if args.visual_novel_root is not None and sys.stderr is not None:
            sys.stderr.write(code+"\\n")
            sys.stderr.flush()
'''
    diagnostic_new = '''        code=safe_startup_code(exc)
        if args.visual_novel_root is not None and re.fullmatch(r"IA_VISUAL_NOVEL_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)
        if args.bgi_root is not None and re.fullmatch(r"IA_BGI_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)
        write_startup_code(args.diagnostic_file,code)
        if (args.visual_novel_root is not None or args.bgi_root is not None) and sys.stderr is not None:
            sys.stderr.write(code+"\\n")
            sys.stderr.flush()
'''
    source = once(source, diagnostic_anchor, diagnostic_new, "IA_BGI_WORKER_ERROR_DIAGNOSTIC_ANCHOR_MISMATCH")

    status_anchor = '        if getattr(service,"visual_novel",False):\n            write_startup_code(diagnostic_file,"IA_VISUAL_NOVEL_SESSION_READY")\n'
    status_new = '        if getattr(service,"bgi",False):\n            write_startup_code(diagnostic_file,"IA_BGI_SESSION_READY")\n        elif getattr(service,"visual_novel",False):\n            write_startup_code(diagnostic_file,"IA_VISUAL_NOVEL_SESSION_READY")\n'
    source = once(source, status_anchor, status_new, "IA_BGI_WORKER_SESSION_READY_ANCHOR_MISMATCH")

    compile(source, str(WORKER), "exec")
    WORKER.write_text(source, encoding="utf-8", newline="\n")
    print("IA_BGI_WORKER_OVERLAY_APPLIED")


if __name__ == "__main__":
    apply()
