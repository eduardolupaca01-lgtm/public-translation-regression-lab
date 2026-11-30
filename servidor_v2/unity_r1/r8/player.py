"""R7: read-only inspection of Windows Unity builds. No loading of game binaries."""
import hashlib,json,re,stat,struct,sys
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
from unity_pipeline import VERSION,version_profile,bundle_header

SHA=re.compile(r"[0-9a-f]{64}\Z")
RESERVED={"CON","PRN","AUX","NUL","CONIN$","CONOUT$"}|{p+str(i) for p in ("COM","LPT") for i in range(10)}
def ordinary(path,directory=False):
    try:
        s=Path(path).lstat()
        return not stat.S_ISLNK(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400 and (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode))
    except OSError:return False
def relative_parts(name):
    if not isinstance(name,str) or not name or len(name)>240 or "\\" in name or ":" in name:raise ValueError("unsafe-relative-path")
    parts=name.split("/")
    if any(not p or p in (".","..") or p.endswith(("."," ")) or any(ord(c)<32 or c in '<>"|?*' for c in p) or p.split(".",1)[0].upper() in RESERVED for p in parts):
        raise ValueError("unsafe-relative-path")
    return parts
def root_dir(path):
    p=Path(path).absolute()
    if not ordinary(p,True) or any(not ordinary(a,True) for a in p.parents):raise ValueError("unsafe-root")
    return p.resolve(strict=True)
def inside(root,name,directory=False):
    root=Path(root);p=root
    parts=relative_parts(name)
    for i,part in enumerate(parts):
        p=p/part
        if not ordinary(p,directory or i<len(parts)-1):raise ValueError("missing-or-linked-path")
    return p
def exists(root,name,directory=False):
    try:return inside(root,name,directory)
    except ValueError:return None
def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def read_json(path,limit=1024*1024):
    if not ordinary(path) or not 0<Path(path).stat().st_size<=limit:raise ValueError("json-file")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate-key")
            d[k]=v
        return d
    with Path(path).open(encoding="utf-8-sig") as f:return json.load(f,object_pairs_hook=unique)
def pe(path):
    """Validate DOS, COFF, optional-header magic and bounded section table."""
    size=Path(path).stat().st_size
    with Path(path).open("rb") as f:
        dos=f.read(64)
        if len(dos)!=64 or dos[:2]!=b"MZ":raise ValueError("not-pe")
        offset=struct.unpack_from("<I",dos,60)[0]
        if not 64<=offset<=1024*1024 or offset+26>size:raise ValueError("pe-offset")
        f.seek(offset);header=f.read(26)
        if header[:4]!=b"PE\0\0":raise ValueError("pe-signature")
        machine,sections=struct.unpack_from("<HH",header,4)
        opt=struct.unpack_from("<H",header,20)[0]
        magic=struct.unpack_from("<H",header,24)[0]
        arch={0x14c:"x86",0x8664:"x64",0xaa64:"arm64"}.get(machine)
        if arch is None or not 1<=sections<=96 or magic!=(0x10b if arch=="x86" else 0x20b) or opt<(96 if arch=="x86" else 112) or offset+24+opt+40*sections>size:
            raise ValueError("pe-layout")
        return arch

def serialized_version(path):
    """Bounded engine revision metadata: formats 7–8, 9–21 and 22+.
    Earlier formats lack a reliable revision field; do not guess.
    """
    size=path.stat().st_size
    with path.open("rb") as f:raw=f.read(256)
    if len(raw)<16:return None
    metadata,reported,fmt,offset=struct.unpack_from(">IIII",raw)
    if fmt in (7,8):
        # Old serialized files place the metadata after object data. The
        # version is a NUL-terminated ASCII field after the endian marker.
        if reported!=size or not 2<=metadata<=size-16 or not 16<=offset<=size-metadata:return None
        with path.open("rb") as f:
            f.seek(size-metadata);tail=f.read(min(metadata,129))
        if len(tail)<3 or tail[0] not in (0,1):return None
        end=tail.find(b"\0",1)
        if end<2:return None
        try:v=tail[1:end].decode("ascii")
        except UnicodeError:return None
        return v if VERSION.fullmatch(v) else None
    if len(raw)<21 or not 9<=fmt<=40 or raw[16] not in (0,1):return None
    start=20
    if fmt>=22:
        if len(raw)<49:return None
        metadata,reported,offset=struct.unpack_from(">IQQ",raw,20);start=48
    if reported!=size or not 0<metadata<=size-start or not start<offset<=size:return None
    end=raw.find(b"\0",start)
    if end<start:return None
    try:v=raw[start:end].decode("ascii")
    except UnicodeError:return None
    return v if VERSION.fullmatch(v) else None
def inspect(executable):
    exe=Path(executable).absolute();root=root_dir(exe.parent)
    exe=inside(root,exe.name)
    if exe.suffix.lower()!=".exe":raise ValueError("not-exe")
    arch=pe(exe);data=exe.stem+"_Data"
    if not exists(root,data,True):return {"slot":5,"arch":arch,"backend":"not-confirmed","version":None,"route":"hold","steam":False,"reasons":["no-player-data"]}
    markers=[name for name in ("globalgamemanagers","mainData","data.unity3d","resources.assets") if exists(root,data+"/"+name)]
    native=exists(root,"GameAssembly.dll")
    meta=exists(root,data+"/il2cpp_data/Metadata/global-metadata.dat")
    managed=exists(root,data+"/Managed/Assembly-CSharp.dll")
    mono_paths=("MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll","Mono/mono.dll",data+"/Mono/mono.dll",data+"/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll",
        "Mono/EmbedRuntime/mono.dll",data+"/Mono/EmbedRuntime/mono.dll")
    mono_files=[f for name in mono_paths if (f:=exists(root,name)) is not None]
    mono_present=bool(mono_files)
    # Confirm the native runtime architecture; do not load any DLL.
    def matching_runtime(f):
        try:return pe(f)==arch
        except (OSError,ValueError):return False
    mono=mono_present and all(matching_runtime(f) for f in mono_files)
    reasons=[]
    versions=set()
    for name in markers:
        f=inside(root,data+"/"+name)
        if name=="data.unity3d":
            try:v=bundle_header(f)["version"]
            except (ValueError,UnicodeError,OSError):v=None
        else:v=serialized_version(f)
        if v:versions.add(v)
    version=next(iter(versions)) if len(versions)==1 else None
    metadata_ok=False
    metadata_version=None
    if meta:
        with meta.open("rb") as f:head=f.read(8)
        if len(head)==8 and head[:4]==b"\xaf\x1b\xb1\xfa":
            metadata_version=int.from_bytes(head[4:],"little")
            # Header recognition only, NOT a metadata table parser. Four real
            # 6000.5.0f1 Windows fixtures (release/master, x86/x64) use 106;
            # the previously verified 6000.6 fixtures use 108. Restrict these
            # exceptions to their matching Unity version families.
            metadata_ok=16<=metadata_version<=100 or (version is not None and (
                (metadata_version==106 and version.startswith("6000.5.")) or
                (metadata_version==108 and version.startswith("6000.6."))))
    backend="unknown"
    if native or meta:
        if native and meta and metadata_ok and not mono_present:
            try:backend="il2cpp" if pe(native)==arch else "ambiguous"
            except ValueError:backend="ambiguous"
        else:backend="ambiguous";reasons.append("unrecognized-or-mixed-il2cpp-metadata")
    elif managed and mono:backend="mono"
    elif managed:backend="mono-candidate";reasons.append("mono-runtime-unverified")
    if not markers:backend="not-confirmed";reasons.append("no-unity-resource-marker")
    steam=any(exists(root,n) for n in ("steam_api.dll","steam_api64.dll",data+"/Plugins/steam_api.dll",data+"/Plugins/steam_api64.dll",data+"/Plugins/x86/steam_api.dll",data+"/Plugins/x86_64/steam_api64.dll"))
    names=[x.casefold() for x in root.parts]
    steam=steam or any(names[i:i+2]==["steamapps","common"] for i in range(len(names)-1))
    protected=any(exists(root,n,True) for n in ("EasyAntiCheat","EasyAntiCheat_EOS","BattlEye")) or any(exists(root,n) for n in ("EasyAntiCheat_EOS.exe","BEService.exe","start_protected_game.exe"))
    if len(versions)>1:reasons.append("version-conflict")
    if version is None:reasons.append("version-unverified")
    if protected:reasons.append("protected-launch-indicator")
    if arch not in ("x86","x64"):reasons.append("architecture-not-targeted")
    route="owner-adapter-required"
    if steam:route="store-native-owner-adapter-required"
    if protected or backend not in ("mono","il2cpp") or not markers or version is None or arch not in ("x86","x64"):route="hold"
    return {"slot":5,"arch":arch,"backend":backend,"version":version,"profile":version_profile(version) if version else None,
            "steam":steam,"route":route,"reasons":reasons,"native_certified":False}

def verify_owner(executable,approval_path,approval_sha):
    """Externally pinned authorization receipt, not a self-issued authenticity claim."""
    exe=Path(executable).absolute();root=root_dir(exe.parent);exe=inside(root,exe.name)
    if not isinstance(approval_sha,str) or not SHA.fullmatch(approval_sha):raise ValueError("approval-pin")
    supplied=Path(approval_path).absolute()
    # Windows TEMP may be a valid 8.3 alias. Compare the resolved ordinary
    # file, after independently checking the supplied parent for reparse points.
    supplied_root=root_dir(supplied.parent)
    receipt=inside(root,"unity-translation-owner.json")
    if supplied_root!=root or supplied.name.casefold()!="unity-translation-owner.json" or not ordinary(supplied) or supplied.resolve(strict=True)!=receipt.resolve(strict=True) or digest(receipt)!=approval_sha:
        raise ValueError("approval-sha")
    item=read_json(receipt)
    keys={"schema","exe","exe_sha256","backend","adapter","adapter_sha256","protocol","launch","version"}
    if not isinstance(item,dict) or set(item)!=keys or item["schema"]!="ia-unity-owner-v1" or item["protocol"]!="ia-unity-mailbox-v1" or item["exe"]!=exe.name:
        raise ValueError("approval-schema")
    info=inspect(exe)
    if info["route"]=="hold" or info["backend"]!=item["backend"] or info["version"] is None or info["version"]!=item["version"]:raise ValueError("approval-profile")
    if item["launch"]!=("store-native" if info["steam"] else "native-owner"):raise ValueError("approval-launch")
    adapter=inside(root,item["adapter"])
    # Only actual pre-existing script/backend assembly evidence; do not install a hook.
    if info["backend"]=="il2cpp" and item["adapter"]!="GameAssembly.dll":raise ValueError("approval-adapter")
    if info["backend"]=="mono" and not (item["adapter"].startswith(exe.stem+"_Data/Managed/") and adapter.suffix.lower()==".dll"):raise ValueError("approval-adapter")
    for f,k in ((exe,"exe_sha256"),(adapter,"adapter_sha256")):
        if not isinstance(item[k],str) or not SHA.fullmatch(item[k]) or digest(f)!=item[k]:raise ValueError("approval-binary-sha")
    return info,item
