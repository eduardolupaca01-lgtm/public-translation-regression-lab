"""Integrate one new Unity adapter into the authenticated latest 20-engine build.

No older 17-engine payload is used. All members of the validated WOLF V35.1
payload (including all prior Unity archives and the three OPUS workers) retain
their exact hashes. Only one new Unity archive is added.
"""
from __future__ import annotations
import hashlib,json,os,shutil,struct,sys,zipfile
from pathlib import Path
from integrar import overlay,run,src,ui
ID="ra08-il2cpp-x64-r17"
MEMBER="unity-ra/"+ID+".zip"
MAGIC=b"SERVIDOR2ZIPSHA1"
LIMIT=900<<20
OLD_IDS={"ra08-mono-x86","ra08-mono-x64","ra08-il2cpp-x64","ra08-mono-x86-legacy",
 "ra08-mono-x86-legacy-r14","ra08-mono-x86-corlib-r14","ra08-mono-x86-legacy-r15",
 "ra08-mono-x86-corlib-r15","ra08-mono-x86-legacy-r16","ra08-mono-x86-corlib-r16"}

def digest(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def footer(base):
    with base.open("rb") as f:
        f.seek(-56,2)
        size,expected,magic=struct.unpack("<Q32s16s",f.read(56))
        off=base.stat().st_size-size-56
        if magic!=MAGIC or not 0<size<=LIMIT or off<=0:raise ValueError("UNITY_417_BASE_FOOTER")
        f.seek(0);head=f.read(off)
        h=hashlib.sha256()
        remaining=size
        while remaining:
            chunk=f.read(min(remaining,1<<20))
            if not chunk:raise ValueError("UNITY_417_BASE_TRUNCATED")
            h.update(chunk);remaining-=len(chunk)
        if h.digest()!=expected:raise ValueError("UNITY_417_BASE_PAYLOAD_SHA")
    return head

def catalog_from(head):
    key=b'[{"Arch":"x86","ArchiveSHA256":'
    if head.count(key)!=1:raise ValueError("UNITY_417_BASE_CATALOG_COUNT")
    i=head.index(key)
    catalog,_=json.JSONDecoder().raw_decode(head[i:i+16384].decode("utf8","replace"))
    if len(catalog)!=10 or {p["ID"] for p in catalog}!=OLD_IDS:raise ValueError("UNITY_417_BASE_CATALOG")
    return catalog

def revised_archive(base,out,archive,pin,catalog):
    with zipfile.ZipFile(base) as z,zipfile.ZipFile(out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=False) as revised:
        if len(set(z.namelist()))!=len(z.infolist()):raise ValueError("UNITY_417_BASE_DUPLICATE")
        manifest=json.loads(z.read("manifest.json"))
        old=manifest["files"]
        if manifest.get("schema")!="ia-traductora-package-v1" or set(old)|{"manifest.json"}!=set(z.namelist()) or MEMBER in old:raise ValueError("UNITY_417_BASE_MANIFEST")
        if {"unity-ra/"+p["ID"]+".zip" for p in catalog}!={n for n in old if n.startswith("unity-ra/")}:raise ValueError("UNITY_417_BASE_UNITY_PROFILES")
        for p in catalog:
            if p["ArchiveSHA256"]!=old["unity-ra/"+p["ID"]+".zip"]:raise ValueError("UNITY_417_BASE_PROFILE_HASH")
        # Every previous member is streamed and verified, including models,
        # shared workers, Flash, NeXAS, and existing Mono/IL2CPP adapters.
        for info in z.infolist():
            n=info.filename
            if n=="manifest.json":continue
            h=hashlib.sha256()
            with z.open(info) as before,revised.open(info,"w") as after:
                while chunk:=before.read(1024*1024):
                    h.update(chunk);after.write(chunk)
            if h.hexdigest()!=old[n]:raise ValueError("UNITY_417_BASE_MEMBER_HASH:"+n)
        if digest(archive)!=pin["ArchiveSHA256"]:raise ValueError("UNITY_417_NEW_ARCHIVE_HASH")
        revised.write(archive,MEMBER)
        new=dict(old);new[MEMBER]=pin["ArchiveSHA256"]
        manifest["files"]=new
        raw=json.dumps(manifest,ensure_ascii=False,separators=(",",":")).encode("utf8")
        if len(raw)>256*1024 or sum(i.file_size for i in revised.infolist())+len(raw)>LIMIT:raise ValueError("UNITY_417_PAYLOAD_LIMIT")
        revised.writestr("manifest.json",raw)
    with zipfile.ZipFile(out) as z:
        if len(z.infolist())!=len(new)+1 or set(z.namelist())!=set(new)|{"manifest.json"}:raise ValueError("UNITY_417_NEW_MEMBERS")
        for n,h in new.items():
            with z.open(n) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=h:raise ValueError("UNITY_417_NEW_MEMBER_HASH:"+n)
    print("UNITY_417_PREVIOUS_20_ENGINE_PAYLOAD_MEMBERS_UNCHANGED",len(old),flush=True)
    return new["IATraductora.exe"]

def build():
    base=Path(os.environ["CN_SERVER"])
    expected=os.environ["CN_SERVER_SHA"]
    if len(expected)!=64 or digest(base)!=expected:raise ValueError("UNITY_417_BASE_EXE_HASH")
    catalog=catalog_from(footer(base))
    out=Path(os.environ["RUNNER_TEMP"])
    native=out/"unity-r17"
    pin=json.loads((native/"pin.json").read_text("utf8"))
    archive=native/"archives"/(ID+".zip")
    evidence=native/"experimental-builds"/(ID+".json")
    if pin["ID"]!=ID or digest(evidence)!=pin["BuildEvidenceSHA256"]:raise ValueError("UNITY_417_EVIDENCE")
    sys.path.insert(0,str(Path("tools").resolve()))
    from unity_ra_experimental import read_experimental_catalog
    dst=Path("unity_ra/experimental_profiles.json")
    if json.loads(dst.read_bytes())!=[]:raise ValueError("UNITY_417_SOURCE_CATALOG_NOT_EMPTY")
    dst.write_text(json.dumps(catalog+ [pin],sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
    if len(read_experimental_catalog(dst.parent))!=11:raise ValueError("UNITY_417_CATALOG_11")
    # The full latest integrated UI source is compiled, preserving its 20
    # buttons and current embedded WOLF/Bakin/JavaScript native worker.
    revised=out/"payload-unity-r17.zip"
    worker_pin=revised_archive(base,revised,archive,pin,catalog)
    size=revised.stat().st_size
    if not 0<size<=LIMIT:raise ValueError("UNITY_417_FINAL_ZIP_LIMIT")
    h=bytes.fromhex(digest(revised))
    run("go","build","-trimpath","-ldflags","-H=windowsgui -s -w","-o",ui/"inicio.bin",src/"lanzador.go")
    shutil.copyfile(src/"dist/Lectura.exe",ui/"lectura.bin")
    flags=f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}"
    dest=out/"Servidor.exe"
    run("go","build","-trimpath","-ldflags",flags,"-o",dest,"./cmd/servidor")
    with dest.open("ab") as f,revised.open("rb") as inp:
        shutil.copyfileobj(inp,f);f.write(struct.pack("<Q32s16s",size,h,MAGIC))
    footer(dest)
    run(dest,"--unity-ra-package-audit","--package",dest)
    print("UNITY_417_20_ENGINE_PACKAGE_AUDITED",flush=True)
    os.environ["CN_FINAL"]=str(dest)
    shutil.copyfile(src/"verificar_test.go",ui/"conectar20_test.go")
    sys.path.insert(0,str(src))
    import ensayo
    os.environ["CN_MUESTRA"]=ensayo.prepare()
    os.environ["CN_QA"]=str(src/"ensayo.py")
    os.environ["CN_PYTHON"]=sys.executable
    run("go","test","./cmd/servidor","-run","^TestIntegrado20WolfEvidence$","-count=3","-v")
    run("go","test","./cmd/servidor","-run","^TestIntegrado20","-count=1","-v")

if __name__=="__main__":
    overlay()
    if "--check" not in sys.argv:build()
