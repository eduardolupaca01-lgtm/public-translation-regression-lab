"""Integrate engine 22 onto the authenticated server 21 artifact, unchanged payload."""
from pathlib import Path
import hashlib,json,os,shutil,sys,zipfile,subprocess,struct
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"chime21"))
import build_server21 as b
import menu21
import menu22
from integrar import overlay,ui,run
def launcher_bytes(head,symbol="main.unrealLauncherBytes"):
    import pefile
    nm=subprocess.check_output(["go","tool","nm",str(head)],text=True)
    values=[int(line.split()[0],16) for line in nm.splitlines() if len(line.split())==3 and line.split()[-1]==symbol]
    assert len(values)==1,"UNREAL22_LAUNCHER_SYMBOL"
    with pefile.PE(str(head),fast_load=True) as pe:
        base=pe.OPTIONAL_HEADER.ImageBase;addr=values[0]
        if addr<base:addr+=base
        ptr,n,cap=struct.unpack("<QQQ",pe.get_data(addr-base,24))
        assert 1024<n<=128<<20 and cap==n and ptr>=base
        raw=pe.get_data(ptr-base,n)
        assert len(raw)==n and raw[:2]==b"MZ"
        return raw
def build():
    base=Path(os.environ["CN_SERVER"]);out=Path(os.environ["RUNNER_TEMP"])
    if b.digest(base)!=os.environ["CN_SERVER_SHA"]:raise ValueError("UNREAL22_BASE_SHA")
    head=b.get_head(base,out/"base21-head.exe")
    worker_pin,count=b.verify_catalog(base,head);workers=b.embedded_workers(head)
    assert "main.chimeLauncherBytes" in workers and len(workers["main.lecturaIA"])==74720840
    # Verify the exact V0.3 release and extract its launcher. Prior pins
    # are the verified V0.2 and V0.3 build migration audit results.
    old=Path(os.environ["UNREAL_V03_SERVER"])
    assert b.digest(old)=="07211cfaf11defc3e598b216b23f3454a115a9590352b9ad519a9b54bd8419c4"
    old_head=b.get_head(old,out/"unreal-v03-head.exe")
    old_launcher=launcher_bytes(old_head);old_pin=hashlib.sha256(old_launcher).hexdigest()
    assert old_pin=="7acababcde75a341cfd20f2a007b5a01f9a089f03c9c48a3e8b7f85e5839aa7a"
    assert b.footer(old)[1:]==b.footer(base)[1:]
    old_workers=b.embedded_workers(old_head);assert all(old_workers[k]==v for k,v in workers.items())
    overlay();menu21.apply(ui);menu22.apply(ui)
    (ui/"unreal_v01_pin_generated.go").write_text("package main\nvar unrealV01LauncherSHA = \"44eedd232200bb16ce524c0a845c6ae1796999a66a9d0f571f6936564fce0c0e\"\nvar unrealV02LauncherSHA = \"30c0275dd37b79dc088c669517545215960afeb33a0c888a9ab609c3e0507ef5\"\nvar unrealV03LauncherSHA = "+json.dumps(old_pin)+"\n",encoding="utf8")
    print("UNREAL22_AUTHENTIC_V03_MIGRATION_PIN",old_pin,flush=True)
    with zipfile.ZipFile(base) as z:
        manifest=json.loads(z.read("manifest.json"))["files"]
    pins={n:h for n,h in manifest.items() if n=="siglus/IATraductoraSiglus.exe" or n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
    assert len(pins)>=11 and "siglus/IATraductoraSiglus.exe" in pins
    pins_old={
        "chimeOldLauncherSHA":"21fb6e2f70b371c6a9185b7ad5b9985499766d7067cfe44404a39807aba45d4c",
        "chimePreviousLauncherSHA":"10335ac9740c7f82cfffbb64ae6682df5c38b35e6a72f2509b4d2c54961e8c1b",
        "chimeV06LauncherSHA":"e72655fd753257e37de7602ebe6e1f7437db90591e5edd6273a820890d6f91f5",
        "chimeV07LauncherSHA":"6ea128d83cb0a7b6fcac7a879426df89304b4be746903498222300484e511ed7",
        "chimeV08LauncherSHA":"150fe4655f8c9298db91ccc42feef3559507cbe78b97dbc7cb350dab44c3d35b",
        "chimeV09LauncherSHA":"1c94b65e9b45411c89a9e5cc29ab3cab4f52dfc956fc0747aea826212a1a4f04",
        "chimeV11LauncherSHA":"1b3ef2892f19905070b1c2512e9e520bf0369c3ebe9f72708e44c141925b90f9",
    }
    payload="package main\nvar chimePayloadJSON = "+json.dumps(json.dumps(pins,separators=(",",":")))+"\n"+"".join("var "+k+" = "+json.dumps(v)+"\n" for k,v in pins_old.items())
    (ui/"chime_payload_generated.go").write_text(payload,encoding="utf8")
    for k,name in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin"),("main.chimeLauncherBytes","chime21.bin")):
        (ui/name).write_bytes(workers[k])
    unreal=Path(os.environ["UNREAL_LAUNCHER"]);raw=unreal.read_bytes();assert raw[:2]==b"MZ"
    (ui/"unreal22.bin").write_bytes(raw)
    dest=out/"Servidor.exe";flags=f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}"
    run("go","build","-trimpath","-ldflags",flags,"-o",dest,"./cmd/servidor")
    after=b.embedded_workers(dest);assert all(after[n]==v for n,v in workers.items()),"UNREAL22_OLD_EMBED_CHANGED"
    assert launcher_bytes(dest)==raw,"UNREAL22_EMBED_FAILED"
    offset,size,h=b.footer(base)
    with base.open("rb") as inp,dest.open("ab") as outp:inp.seek(offset);shutil.copyfileobj(inp,outp)
    _,size2,h2=b.footer(dest);assert(size,h)==(size2,h2),"UNREAL22_PAYLOAD_CHANGED"
    run(dest,"--unity-ra-package-audit","--package",dest)
    print("UNREAL22_EXACT_SERVER21_PAYLOAD_AND_LAUNCHERS",count,h.hex(),flush=True)
    print("UNREAL22_SERVER_SHA256",b.digest(dest),flush=True)
if __name__=="__main__":build()
