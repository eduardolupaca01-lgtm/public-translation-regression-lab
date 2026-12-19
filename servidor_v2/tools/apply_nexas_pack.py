from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"tools"/"pack.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_NEXAS_PACK_ANCHOR")
        s=s.replace(a,b,1)
    one("reallive_launcher=None):","reallive_launcher=None,nexas_launcher=None):")
    a='  files["reallive/REALLIVE IA.exe"]=reallive_launcher\n'
    one(a,a+''' if nexas_launcher is not None:
  if nexas_launcher.is_symlink() or not nexas_launcher.is_file() or not 1024<=nexas_launcher.stat().st_size<=32*1024*1024:
   raise ValueError("IA_NEXAS_LANZADOR_INVALIDO")
  raw=nexas_launcher.read_bytes()
  offset=int.from_bytes(raw[0x3c:0x40],"little")
  if raw[:2]!=b"MZ" or not 64<=offset<=len(raw)-26 or raw[offset:offset+4]!=b"PE\\0\\0" or int.from_bytes(raw[offset+4:offset+6],"little")!=0x8664:
   raise ValueError("IA_NEXAS_LANZADOR_INVALIDO")
  files["nexas/NeXAS IA.exe"]=nexas_launcher
''')
    a=" a.add_argument('--reallive-launcher',type=Path)"
    one(a,a+"\n a.add_argument('--nexas-launcher',type=Path)")
    one("reallive_launcher=args.reallive_launcher","reallive_launcher=args.reallive_launcher,nexas_launcher=args.nexas_launcher")
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
