"""Build from the exact latest verified 20-motor R17 package.

Re-use the original appended ZIP, both embedded workers, model binaries, and
Unity catalog, byte-for-byte. No original game files are checked in or used.
Only the new Chime launcher and the main 21-control UI are compiled.
"""
import hashlib,json,os,shutil,struct,subprocess,sys,zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from integrar import overlay,ui,run
from menu21 import apply
MAGIC=b"SERVIDOR2ZIPSHA1"
LIMIT=900<<20
def digest(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def footer(base):
    with base.open("rb") as f:
        f.seek(-56,2)
        size,want,magic=struct.unpack("<Q32s16s",f.read(56))
        offset=base.stat().st_size-size-56
        if magic!=MAGIC or not 0<size<=LIMIT or offset<=0:raise ValueError("CHIME21_BASE_FOOTER")
        h=hashlib.sha256()
        f.seek(offset)
        remaining=size
        while remaining:
            b=f.read(min(remaining,1<<20))
            if not b:raise ValueError("CHIME21_TRUNCATED")
            h.update(b);remaining-=len(b)
        if h.digest()!=want:raise ValueError("CHIME21_BASE_PAYLOAD_SHA")
    return offset,size,want
def get_head(base,out):
    off,_,_=footer(base)
    with base.open("rb") as inp,out.open("wb") as f:
        left=off
        while left:
            b=inp.read(min(left,1<<20))
            if not b:raise ValueError("CHIME21_HEAD_TRUNCATED")
            f.write(b);left-=len(b)
    return out
def embedded_workers(head):
    import pefile
    lines=subprocess.check_output(["go","tool","nm",str(head)],text=True,encoding="utf8",errors="strict").splitlines()
    symbols={}
    for line in lines:
        words=line.split()
        if len(words)==3 and words[-1] in ("main.inicioIA","main.lecturaIA","main.chimeLauncherBytes"):
            if words[-1] in symbols:raise ValueError("CHIME21_SYMBOL_DUP")
            symbols[words[-1]]=int(words[0],16)
    data={}
    with pefile.PE(str(head),fast_load=True) as pe:
        base=pe.OPTIONAL_HEADER.ImageBase
        for name,addr in symbols.items():
            if addr<base:addr+=base
            raw=pe.get_data(addr-base,24)
            ptr,n,cap=struct.unpack("<QQQ",raw)
            if not 1024<n<=128<<20 or cap!=n or ptr<base:raise ValueError("CHIME21_SLICE_"+name)
            content=pe.get_data(ptr-base,n)
            if len(content)!=n or content[:2]!=b"MZ":raise ValueError("CHIME21_EMBED_"+name)
            data[name]=content
    if not {"main.inicioIA","main.lecturaIA"}<=set(data):raise ValueError("CHIME21_WORKERS_NOT_FOUND")
    return data
def verify_catalog(base,head):
    raw=head.read_bytes()
    key=b'[{"Arch":"x86","ArchiveSHA256":'
    if raw.count(key)!=1:raise ValueError("CHIME21_CATALOG_COUNT")
    i=raw.index(key)
    catalog,_=json.JSONDecoder().raw_decode(raw[i:i+32768].decode("utf8","replace"))
    if len(catalog)!=11 or len({p["ID"] for p in catalog})!=11 or "ra08-il2cpp-x64-r17" not in {p["ID"] for p in catalog}:raise ValueError("CHIME21_CATALOG_R17")
    with zipfile.ZipFile(base) as z:
        names=z.namelist()
        if len(set(names))!=len(names):raise ValueError("CHIME21_BASE_DUP")
        m=json.loads(z.read("manifest.json"));old=m["files"]
        if m.get("schema")!="ia-traductora-package-v1" or set(old)|{"manifest.json"}!=set(names):raise ValueError("CHIME21_MANIFEST")
        if {"unity-ra/"+p["ID"]+".zip" for p in catalog}!={n for n in old if n.startswith("unity-ra/")}:raise ValueError("CHIME21_UNITY_PROFILES")
        for p in catalog:
            if p["ArchiveSHA256"]!=old["unity-ra/"+p["ID"]+".zip"]:raise ValueError("CHIME21_UNITY_PIN")
        for n,want in old.items():
            with z.open(n) as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=want:raise ValueError("CHIME21_RESOURCE_HASH:"+n)
    dst=Path("unity_ra/experimental_profiles.json")
    if json.loads(dst.read_bytes())!=[]:raise ValueError("CHIME21_CATALOG_PREEXISTING")
    dst.write_text(json.dumps(catalog,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
    sys.path.insert(0,str(Path("tools").resolve()))
    from unity_ra_experimental import read_experimental_catalog
    if len(read_experimental_catalog(dst.parent))!=11:raise ValueError("CHIME21_CATALOG_REVALIDATION")
    return old["IATraductora.exe"],len(old)
def build():
    base=Path(os.environ["CN_SERVER"])
    sha=os.environ["CN_SERVER_SHA"]
    if len(sha)!=64 or digest(base)!=sha:raise ValueError("CHIME21_BASE_EXE_SHA")
    out=Path(os.environ["RUNNER_TEMP"])
    head=get_head(base,out/"base20-head.exe")
    worker_pin,count=verify_catalog(base,head)
    workers=embedded_workers(head)
    if len(workers["main.lecturaIA"])!=74720840:raise ValueError("CHIME21_LATEST_WORKER_LENGTH")
    overlay()
    apply(ui)
    for name,file in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin")):
        (ui/file).write_bytes(workers[name])
    launcher=ui/"chime21.bin"
    run("go","build","-trimpath","-ldflags","-H=windowsgui -s -w","-o",launcher,
        *[HERE/name for name in ["chime_inspect.go","chime_probe.go","chime_safe.go","chime_ordered.go","chime_windows_common.go","chime_launcher_windows.go"]])
    # Check the actual embedded PE entry as a temporary executable. It is
    # not distributed separately. No game is needed for this test.
    probe=out/"chime-smoke.exe";shutil.copyfile(launcher,probe)
    run(probe,"--version");probe.unlink()
    flags=f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}"
    dest=out/"Servidor.exe"
    run("go","build","-trimpath","-ldflags",flags,"-o",dest,"./cmd/servidor")
    after=embedded_workers(dest)
    if any(after[n]!=workers[n] for n in ("main.inicioIA","main.lecturaIA")):raise ValueError("CHIME21_WORKERS_CHANGED")
    if after.get("main.chimeLauncherBytes")!=launcher.read_bytes():raise ValueError("CHIME21_EMBEDDED_LAUNCHER")
    offset,size,h=footer(base)
    with base.open("rb") as inp,dest.open("ab") as f:
        inp.seek(offset);shutil.copyfileobj(inp,f)
    _,size2,h2=footer(dest)
    if size!=size2 or h!=h2:raise ValueError("CHIME21_PAYLOAD_CHANGED")
    run(dest,"--unity-ra-package-audit","--package",dest)
    print("CHIME21_EXACT_LATEST_PAYLOAD_AND_WORKERS",count,h.hex(),flush=True)
    print("CHIME21_SERVER_SHA256",digest(dest),flush=True)
if __name__=="__main__":build()
