#!/usr/bin/env python3
"""Un solo Servidor.exe con manifiesto, firmas y modelos locales propios."""
from __future__ import annotations
import argparse,hashlib,json,struct,zipfile,re,stat
from pathlib import Path

if __package__:
 from .pack_vxace_assets import validated_assets
else:
 from pack_vxace_assets import validated_assets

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
UNITY_PACKAGE_FILES={
 "unity/UnityR1Runtime.exe": "runtime",
 "unity/mono/UnityE1.Mono.dll": "mono",
 "unity/il2cpp/UnityE1.IL2CPP.dll": "il2cpp",
}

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

def unity_package_assets(runtime,mono,il2cpp,out):
 values={"runtime":runtime,"mono":mono,"il2cpp":il2cpp}
 if all(value is None for value in values.values()):return {}
 if any(value is None for value in values.values()):raise ValueError("IA_UNITY_R1_PACKAGE_INCOMPLETE")
 assets={}
 for name,source in zip(UNITY_PACKAGE_FILES,values.values()):
  source=Path(source)
  limit=512*1024*1024 if name.endswith("UnityR1Runtime.exe") else 64*1024*1024
  if source.is_symlink() or not source.is_file() or not 0<source.stat().st_size<=limit or source.resolve()==out.resolve():
   raise ValueError("IA_UNITY_R1_ASSET_INVALIDO")
  with source.open("rb") as stream:
   if stream.read(2)!=b"MZ":raise ValueError("IA_UNITY_R1_ASSET_PE_INVALIDO")
  assets[name]=source
 return assets

def build(executable:Path,worker:Path,plugin:Path,models:Path,out:Path,*,vxace_helper=None,vxace_plugin=None,web_host_dir=None,rpgxp_launcher=None,rpgxp_plugin=None,json_runtime_dir=None,unity_runtime=None,unity_mono=None,unity_il2cpp=None):
 if not executable.is_file() or not worker.is_file() or not plugin.is_file():
  raise RuntimeError("IA_ARCHIVOS_DE_COMPILACION_INCOMPLETOS")
 if out.resolve() in {executable.resolve(),worker.resolve(),plugin.resolve()}:
  raise RuntimeError("IA_NO_REEMPLAZAR_ORIGINALES")
 files={"IATraductora.exe":worker,"IATraductora.js":plugin}
 unity_assets=unity_package_assets(unity_runtime,unity_mono,unity_il2cpp,out)
 if out.resolve() in {p.resolve() for p in unity_assets.values()}:raise RuntimeError("IA_NO_REEMPLAZAR_ORIGINALES")
 files.update(unity_assets)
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
 a.add_argument('--unity-runtime',type=Path)
 a.add_argument('--unity-mono',type=Path)
 a.add_argument('--unity-il2cpp',type=Path)
 args=a.parse_args()
 build(args.bootstrap,args.worker,args.plugin,args.models,args.out,vxace_helper=args.vxace_helper,vxace_plugin=args.vxace_plugin,web_host_dir=args.web_host_dir,rpgxp_launcher=args.rpgxp_launcher,rpgxp_plugin=args.rpgxp_plugin,json_runtime_dir=args.json_runtime_dir,unity_runtime=args.unity_runtime,unity_mono=args.unity_mono,unity_il2cpp=args.unity_il2cpp)
