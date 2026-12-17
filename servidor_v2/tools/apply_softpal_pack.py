"""Append the SoftPAL launcher to the already-composed BGI package builder."""
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
PACK=ROOT/"tools"/"pack.py"

def once(src,old,new,code):
    if src.count(old)!=1:raise RuntimeError(code)
    return src.replace(old,new,1)

def apply():
    s=PACK.read_text("utf8")
    match=re.search(r"^def build\(([^\n]+)\):$",s,re.M)
    if not match:raise RuntimeError("IA_SOFTPAL_PACK_SIGNATURE_MISSING")
    arg=match.group(1)
    if "softpal_launcher=" in arg:raise RuntimeError("IA_SOFTPAL_PACK_DUPLICADO")
    s=s[:match.start(1)]+arg+",softpal_launcher=None"+s[match.end(1):]
    anchor='  files["bgi/bgi_live.dll"]=bgi_hook\n'
    addition=''' if softpal_launcher is not None:
  if (softpal_launcher.is_symlink() or not softpal_launcher.is_file() or
      not 1024<=softpal_launcher.stat().st_size<=32*1024*1024 or
      softpal_launcher.resolve()==out.resolve()):
   raise ValueError("IA_SOFTPAL_LANZADOR_INVALIDO")
  raw=softpal_launcher.read_bytes()
  if raw[:2]!=b"MZ" or len(raw)<128:
   raise ValueError("IA_SOFTPAL_LANZADOR_PE_INVALIDO")
  offset=int.from_bytes(raw[0x3c:0x40],"little")
  if (offset<64 or offset+26>len(raw) or raw[offset:offset+4]!=b"PE\\0\\0"
      or int.from_bytes(raw[offset+4:offset+6],"little")!=0x8664):
   raise ValueError("IA_SOFTPAL_LANZADOR_X64_INVALIDO")
  files["softpal/SoftPAL IA.exe"]=softpal_launcher
'''
    s=once(s,anchor,anchor+addition,"IA_SOFTPAL_PACK_ASSET_ANCHOR")
    anchor=" a.add_argument('--bgi-hook',type=Path)"
    s=once(s,anchor,anchor+"\n a.add_argument('--softpal-launcher',type=Path)","IA_SOFTPAL_PACK_CLI_ANCHOR")
    anchor="bgi_hook=args.bgi_hook"
    s=once(s,anchor,anchor+",softpal_launcher=args.softpal_launcher","IA_SOFTPAL_PACK_CALL_ANCHOR")
    compile(s,str(PACK),"exec")
    PACK.write_text(s,encoding="utf8",newline="\n")
    print("IA_SOFTPAL_PACKAGE_OVERLAY_APPLIED")
if __name__=="__main__":apply()
