"""Motor 12 launcher composition, after the verified SoftPAL assets."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[1]
PACK=ROOT/"tools"/"pack.py"
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("IA_CATSYSTEM2_PACK_ANCHOR")
    return s.replace(a,b,1)
def apply():
    s=PACK.read_text("utf8")
    s=once(s,"softpal_launcher=None):","softpal_launcher=None,catsystem2_launcher=None):")
    a='  files["softpal/SoftPAL IA.exe"]=softpal_launcher\n'
    s=once(s,a,a+''' if catsystem2_launcher is not None:
  if catsystem2_launcher.is_symlink() or not catsystem2_launcher.is_file() or not 1024<=catsystem2_launcher.stat().st_size<=32*1024*1024:
   raise ValueError("IA_CATSYSTEM2_LANZADOR_INVALIDO")
  raw=catsystem2_launcher.read_bytes()
  offset=int.from_bytes(raw[0x3c:0x40],"little")
  if raw[:2]!=b"MZ" or not 64<=offset<=len(raw)-26 or raw[offset:offset+4]!=b"PE\\0\\0" or int.from_bytes(raw[offset+4:offset+6],"little")!=0x8664:
   raise ValueError("IA_CATSYSTEM2_LANZADOR_INVALIDO")
  files["catsystem2/CatSystem2 IA.exe"]=catsystem2_launcher
''')
    a=" a.add_argument('--softpal-launcher',type=Path)"
    s=once(s,a,a+"\n a.add_argument('--catsystem2-launcher',type=Path)")
    s=once(s,"softpal_launcher=args.softpal_launcher","softpal_launcher=args.softpal_launcher,catsystem2_launcher=args.catsystem2_launcher")
    compile(s,str(PACK),"exec");PACK.write_text(s,encoding="utf8",newline="\n")
    print("IA_CATSYSTEM2_PACKAGE_APPLIED")
if __name__=="__main__":apply()
