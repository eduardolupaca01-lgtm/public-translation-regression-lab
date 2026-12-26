"""Rebuild only UI head with YOFU launcher; exact 23-engine base payload and workers."""
from pathlib import Path
import os,sys,json,hashlib,zipfile,shutil
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/"chime21"),str(HERE.parent/"unreal22"),str(HERE.parent/"unity422"),str(HERE.parent/"lancarse23")]
import build_server21 as b
import menu21,menu22,menu23,menu_yofu
from build_server22 import launcher_bytes
from integrar import overlay,ui,run
from overlay22 import apply
BASE_SHA="31e8c8da28a22af67d0ead0d89ccf484c7cd0df9c0f34c570ceb50a73d067bb8"
def verify_catalog(base,head):
 raw=head.read_bytes();key=b'[{"Arch":"x86","ArchiveSHA256":'
 assert raw.count(key)==1
 i=raw.index(key);catalog,_=json.JSONDecoder().raw_decode(raw[i:i+65536].decode("utf8","replace"))
 assert len(catalog)==20 and len({p["ID"] for p in catalog})==20
 assert {"ra08-mono-x64-r22","ra08-il2cpp-x64-r21a"} <= {p["ID"] for p in catalog}
 with zipfile.ZipFile(base) as z:
  names=z.namelist();manifest=json.loads(z.read("manifest.json"));files=manifest["files"]
  assert len(names)==len(set(names)) and manifest["schema"]=="ia-traductora-package-v1" and set(names)==set(files)|{"manifest.json"}
  assert {"unity-ra/"+p["ID"]+".zip" for p in catalog}=={n for n in files if n.startswith("unity-ra/")}
  for p in catalog:assert files["unity-ra/"+p["ID"]+".zip"]==p["ArchiveSHA256"]
  for n,h in files.items():
   with z.open(n) as r:assert hashlib.file_digest(r,"sha256").hexdigest()==h,n
 dst=Path("unity_ra/experimental_profiles.json");assert json.loads(dst.read_bytes())==[]
 dst.write_text(json.dumps(catalog,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
 return files["IATraductora.exe"],len(files)
def build():
 base=Path(os.environ["CN_SERVER"]);out=Path(os.environ["RUNNER_TEMP"]);assert b.digest(base)==BASE_SHA
 head=b.get_head(base,out/"r22-head.exe");worker_pin,count=verify_catalog(base,head)
 assert count==242,count
 workers=b.embedded_workers(head);unreal=launcher_bytes(head)
 lancarse=launcher_bytes(head,"main.lancarseLauncherBytes")
 print("YOFU_BASE_LANCARSE_SHA256",hashlib.sha256(lancarse).hexdigest(),flush=True)
 with zipfile.ZipFile(base) as z:manifest=json.loads(z.read("manifest.json"))
 apply();overlay();menu21.apply(ui);menu22.apply(ui);menu23.apply(ui);menu_yofu.apply(ui)
 # Reuse previous migration pins exactly; no Unreal executable change.
 (ui/"unreal_v01_pin_generated.go").write_text('package main\nvar unrealV01LauncherSHA = "44eedd232200bb16ce524c0a845c6ae1796999a66a9d0f571f6936564fce0c0e"\nvar unrealV02LauncherSHA = "30c0275dd37b79dc088c669517545215960afeb33a0c888a9ab609c3e0507ef5"\nvar unrealV03LauncherSHA = "7acababcde75a341cfd20f2a007b5a01f9a089f03c9c48a3e8b7f85e5839aa7a"\n',"utf8")
 pins={n:h for n,h in manifest["files"].items() if n=="siglus/IATraductoraSiglus.exe" or n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
 prior={"chimeOldLauncherSHA":"21fb6e2f70b371c6a9185b7ad5b9985499766d7067cfe44404a39807aba45d4c","chimePreviousLauncherSHA":"10335ac9740c7f82cfffbb64ae6682df5c38b35e6a72f2509b4d2c54961e8c1b","chimeV06LauncherSHA":"e72655fd753257e37de7602ebe6e1f7437db90591e5edd6273a820890d6f91f5","chimeV07LauncherSHA":"6ea128d83cb0a7b6fcac7a879426df89304b4be746903498222300484e511ed7","chimeV08LauncherSHA":"150fe4655f8c9298db91ccc42feef3559507cbe78b97dbc7cb350dab44c3d35b","chimeV09LauncherSHA":"1c94b65e9b45411c89a9e5cc29ab3cab4f52dfc956fc0747aea826212a1a4f04","chimeV11LauncherSHA":"1b3ef2892f19905070b1c2512e9e520bf0369c3ebe9f72708e44c141925b90f9"}
 (ui/"chime_payload_generated.go").write_text("package main\nvar chimePayloadJSON = "+json.dumps(json.dumps(pins,separators=(",",":")))+"\n"+"".join("var "+k+" = "+json.dumps(v)+"\n" for k,v in prior.items()),"utf8")
 for key,name in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin"),("main.chimeLauncherBytes","chime21.bin")):(ui/name).write_bytes(workers[key])
 (ui/"unreal22.bin").write_bytes(unreal)
 assert lancarse[:2]==b"MZ"
 yofu=Path(os.environ["YOFU_LAUNCHER"]).read_bytes();assert yofu[:2]==b"MZ"
 (ui/"yofu20.bin").write_bytes(yofu)
 (ui/"lancarse23.bin").write_bytes(lancarse)
 dest=out/"Servidor.exe";run("go","build","-trimpath","-ldflags",f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}","-o",dest,"./cmd/servidor")
 assert b.embedded_workers(dest)==workers and launcher_bytes(dest)==unreal
 assert launcher_bytes(dest,"main.lancarseLauncherBytes")==lancarse
 assert launcher_bytes(dest,"main.yofuLauncherBytes")==yofu
 print("YOFU_LANCARSE_BINARY_IDENTICAL_AND_YOFU_EMBED_OK",flush=True)
 offset,size,h=b.footer(base)
 with base.open("rb") as r,dest.open("ab") as w:r.seek(offset);shutil.copyfileobj(r,w)
 assert b.footer(dest)[1:]==(size,h),"YOFU_OLD_PAYLOAD_CHANGED"
 run(dest,"--unity-ra-package-audit","--package",dest)
 print("YOFU_EXACT_OLD_PAYLOAD_AND_WORKERS",count,h.hex(),flush=True)
 print("YOFU_SERVER_SHA256",b.digest(dest),flush=True)
if __name__=="__main__":build()
