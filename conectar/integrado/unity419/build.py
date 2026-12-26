# Build directly from the verified V0.4 artifact. No rebuilding/downloading
# old engines, OPUS models, loaders or game-specific libraries.
from pathlib import Path
import os,sys,json,hashlib,zipfile,io,subprocess,struct,stat,shutil
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/"chime21"),str(HERE.parent/"unreal22")]
import build_server21 as b
import menu21,menu22
from build_server22 import launcher_bytes
from integrar import overlay,ui,run
from overlay19 import apply
BASE_SHA="a3c5c11c7a76b3893c0de0ab02923fa038ad4bfae2fe19e391e02915276a59ad"
def verify_catalog(base,head):
 raw=head.read_bytes();key=b'[{"Arch":"x86","ArchiveSHA256":'
 assert raw.count(key)==1
 i=raw.index(key);catalog,_=json.JSONDecoder().raw_decode(raw[i:i+65536].decode("utf8","replace"))
 assert len(catalog)==13 and len({p["ID"] for p in catalog})==13
 assert {"ra08-mono-x64-r18","ra08-il2cpp-x64-r18"} <= {p["ID"] for p in catalog}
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
def build_ext(old,out,backend):
 out.mkdir()
 with zipfile.ZipFile(io.BytesIO(old)) as z: payload={n:z.read(n) for n in z.namelist()}
 core=out/"core";core.mkdir()
 for name in ("0Harmony.dll","Mono.Cecil.dll"):(core/name).write_bytes(payload["BepInEx/core/"+name])
 plugin="BepInEx/plugins/UnityRA/UnityRA."+backend+".dll";binary=out/"original.dll";binary.write_bytes(payload[plugin])
 ext=out/"ext";ext.mkdir()
 for name in ("Profiles.cs","Formats.cs","Hud.cs","TextPolicy.cs"):shutil.copyfile(HERE/name,ext/name)
 framework="netstandard2.0" if backend=="Mono" else "net6.0"
 (ext/"R18.csproj").write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>{framework}</TargetFramework><AssemblyName>UnityRA.R18</AssemblyName><LangVersion>latest</LangVersion></PropertyGroup><ItemGroup><Reference Include="0Harmony"><HintPath>{core/"0Harmony.dll"}</HintPath><Private>false</Private></Reference></ItemGroup></Project>')
 subprocess.run(["dotnet","build",str(ext/"R18.csproj"),"-c","Release","-o",str(out/"compiled")],check=True)
 helper=out/"compiled/UnityRA.R18.dll"
 patch=out/"patch";patch.mkdir();shutil.copyfile(HERE/"PatchBridge.cs",patch/"PatchBridge.cs")
 (patch/"Patch.csproj").write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><OutputType>Exe</OutputType></PropertyGroup><ItemGroup><Reference Include="Mono.Cecil"><HintPath>{core/"Mono.Cecil.dll"}</HintPath></Reference></ItemGroup></Project>')
 changed=out/"patched.dll"
 subprocess.run(["dotnet","run","--project",str(patch/"Patch.csproj"),"-c","Release","--",str(binary),str(changed)],check=True)
 payload[plugin]=changed.read_bytes();payload["BepInEx/plugins/UnityRA/UnityRA.R18.dll"]=helper.read_bytes()
 for name in (plugin,"BepInEx/plugins/UnityRA/UnityRA.R18.dll"):assert payload[name][:2]==b"MZ" and b"BSJB" in payload[name]
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for n,v in sorted(payload.items()):
   info=zipfile.ZipInfo(n,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(info,v)
 return buf.getvalue(),hashlib.sha256(payload[plugin]).hexdigest(),hashlib.sha256(helper.read_bytes()).hexdigest()
def build():
 base=Path(os.environ["CN_SERVER"]);out=Path(os.environ["RUNNER_TEMP"]);assert b.digest(base)==BASE_SHA
 head=b.get_head(base,out/"v04-head.exe");worker_pin,count=verify_catalog(base,head)
 workers=b.embedded_workers(head);unreal=launcher_bytes(head)
 oldcat=Path("unity_ra/experimental_profiles.json");catalog=json.loads(oldcat.read_text())
 new={}
 with zipfile.ZipFile(base) as z:
  manifest=json.loads(z.read("manifest.json"))
  for oldid,newid,backend,version in (("ra08-mono-x64-r18","ra08-mono-x64-r19","Mono","2020.3.17f1"),("ra08-il2cpp-x64-r18","ra08-il2cpp-x64-r19","IL2CPP","2019.4.31f1")):
   prior=next(p for p in catalog if p["ID"]==oldid);old=z.read("unity-ra/"+oldid+".zip")
   assert hashlib.sha256(old).hexdigest()==prior["ArchiveSHA256"]
   archive,plugin,h=build_ext(old,out/newid,backend)
   pin=prior.copy();pin.update(ID=newid,Version=version,ArchiveSHA256=hashlib.sha256(archive).hexdigest(),BuildEvidenceSHA256=hashlib.sha256(json.dumps({"base":prior["ArchiveSHA256"],"plugin":plugin,"specialized":h,"runtime_tested":False},sort_keys=True).encode()).hexdigest())
   catalog.append(pin);new["unity-ra/"+newid+".zip"]=archive
 oldcat.write_text(json.dumps(catalog,sort_keys=True,separators=(",",":"))+"\n","utf8")
 apply();overlay();menu21.apply(ui);menu22.apply(ui)
 # Reuse previous migration pins exactly; no Unreal executable change.
 (ui/"unreal_v01_pin_generated.go").write_text('package main\nvar unrealV01LauncherSHA = "44eedd232200bb16ce524c0a845c6ae1796999a66a9d0f571f6936564fce0c0e"\nvar unrealV02LauncherSHA = "30c0275dd37b79dc088c669517545215960afeb33a0c888a9ab609c3e0507ef5"\nvar unrealV03LauncherSHA = "7acababcde75a341cfd20f2a007b5a01f9a089f03c9c48a3e8b7f85e5839aa7a"\n',"utf8")
 pins={n:h for n,h in manifest["files"].items() if n=="siglus/IATraductoraSiglus.exe" or n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
 prior={"chimeOldLauncherSHA":"21fb6e2f70b371c6a9185b7ad5b9985499766d7067cfe44404a39807aba45d4c","chimePreviousLauncherSHA":"10335ac9740c7f82cfffbb64ae6682df5c38b35e6a72f2509b4d2c54961e8c1b","chimeV06LauncherSHA":"e72655fd753257e37de7602ebe6e1f7437db90591e5edd6273a820890d6f91f5","chimeV07LauncherSHA":"6ea128d83cb0a7b6fcac7a879426df89304b4be746903498222300484e511ed7","chimeV08LauncherSHA":"150fe4655f8c9298db91ccc42feef3559507cbe78b97dbc7cb350dab44c3d35b","chimeV09LauncherSHA":"1c94b65e9b45411c89a9e5cc29ab3cab4f52dfc956fc0747aea826212a1a4f04","chimeV11LauncherSHA":"1b3ef2892f19905070b1c2512e9e520bf0369c3ebe9f72708e44c141925b90f9"}
 (ui/"chime_payload_generated.go").write_text("package main\nvar chimePayloadJSON = "+json.dumps(json.dumps(pins,separators=(",",":")))+"\n"+"".join("var "+k+" = "+json.dumps(v)+"\n" for k,v in prior.items()),"utf8")
 for key,name in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin"),("main.chimeLauncherBytes","chime21.bin")):(ui/name).write_bytes(workers[key])
 (ui/"unreal22.bin").write_bytes(unreal)
 dest=out/"Servidor.exe";run("go","build","-trimpath","-ldflags",f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}","-o",dest,"./cmd/servidor")
 assert b.embedded_workers(dest)==workers and launcher_bytes(dest)==unreal
 payload=out/"new-payload.zip"; old_manifest=manifest["files"].copy();manifest["files"].update({n:hashlib.sha256(v).hexdigest() for n,v in new.items()})
 with zipfile.ZipFile(base) as z,zipfile.ZipFile(payload,"w",zipfile.ZIP_DEFLATED,compresslevel=1) as o:
  for info in z.infolist():
   if info.filename=="manifest.json":continue
   with z.open(info) as r,o.open(info,"w",force_zip64=info.file_size>=2**31) as w:shutil.copyfileobj(r,w)
  for n,v in new.items():o.writestr(n,v)
  o.writestr("manifest.json",json.dumps(manifest,separators=(",",":")).encode())
 with zipfile.ZipFile(payload) as z:
  assert len(z.namelist())==len(old_manifest)+3
  for n,h in old_manifest.items():
   with z.open(n) as r:assert hashlib.file_digest(r,"sha256").hexdigest()==h,n
 h=bytes.fromhex(b.digest(payload))
 with dest.open("ab") as w,payload.open("rb") as r:shutil.copyfileobj(r,w);w.write(struct.pack("<Q32s16s",payload.stat().st_size,h,b.MAGIC))
 b.footer(dest);run(dest,"--unity-ra-package-audit","--package",dest)
 print("UNITY_R19_ALL_OLD_FILES_AND_EMBEDDED_WORKERS_IDENTICAL",len(old_manifest),flush=True)
 print("UNITY_R19_SERVER_SHA256",b.digest(dest),flush=True)
if __name__=="__main__":build()
