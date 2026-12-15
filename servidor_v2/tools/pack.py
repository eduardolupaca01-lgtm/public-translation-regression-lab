#!/usr/bin/env python3
"""Un solo Servidor.exe con manifiesto, firmas y modelos locales propios."""
from __future__ import annotations
import argparse,hashlib,json,struct,zipfile,re,stat
from pathlib import Path

if __package__:
 from .pack_vxace_assets import validated_assets
 from .unity_ra_release import read_catalog,validate_release
 from .unity_ra_experimental import read_experimental_catalog,validate_experimental
else:
 from pack_vxace_assets import validated_assets
 from unity_ra_release import read_catalog,validate_release
 from unity_ra_experimental import read_experimental_catalog,validate_experimental

SCHEMA="ia-traductora-package-v1"
MAGIC=b"SERVIDOR2ZIPSHA1"
assert len(MAGIC)==16
MODELS=("opus_ja_es","opus_en_es")
SUFFIX=("model.bin","source.spm","target.spm","config.json",
        "shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json")
def digest(file:Path):
 h=hashlib.sha256()
 with file.open("rb") as stream:
  for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
 return h.hexdigest()
WEB_HOST=("Jugar-IA.exe","Jugar-IA.exe.config","Microsoft.Web.WebView2.Core.dll",
          "Microsoft.Web.WebView2.WinForms.dll","WebView2Loader.dll","WebView2-LICENSE.txt")
JSON_RUNTIME_REQUIRED={"IATraductora.exe","_internal/python311.dll","_internal/base_library.zip"}
JSON_RUNTIME_NONEMPTY={".exe",".dll",".pyd",".zip",".lib",".sys",".ocx",".so",".dylib",".bin",".pyc",".pyo",".dat",".spm",".whl"}
JSON_RUNTIME_RESERVED={"CON","PRN","AUX","NUL","CONIN$","CONOUT$"}|{p+str(n) for p in ("COM","LPT") for n in range(10)}

def json_runtime_error(reason,relative=""):
 # Only names inside the locally built runtime are reported, never
 # absolute paths, file contents, credentials or game resources.
 raise ValueError("IA_MV_JSON_RUNTIME_PAQUETE_INVALIDO:"+reason+
                  (":"+json.dumps(relative[:240],ensure_ascii=True) if relative else ""))

def json_runtime_name(relative):
 if len("json-runtime/"+relative)>240 or not (relative=="IATraductora.exe" or relative.startswith("_internal/")):
  return False
 for part in relative.split("/"):
  if (not part or part in (".","..") or part.endswith(("."," ")) or
      any(not 32<=ord(c)<=126 or c in '<>:"\\|?*' for c in part) or
      part.split(".",1)[0].rstrip(" ").upper() in JSON_RUNTIME_RESERVED):
   return False
 return True

def json_runtime_size_valid(relative,size):
 # Empty typing markers, metadata, and Python package initializers
 # are legitimate. Empty native code, archives, bytecode and required
 # bootstrap assets are still rejected.
 if size>0:return True
 return size==0 and relative not in JSON_RUNTIME_REQUIRED and Path(relative).suffix.lower() not in JSON_RUNTIME_NONEMPTY

def json_runtime_assets(root:Path):
 if not root.is_dir() or root.is_symlink() or getattr(root.lstat(),"st_file_attributes",0)&0x400:
  json_runtime_error("RAIZ")
 assets={}
 seen={}
 for source in sorted(root.rglob("*")):
  rel=source.relative_to(root).as_posix()
  st=source.lstat()
  if source.is_symlink() or getattr(st,"st_file_attributes",0)&0x400:
   json_runtime_error("ENLACE",rel)
  if source.is_dir():continue
  if not stat.S_ISREG(st.st_mode):json_runtime_error("TIPO",rel)
  if not json_runtime_name(rel):json_runtime_error("NOMBRE",rel)
  if not json_runtime_size_valid(rel,st.st_size):json_runtime_error("VACIO",rel)
  name="json-runtime/"+rel
  # Detect file/directory collisions and case-insensitive aliases.
  parts=name.split("/")
  for i in range(1,len(parts)+1):
   prefix="/".join(parts[:i])
   entry=(prefix,i==len(parts))
   old=seen.setdefault(prefix.lower(),entry)
   if old!=entry:json_runtime_error("COLISION",rel)
  if name in assets:json_runtime_error("DUPLICADO",rel)
  assets[name]=source
  if len(assets)>1024:raise ValueError("IA_MV_JSON_RUNTIME_PAQUETE_EXCESIVO")
 if not all("json-runtime/"+name in assets for name in JSON_RUNTIME_REQUIRED):
  raise ValueError("IA_MV_JSON_RUNTIME_PAQUETE_INCOMPLETO")
 return assets

def is_x86_pe(path:Path):
 try:
  with path.open("rb") as stream:
   dos=stream.read(64)
   if len(dos)!=64 or dos[:2]!=b"MZ":return False
   offset=int.from_bytes(dos[60:64],"little")
   if not 64<=offset<=1024*1024:return False
   stream.seek(offset)
   header=stream.read(26)
  return len(header)==26 and header[:4]==b"PE\0\0" and header[4:6]==b"\x4c\x01" and header[24:26]==b"\x0b\x01"
 except OSError:
  return False

def unity_ra_assets(folder:Path,out:Path,experimental=False):
 """Only archives explicitly approved by the same compile-time catalog."""
 profiles=read_experimental_catalog() if experimental else read_catalog()
 allowed={p["ID"]:p["ArchiveSHA256"] for p in profiles}
 if not folder.is_dir() or folder.is_symlink():raise RuntimeError("IA_UNITY_RA_DIRECTORIO_INVALIDO")
 assets={}
 for source in folder.iterdir():
  ident=source.stem
  st=source.lstat()
  if source.name!=ident+".zip" or ident not in allowed or source.is_symlink() or not stat.S_ISREG(st.st_mode) or getattr(st,"st_file_attributes",0)&0x400 or not 0<st.st_size<=128*1024*1024 or source.resolve()==out.resolve() or digest(source)!=allowed[ident]:
   raise RuntimeError("IA_UNITY_RA_ARCHIVO_NO_CERTIFICADO")
  assets["unity-ra/"+source.name]=source
 if set(assets)!={"unity-ra/"+ident+".zip" for ident in allowed}:raise RuntimeError("IA_UNITY_RA_PAQUETES_INCOMPLETOS")
 return assets

def build(executable:Path,worker:Path,plugin:Path,models:Path,out:Path,*,vxace_helper=None,vxace_plugin=None,web_host_dir=None,rpgxp_launcher=None,rpgxp_plugin=None,json_runtime_dir=None,unity_ra_dir=None,require_unity_ra=False,experimental_unity_ra=False,siglus_worker=None,siglus_cli=None,siglus_license=None,siglus_live_probe=None,siglus_live_hook=None,visual_novel_bridge=None):
 if experimental_unity_ra and (require_unity_ra or unity_ra_dir is None or read_catalog()):raise RuntimeError("IA_UNITY_RA_EXPERIMENTAL_MODE_CONFLICT")
 if not executable.is_file() or not worker.is_file() or not plugin.is_file():
  raise RuntimeError("IA_ARCHIVOS_DE_COMPILACION_INCOMPLETOS")
 if out.resolve() in {executable.resolve(),worker.resolve(),plugin.resolve()}:
  raise RuntimeError("IA_NO_REEMPLAZAR_ORIGINALES")
 files={"IATraductora.exe":worker,"IATraductora.js":plugin}
 if visual_novel_bridge is not None:
  if (visual_novel_bridge.is_symlink() or not visual_novel_bridge.is_file()
      or not 0<visual_novel_bridge.stat().st_size<=256*1024
      or visual_novel_bridge.resolve()==out.resolve()):
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_ASSET_INVALIDO")
  bridge=visual_novel_bridge.read_bytes()
  if not bridge.startswith(b"(function (root)") or b"ia-visual-novel-live-v1" not in bridge:
   raise ValueError("IA_VISUAL_NOVEL_BRIDGE_NO_VERIFICADO")
  bridge.decode("utf-8",errors="strict")
  files["visual-novel/visual_novel_live.js"]=visual_novel_bridge
 siglus_assets=(siglus_worker,siglus_cli,siglus_license,siglus_live_probe,siglus_live_hook)
 if len([x for x in siglus_assets if x is not None]) not in (0,5):
  raise ValueError("IA_SIGLUS_PAQUETE_INCOMPLETO")
 if siglus_worker is not None:
  for source,limit in ((siglus_worker,128*1024*1024),(siglus_cli,128*1024*1024),(siglus_license,64*1024),(siglus_live_probe,128*1024*1024),(siglus_live_hook,128*1024*1024)):
   if source.is_symlink() or not source.is_file() or not 0<source.stat().st_size<=limit or source.resolve()==out.resolve():
    raise ValueError("IA_SIGLUS_ASSET_INVALIDO")
  raw=siglus_license.read_text(encoding="utf-8")
  if "UNICODE LICENSE V3" not in raw or "Unicode, Inc." not in raw:
   raise ValueError("IA_SIGLUS_LICENCIA_NO_VERIFICADA")
  notice=Path(__file__).resolve().parents[1]/"siglus"/"NOTICE.txt"
  if not notice.is_file() or notice.is_symlink() or not 0<notice.stat().st_size<=16*1024:
   raise ValueError("IA_SIGLUS_NOTICE_NO_VERIFICADO")
  if not is_x86_pe(siglus_live_probe) or not is_x86_pe(siglus_live_hook):
   raise ValueError("IA_SIGLUS_LIVE_PE_X86_INVALIDO")
  files["siglus/IATraductoraSiglus.exe"]=siglus_worker
  files["siglus/siglus-ssu.exe"]=siglus_cli
  files["siglus/LICENSE.txt"]=siglus_license
  files["siglus/NOTICE.txt"]=notice
  live_license=Path(__file__).resolve().parents[1]/"siglus_live"/"MINHOOK-LICENSE.txt"
  if live_license.is_symlink() or not live_license.is_file() or not 0<live_license.stat().st_size<=64*1024:
   raise ValueError("IA_SIGLUS_LIVE_LICENSE_MISSING")
  files["siglus-live/SIGLUS-LIVE-PROBE.exe"]=siglus_live_probe
  files["siglus-live/siglus-live-hook.dll"]=siglus_live_hook
  files["siglus-live/MINHOOK-LICENSE.txt"]=live_license
 if unity_ra_dir is not None:
  files.update(unity_ra_assets(unity_ra_dir,out,experimental_unity_ra))
 if json_runtime_dir is not None:
  assets=json_runtime_assets(json_runtime_dir)
  if out.resolve() in {p.resolve() for p in assets.values()}:raise RuntimeError("IA_NO_REEMPLAZAR_ORIGINALES")
  files.update(assets)
 if (vxace_helper is None)!=(vxace_plugin is None):
  raise ValueError("IA_VXACE_PAQUETE_INCOMPLETO")
 if vxace_helper is not None:
  assets=validated_assets(vxace_helper,vxace_plugin)
  if out.resolve() in {asset.resolve() for asset in assets.values()}:
   raise ValueError("IA_NO_REEMPLAZAR_ORIGINALES")
  files.update(assets)
 if (rpgxp_launcher is None)!=(rpgxp_plugin is None):
  raise ValueError("IA_RPGXP_PAQUETE_INCOMPLETO")
 if rpgxp_launcher is not None:
  for source,limit in ((rpgxp_launcher,128*1024*1024),(rpgxp_plugin,1024*1024)):
   if source.is_symlink() or not source.is_file() or not 0<source.stat().st_size<=limit or source.resolve()==out.resolve():
    raise ValueError("IA_RPGXP_ASSET_INVALIDO")
  with rpgxp_launcher.open("rb") as stream:
   dos=stream.read(64)
   if len(dos)!=64 or dos[:2]!=b"MZ":raise ValueError("IA_RPGXP_LAUNCHER_PE")
   off=int.from_bytes(dos[60:64],"little")
   if not 64<=off<=1024*1024:raise ValueError("IA_RPGXP_LAUNCHER_PE")
   stream.seek(off);h=stream.read(26)
  if len(h)!=26 or h[:4]!=b"PE\0\0" or h[4:6]!=b"\x64\x86" or h[24:26]!=b"\x0b\x02":
   raise ValueError("IA_RPGXP_LAUNCHER_X64")
  raw=rpgxp_plugin.read_bytes()
  if raw.splitlines()[0]!=b"# IA_TRADUCTORA_RPGXP_RGSS1_OWNER_V1" or b"RPGXP-RGSS1-R43-LAB-2" not in raw:
   raise ValueError("IA_RPGXP_PLUGIN_NO_VERIFICADO")
  raw.decode("utf8",errors="strict")
  files["rpgxp-launcher.exe"]=rpgxp_launcher
  files["rpgxp/IATraductoraXP.rb"]=rpgxp_plugin
 if web_host_dir is not None:
  for filename in WEB_HOST:
   source=Path(web_host_dir)/filename
   if (not source.is_file() or source.is_symlink() or not 0<source.stat().st_size<=32*1024*1024
       or source.resolve()==out.resolve()):
    raise RuntimeError("IA_WEB_HOST_PAQUETE_INCOMPLETO")
   files["webhost/"+filename]=source
 for lang in MODELS:
  for filename in SUFFIX:
   source=models/lang/filename
   if not source.is_file():raise RuntimeError("IA_MODELO_O_LICENCIA_FALTANTE")
   files[f"models/{lang}/{filename}"]=source
  optional=models/lang/"OPUS_LICENSE.txt"
  if not optional.is_file():raise RuntimeError("IA_LICENCIA_MODELO_FALTANTE")
  files[f"models/{lang}/OPUS_LICENSE.txt"]=optional
 checks={name:digest(p) for name,p in files.items()}
 if experimental_unity_ra:
  validate_experimental(files)
 elif unity_ra_dir is not None or require_unity_ra:
  validate_release(files,checks,require_unity_ra)
 metadata={"schema":SCHEMA,"files":checks}
 manifest=json.dumps(metadata,separators=(",",":")).encode("utf8")
 if len(manifest)>256*1024 or sum(p.stat().st_size for p in files.values())+len(manifest)>900*1024*1024:
  raise RuntimeError("IA_PAQUETE_EXCESIVO")
 import tempfile,os
 with tempfile.TemporaryDirectory() as d:
  temp=Path(d)/"assets.zip"
  with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5,
                       allowZip64=True) as archive:
   for name,p in files.items():archive.write(p,name)
   archive.writestr("manifest.json",manifest)
  length=temp.stat().st_size
  if length>900*1024*1024:raise RuntimeError("IA_PAQUETE_EXCESIVO")
  # Appended ZIP footer: length:uint64 + sha256:32 + marker:16.
  with out.open("xb") as target:
   with executable.open("rb") as src:
    for block in iter(lambda:src.read(1024*1024),b""):target.write(block)
   with temp.open("rb") as src:
    for block in iter(lambda:src.read(1024*1024),b""):target.write(block)
   target.write(struct.pack("<Q",length)+bytes.fromhex(digest(temp))+MAGIC)
 print("IA_TRADUCTORA_SINGLE_EXE_SHA256",digest(out))
if __name__=="__main__":
 a=argparse.ArgumentParser()
 for arg in ("bootstrap","worker","plugin","models","out"):a.add_argument("--"+arg,type=Path,required=True)
 a.add_argument('--vxace-helper',type=Path)
 a.add_argument('--vxace-plugin',type=Path)
 a.add_argument('--web-host-dir',type=Path)
 a.add_argument('--rpgxp-launcher',type=Path)
 a.add_argument('--rpgxp-plugin',type=Path)
 a.add_argument('--json-runtime-dir',type=Path)
 a.add_argument('--unity-ra-dir',type=Path)
 a.add_argument('--require-unity-ra',action='store_true')
 a.add_argument('--experimental-unity-ra',action='store_true')
 a.add_argument('--siglus-worker',type=Path)
 a.add_argument('--siglus-cli',type=Path)
 a.add_argument('--siglus-license',type=Path)
 a.add_argument('--siglus-live-probe',type=Path)
 a.add_argument('--siglus-live-hook',type=Path)
 a.add_argument('--visual-novel-bridge',type=Path)
 args=a.parse_args()
 build(args.bootstrap,args.worker,args.plugin,args.models,args.out,vxace_helper=args.vxace_helper,vxace_plugin=args.vxace_plugin,web_host_dir=args.web_host_dir,rpgxp_launcher=args.rpgxp_launcher,rpgxp_plugin=args.rpgxp_plugin,json_runtime_dir=args.json_runtime_dir,unity_ra_dir=args.unity_ra_dir,require_unity_ra=args.require_unity_ra,experimental_unity_ra=args.experimental_unity_ra,siglus_worker=args.siglus_worker,siglus_cli=args.siglus_cli,siglus_license=args.siglus_license,siglus_live_probe=args.siglus_live_probe,siglus_live_hook=args.siglus_live_hook,visual_novel_bridge=args.visual_novel_bridge)
