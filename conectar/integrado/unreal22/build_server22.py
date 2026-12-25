"""Integrate engine 22 onto the authenticated server 21 artifact, unchanged payload."""
from pathlib import Path
import hashlib,json,os,shutil,sys,zipfile,subprocess
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"chime21"))
import build_server21 as b
import menu21
import menu22
from integrar import overlay,ui,run
def build():
    base=Path(os.environ["CN_SERVER"]);out=Path(os.environ["RUNNER_TEMP"])
    if b.digest(base)!=os.environ["CN_SERVER_SHA"]:raise ValueError("UNREAL22_BASE_SHA")
    head=b.get_head(base,out/"base21-head.exe")
    worker_pin,count=b.verify_catalog(base,head);workers=b.embedded_workers(head)
    assert "main.chimeLauncherBytes" in workers and len(workers["main.lecturaIA"])==74720840
    overlay();menu21.apply(ui);menu22.apply(ui)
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
    assert raw in dest.read_bytes(),"UNREAL22_EMBED_FAILED"
    offset,size,h=b.footer(base)
    with base.open("rb") as inp,dest.open("ab") as outp:inp.seek(offset);shutil.copyfileobj(inp,outp)
    _,size2,h2=b.footer(dest);assert(size,h)==(size2,h2),"UNREAL22_PAYLOAD_CHANGED"
    run(dest,"--unity-ra-package-audit","--package",dest)
    print("UNREAL22_EXACT_SERVER21_PAYLOAD_AND_LAUNCHERS",count,h.hex(),flush=True)
    print("UNREAL22_SERVER_SHA256",b.digest(dest),flush=True)
if __name__=="__main__":build()
