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
def prepare_chime_payload(base, out, ui):
    # Pin exactly the existing worker and both local models. Neither is rebuilt.
    with zipfile.ZipFile(base) as z:
        manifest=json.loads(z.read("manifest.json"))["files"]
        pins={n:h for n,h in manifest.items() if n=="siglus/IATraductoraSiglus.exe" or n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
        if len(pins)<11 or "siglus/IATraductoraSiglus.exe" not in pins:raise ValueError("CHIME21_OPUS_PAYLOAD")
        check=out/"chime-opus-check";check.mkdir(exist_ok=True)
        for n,h in pins.items():
            dst=check/("IATraductoraSiglus.exe" if n.startswith("siglus/") else n)
            dst.parent.mkdir(parents=True,exist_ok=True)
            with z.open(n) as src,dst.open("wb") as f:shutil.copyfileobj(src,f)
            if digest(dst)!=h:raise ValueError("CHIME21_OPUS_PIN")
    # All previous installs keep their exact authenticated launcher pins.
    # V0.11 is checked afresh against the verified previous build.
    old_pin="21fb6e2f70b371c6a9185b7ad5b9985499766d7067cfe44404a39807aba45d4c"
    previous_pin="10335ac9740c7f82cfffbb64ae6682df5c38b35e6a72f2509b4d2c54961e8c1b"
    v06_pin="e72655fd753257e37de7602ebe6e1f7437db90591e5edd6273a820890d6f91f5"
    v07_pin="6ea128d83cb0a7b6fcac7a879426df89304b4be746903498222300484e511ed7"
    v08_pin="150fe4655f8c9298db91ccc42feef3559507cbe78b97dbc7cb350dab44c3d35b"
    v09_pin="1c94b65e9b45411c89a9e5cc29ab3cab4f52dfc956fc0747aea826212a1a4f04"
    v11=Path(os.environ["CHIME_V11_SERVER"])
    v11_head=get_head(v11,out/"chime-v11-head.exe")
    v11_pin=hashlib.sha256(embedded_workers(v11_head)["main.chimeLauncherBytes"]).hexdigest()
    if v11_pin!="1b3ef2892f19905070b1c2512e9e520bf0369c3ebe9f72708e44c141925b90f9":raise ValueError("CHIME21_V11_LAUNCHER_HASH")
    payload="package main\nvar chimePayloadJSON = "+json.dumps(json.dumps(pins,separators=(",",":")))+"\nvar chimeOldLauncherSHA = "+json.dumps(old_pin)+"\nvar chimePreviousLauncherSHA = "+json.dumps(previous_pin)+"\nvar chimeV06LauncherSHA = "+json.dumps(v06_pin)+"\nvar chimeV07LauncherSHA = "+json.dumps(v07_pin)+"\nvar chimeV08LauncherSHA = "+json.dumps(v08_pin)+"\nvar chimeV09LauncherSHA = "+json.dumps(v09_pin)+"\nvar chimeV11LauncherSHA = "+json.dumps(v11_pin)+"\n"
    generated=HERE/"chime_payload_generated.go"
    generated.write_text(payload,encoding="utf8")
    (ui/generated.name).write_text(payload,encoding="utf8")
    print("CHIME21_OPUS_PIN_COUNT",len(pins), "V04_UPGRADE_SHA",old_pin,"V05_UPGRADE_SHA",previous_pin,"V06_UPGRADE_SHA",v06_pin,"V07_UPGRADE_SHA",v07_pin,"V08_UPGRADE_SHA",v08_pin,"V09_UPGRADE_SHA",v09_pin,"V11_UPGRADE_SHA",v11_pin,flush=True)
    return check/"IATraductoraSiglus.exe"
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
    opus=prepare_chime_payload(base,out,ui)
    for name,file in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin")):
        (ui/file).write_bytes(workers[name])
    launcher=ui/"chime21.bin"
    run("go","build","-trimpath","-ldflags","-H=windowsgui -s -w","-o",launcher,
        *[HERE/name for name in ["chime_inspect.go","chime_probe.go","chime_safe.go","chime_ordered.go","chime_locale.go","chime_priority.go","chime_slots.go","chime_receipt.go","chime_payload.go","chime_payload_generated.go","chime_windows_common.go","chime_opus_windows.go","chime_hud_policy.go","chime_display.go","chime_panel_windows.go","chime_runtime_windows.go","chime_launcher_windows.go"]])
    # Check the actual embedded PE entry as a temporary executable. It is
    # not distributed separately. No game is needed for this test.
    probe=out/"chime-smoke.exe";shutil.copyfile(launcher,probe)
    run(probe,"--version");probe.unlink()
    os.environ["CHIME_TEST_WORKER"]=str(opus)
    subprocess.run(["go","test",*[str(HERE/name) for name in ["chime_inspect.go","chime_probe.go","chime_safe.go","chime_ordered.go","chime_locale.go","chime_windows_common.go","chime_opus_windows.go","chime_hud_policy.go","chime_panel_windows.go","chime_receipt.go","chime_payload_generated.go","chime_receipt_test.go","chime_inspect_test.go","chime_probe_test.go","chime_real_windows_test.go"]],"-run","^(TestChimeRealOPUS|TestChimeV06ReceiptMigration|TestChimeV07ReceiptMigration|TestChimeV08ReceiptMigration|TestChimeV09ReceiptMigration|TestChimeV11ReceiptMigration)$","-v","-count=1"],check=True,timeout=240,cwd=HERE)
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
