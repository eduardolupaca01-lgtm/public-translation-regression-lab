"""Rebuild only the GameMaker Studio, Electron and KiriKiri workers on the verified 30-engine base."""
from pathlib import Path
import os,sys,json,hashlib,zipfile,shutil,struct,subprocess
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/"chime21"),str(HERE.parent/"unreal22"),str(HERE.parent/"unity422"),str(HERE.parent/"unity423"),str(HERE.parent/"lancarse23"),str(HERE.parent/"gust26"),str(HERE.parent/"anim27")]
import build_server21 as b
import menu21,menu22,menu23
sys.path.insert(0,str(HERE.parent/"yofu23"))
sys.path.insert(0,str(HERE.parent/"godot51"))
import menu_yofu
from godot51_apply import apply as apply_godot51
sys.path.insert(0,str(HERE.parent/"godot53"))
from godot53_apply import apply as apply_godot53
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/"wolf41"))
from wolf41_repack import route as route_worker
sys.path.insert(0,str(HERE.parent/"kirikiri24"))
import menu24
from overlay23 import apply23
sys.path.insert(0,str(HERE.parent/"gamemaker25"))
import menu25,menu26,menu27
from build_server22 import launcher_bytes
from integrar import overlay,ui,run
from overlay22 import apply
BASE_SHA="7eda802fee3e08d9f0afca5375a7bb0c5a97ee87af4a5052ec464182d2d61196"
sys.path.insert(0,str(HERE.parent/"javascript_native"))
from overlay_native import apply as apply_js_native
sys.path.insert(0,str(HERE.parent/"construct28"))
import menu28
sys.path.insert(0,str(HERE.parent/"gamemaker_studio25"))
from overlay_studio import apply as apply_studio
sys.path.insert(0,str(HERE.parent/"dxlib29"))
import menu29
import menu30
def verify_catalog(base,head):
 raw=head.read_bytes();key=b'[{"Arch":"x86","ArchiveSHA256":'
 assert raw.count(key)==1
 i=raw.index(key);catalog,_=json.JSONDecoder().raw_decode(raw[i:i+65536].decode("utf8","replace"))
 assert len(catalog)==21 and len({p["ID"] for p in catalog})==21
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
def previous_bridge(head,symbol):
 import pefile
 lines=subprocess.check_output(["go","tool","nm",str(head)],text=True).splitlines()
 vals=[int(line.split()[0],16) for line in lines if len(line.split())==3 and line.split()[-1]==symbol]
 assert len(vals)==1,symbol
 with pefile.PE(str(head),fast_load=True) as pe:
  base=pe.OPTIONAL_HEADER.ImageBase;addr=vals[0]
  if addr<base:addr+=base
  ptr,n,cap=struct.unpack("<QQQ",pe.get_data(addr-base,24))
  assert 1024<n<=262144 and n==cap and ptr>=base
  raw=pe.get_data(ptr-base,n)
  assert len(raw)==n and raw.startswith(b"extends ")
  print("GODOT51_PREVIOUS_BRIDGE",symbol,hashlib.sha256(raw).hexdigest(),flush=True)
  return raw
def read_tyrano_worker(head):
 import pefile
 symbol="main.tyranoNativeLauncherEmbedded"
 lines=subprocess.check_output(["go","tool","nm",str(head)],text=True).splitlines()
 vals=[int(line.split()[0],16) for line in lines if len(line.split())==3 and line.split()[-1]==symbol]
 assert len(vals)==1
 with pefile.PE(str(head),fast_load=True) as pe:
  base=pe.OPTIONAL_HEADER.ImageBase;addr=vals[0]
  if addr<base:addr+=base
  ptr,n,cap=struct.unpack("<QQQ",pe.get_data(addr-base,24))
  assert 1024<n<=256*1024*1024 and n==cap and ptr>=base
  raw=pe.get_data(ptr-base,n);assert len(raw)==n and raw[:2]==b"MZ";return raw
def build():
 base=Path(os.environ["CN_SERVER"]);out=Path(os.environ["RUNNER_TEMP"]);assert b.digest(base)==BASE_SHA
 head=b.get_head(base,out/"r22-head.exe");worker_pin,count=verify_catalog(base,head)
 latest=Path(os.environ["LATEST_V4"]);assert b.digest(latest)=="a1744afb138a0baa4dc8ac17950e83300494028d2f0303637e8043e87fa45b57"
 latest_head=b.get_head(latest,out/"family-v4-head.exe")
 assert b.footer(latest)[1:]==b.footer(base)[1:]
 old_studio=launcher_bytes(latest_head,"main.gmStudioWorker")
 assert hashlib.sha256(old_studio).hexdigest()=="967d6fec7e1b18f85624abafab545d7eb2a663218979d8412358f4d40af5574f"
 (ui/"gm_studio_v3_pin_generated.go").write_text("package main\nconst gmStudioV3SHA = \""+hashlib.sha256(old_studio).hexdigest()+"\"\n","utf8")
 assert count==243,count
 workers=b.embedded_workers(head);unreal=launcher_bytes(head)
 lancarse=launcher_bytes(head,"main.lancarseLauncherBytes")
 print("YOFU_BASE_LANCARSE_SHA256",hashlib.sha256(lancarse).hexdigest(),flush=True)
 with zipfile.ZipFile(base) as z:manifest=json.loads(z.read("manifest.json"))
 apply();apply23();overlay();menu21.apply(ui);menu22.apply(ui);menu23.apply(ui);menu_yofu.apply(ui);apply_godot51(Path.cwd(),[previous_bridge(head,"main.godotBridgeFix51Previous"+str(i)) for i in range(3)])
 current=[previous_bridge(head,"main.godotBridgeFix53Previous"+str(i)) for i in range(3)]
 assert hashlib.sha256(current[2]).hexdigest()=="02f88d097107b5119566fb0bcf449059003f74c546977c27fee0b05604e90615"
 apply_godot53(Path.cwd(),current)
 menu24.apply(ui);menu25.apply(ui);menu26.apply(ui);menu27.apply(ui);apply_js_native(ui);menu28.apply(ui);apply_studio(ui);menu29.apply(ui);menu30.apply(ui)
 previous_kiri=launcher_bytes(head,"main.kirikiriLauncherBytes");assert previous_kiri[:2]==b"MZ"
 v15_base=Path(os.environ["KIRI_V15_BASE"]);assert b.digest(v15_base)=="0331052ae4c79ac38c4699d52b31622d10be038ee4728bc38f0e8918563a6768"
 v15_head=b.get_head(v15_base,out/"kiri-v15-head.exe")
 v15=launcher_bytes(v15_head,"main.kirikiriLauncherBytes");assert v15[:2]==b"MZ"
 old_js=launcher_bytes(head,"main.jsNativeWorker");assert old_js[:2]==b"MZ"
 (ui/"family_v3_pins_generated.go").write_text('package main\nconst kiriV16SHA = "'+hashlib.sha256(previous_kiri).hexdigest()+'"\nconst jsFamilyV2SHA = "'+hashlib.sha256(old_js).hexdigest()+'"\n',"utf8")
 prior_kiri="8a024dbdb56218483f473fbf7fdae3b73de92e05d4790c246aeba2fe709cb95a"
 (ui/"kirikiri_v14_pin_generated.go").write_text('package main\nconst kiriV04SHA = "c9381b0b65e7ef338630a61eda840a8ec7abe9c45a2f39fc47114ea4b4b0ca5d"\nconst kiriV05SHA = "66ae0c687b1285711105be12596ed8424f2187a4c59fd5e1752f649fd0aba562"\nconst kiriV06SHA = "e318b312490e10f3e16ec9ff81724c91bae592427ad85093e72bb8a66ade7fb3"\nconst kiriV07SHA = "e81eadcc955ce7d653978ffc89a91a9137f26c48672622d0123284b85eead64c"\nconst kiriV08SHA = "c070c0272d24e03974437a5a173e1204a0bb51e644b375976a542d3d63dcf526"\nconst kiriV09SHA = "c86cdfbe400954b41b1fd057115b548852e804bb24e062ff3878cdfd8ee57438"\nconst kiriV10SHA = "35fba5955756a83e1377017f4d1e2080505341d0a546c8f40c670c69efe4bf3c"\nconst kiriV11SHA = "505560e72684afec19f8aeeac16e91d213a4e95b2d66cae65aebb7e8a39e7db1"\nconst kiriV12SHA = "c9a54bb069079d956610fc1939c5a5d218f0b8b0160e069e4df2e6c8e6303685"\nconst kiriV13SHA = "16540711548fdf56f04cf56d4db5877d9d14edc5adbe0888228e74169c1336bc"\nconst kiriV14SHA = "'+prior_kiri+'"\n',"utf8")
 with (ui/"kirikiri_v14_pin_generated.go").open("a",encoding="utf8") as f:f.write('const kiriV15SHA = "'+hashlib.sha256(v15).hexdigest()+'"\n')
 print("KIRIKIRI24_V14_LAUNCHER_PIN",prior_kiri,flush=True)
 # Reuse previous migration pins exactly; no Unreal executable change.
 (ui/"unreal_v01_pin_generated.go").write_text('package main\nvar unrealV01LauncherSHA = "44eedd232200bb16ce524c0a845c6ae1796999a66a9d0f571f6936564fce0c0e"\nvar unrealV02LauncherSHA = "30c0275dd37b79dc088c669517545215960afeb33a0c888a9ab609c3e0507ef5"\nvar unrealV03LauncherSHA = "7acababcde75a341cfd20f2a007b5a01f9a089f03c9c48a3e8b7f85e5839aa7a"\n',"utf8")
 pins={n:h for n,h in manifest["files"].items() if n=="siglus/IATraductoraSiglus.exe" or n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
 prior={"chimeOldLauncherSHA":"21fb6e2f70b371c6a9185b7ad5b9985499766d7067cfe44404a39807aba45d4c","chimePreviousLauncherSHA":"10335ac9740c7f82cfffbb64ae6682df5c38b35e6a72f2509b4d2c54961e8c1b","chimeV06LauncherSHA":"e72655fd753257e37de7602ebe6e1f7437db90591e5edd6273a820890d6f91f5","chimeV07LauncherSHA":"6ea128d83cb0a7b6fcac7a879426df89304b4be746903498222300484e511ed7","chimeV08LauncherSHA":"150fe4655f8c9298db91ccc42feef3559507cbe78b97dbc7cb350dab44c3d35b","chimeV09LauncherSHA":"1c94b65e9b45411c89a9e5cc29ab3cab4f52dfc956fc0747aea826212a1a4f04","chimeV11LauncherSHA":"1b3ef2892f19905070b1c2512e9e520bf0369c3ebe9f72708e44c141925b90f9"}
 (ui/"chime_payload_generated.go").write_text("package main\nvar chimePayloadJSON = "+json.dumps(json.dumps(pins,separators=(",",":")))+"\n"+"".join("var "+k+" = "+json.dumps(v)+"\n" for k,v in prior.items()),"utf8")
 for key,name in (("main.inicioIA","inicio.bin"),("main.lecturaIA","lectura.bin"),("main.chimeLauncherBytes","chime21.bin")):(ui/name).write_bytes(workers[key])
 (ui/"unreal22.bin").write_bytes(unreal)
 assert lancarse[:2]==b"MZ"
 yofu=launcher_bytes(head,"main.yofuLauncherBytes");assert yofu[:2]==b"MZ"
 (ui/"yofu20.bin").write_bytes(yofu)
 (ui/"lancarse23.bin").write_bytes(lancarse)
 wolf=launcher_bytes(head,"main.wolf36LecturaIA")
 assert hashlib.sha256(wolf).hexdigest()=="e7baef3f85706976bc541c225d375f60dd6922925a73c24a144b4879ae468159"
 (ui/"wolf36.bin").write_bytes(wolf)
 route_worker(ui)
 kiri=launcher_bytes(latest_head,"main.kirikiriLauncherBytes")
 assert kiri[:2]==b"MZ"
 (ui/"kirikiri24.bin").write_bytes(kiri)
 print("KIRIKIRI24_BASE_WOLF41_IDENTICAL",hashlib.sha256(wolf).hexdigest(),flush=True)
 prior_pg=launcher_bytes(head,"main.gamemakerLauncherBytes");prior_pg_sha=hashlib.sha256(prior_pg).hexdigest()
 assert prior_pg[:2]==b"MZ"
 prior_pg_sha="e219a47764c536d86a7052f5236d5cae30bfec491939aab68ed50a1cd406c432"
 (ui/"gamemaker_v01_pin_generated.go").write_text('package main\nconst pgV01SHA = "56a8fbc192ca6b95bb01925fde25a4086f8858d748bbfcf4b02b5a629029f033"\nconst pgV02SHA = "'+prior_pg_sha+'"\n',"utf8")
 pgmm=prior_pg
 old_base=Path(os.environ["GUST_V01_BASE"]);assert b.digest(old_base)=="d78ded4080d8d04580a00b72842877a59520e06cd6ec142402c1c3bed6c69297"
 old_head=b.get_head(old_base,out/"gust-v01-head.exe")
 prior_gust=launcher_bytes(old_head,"main.gustLauncherBytes");assert prior_gust[:2]==b"MZ"
 # Preserve original V0.1 pin from verified earlier migration; V0.2 pin from the verified user installation.
 (ui/"gust_v01_pin_generated.go").write_text('package main\nconst gustV01SHA = "'+hashlib.sha256(prior_gust).hexdigest()+'"\nconst gustV02SHA = "969fcdc50dca5fb0e89b8c76d962677e913b838bff80456d77446a406f66a1f5"\n',"utf8")
 gust=launcher_bytes(head,"main.gustLauncherBytes");assert gust[:2]==b"MZ"
 anim=launcher_bytes(head,"main.animLauncherBytes");assert anim[:2]==b"MZ"
 (ui/"anim27.bin").write_bytes(anim)
 (ui/"gust26.bin").write_bytes(gust)
 (ui/"gamemaker25.bin").write_bytes(pgmm)
 dedicated=read_tyrano_worker(head);assert len(dedicated)>1000000
 js=launcher_bytes(latest_head,"main.jsNativeWorker");assert js[:2]==b"MZ"
 construct=launcher_bytes(head,"main.constructLauncherBytes");assert construct[:2]==b"MZ"
 classic=launcher_bytes(head,"main.constructClassicLauncherBytes");assert classic[:2]==b"MZ"
 studio=Path(os.environ["STUDIO_WORKER"]).read_bytes();assert studio[:2]==b"MZ" and studio!=old_studio
 dxworker=launcher_bytes(head,"main.dxlibLauncherBytes");assert dxworker[:2]==b"MZ"
 gsworker=launcher_bytes(head,"main.gswinLauncherBytes");assert gsworker[:2]==b"MZ"
 (ui/"gswin30.bin").write_bytes(gsworker)
 (ui/"dxlib29.bin").write_bytes(dxworker)
 (ui/"gamemaker-studio25.bin").write_bytes(studio)
 (ui/"construct-classic28.bin").write_bytes(classic)
 (ui/"construct28.bin").write_bytes(construct)
 (ui/"javascript_native.bin").write_bytes(js)
 (ui/"tyrano_v8_worker.bin").write_bytes(dedicated)
 (ui/"tyrano_v8_worker_generated.go").write_text('package main\nimport _ "embed"\n//go:embed tyrano_v8_worker.bin\nvar tyranoNativeLauncherEmbedded []byte\nfunc init(){tyranoNativeLauncherBytes=tyranoNativeLauncherEmbedded}\n',"utf8")
 shutil.copyfile(HERE/"family_fix_test_windows.go",ui/"family_fix_test_windows.go")
 dest=out/"Servidor.exe";run("go","build","-trimpath","-ldflags",f"-H=windowsgui -X main.flashWorkerPin={worker_pin} -X main.srpgWorkerPin={worker_pin}","-o",dest,"./cmd/servidor")
 assert b.embedded_workers(dest)==workers and launcher_bytes(dest)==unreal
 assert read_tyrano_worker(dest)==dedicated
 assert launcher_bytes(dest,"main.jsNativeWorker")==js
 assert launcher_bytes(dest,"main.constructLauncherBytes")==construct
 assert launcher_bytes(dest,"main.constructClassicLauncherBytes")==classic
 assert launcher_bytes(dest,"main.gmStudioWorker")==studio
 assert launcher_bytes(dest,"main.dxlibLauncherBytes")==dxworker
 assert launcher_bytes(dest,"main.gswinLauncherBytes")==gsworker
 print("GSWIN30_DXLIB29_WORKER_IDENTICAL",hashlib.sha256(dxworker).hexdigest(),flush=True)
 print("GAME_MAKER_STUDIO_NATIVE_WORKER_EMBEDDED",hashlib.sha256(studio).hexdigest(),flush=True)
 print("CONSTRUCT3_V01_WORKER_BYTE_IDENTICAL",hashlib.sha256(construct).hexdigest(),flush=True)
 assert launcher_bytes(dest,"main.lancarseLauncherBytes")==lancarse
 assert launcher_bytes(dest,"main.yofuLauncherBytes")==yofu
 assert launcher_bytes(dest,"main.wolf36LecturaIA")==wolf
 assert launcher_bytes(dest,"main.kirikiriLauncherBytes")==kiri
 assert launcher_bytes(dest,"main.gamemakerLauncherBytes")==pgmm
 assert launcher_bytes(dest,"main.gustLauncherBytes")==gust
 assert launcher_bytes(dest,"main.animLauncherBytes")==anim
 # Exact V4 comparison, including KiriKiri and the previous JS renderer.
 for sym in ("main.kirikiriLauncherBytes","main.jsNativeWorker","main.constructLauncherBytes","main.constructClassicLauncherBytes","main.dxlibLauncherBytes","main.gswinLauncherBytes","main.lancarseLauncherBytes","main.yofuLauncherBytes","main.wolf36LecturaIA","main.gamemakerLauncherBytes","main.gustLauncherBytes","main.animLauncherBytes"):
  assert launcher_bytes(dest,sym)==launcher_bytes(latest_head,sym),sym
 assert b.embedded_workers(dest)==b.embedded_workers(latest_head)
 assert read_tyrano_worker(dest)==read_tyrano_worker(latest_head)
 print("FAMILY_V5_KIRIKIRI_AND_JS_NATIVE_V4_BYTE_IDENTICAL",hashlib.sha256(kiri).hexdigest(),hashlib.sha256(js).hexdigest(),flush=True)
 for name in ("godotBridge","godotBridgeModern","godotBridgeModern47"):
  assert previous_bridge(dest,"main."+name)==previous_bridge(head,"main."+name),name
 print("GODOT53_YOFU_LANCARSE_BINARY_IDENTICAL",flush=True)
 offset,size,h=b.footer(base)
 with base.open("rb") as r,dest.open("ab") as w:r.seek(offset);shutil.copyfileobj(r,w)
 assert b.footer(dest)[1:]==(size,h)
 run(dest,"--unity-ra-package-audit","--package",dest)
 print("FAMILY30_ALL_243_PAYLOAD_FILES_AND_UNCHANGED_LAUNCHERS_PRESERVED",flush=True)
 print("FAMILY30_SERVER_SHA256",b.digest(dest),flush=True)
if __name__=="__main__":build()



