from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"tools"/"pack.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_REALLIVE_PACK_ANCHOR")
        s=s.replace(a,b,1)
    one("mages_launcher=None):","mages_launcher=None,reallive_launcher=None):")
    a='  files["mages/MAGES IA.exe"]=mages_launcher\n'
    one(a,a+''' if reallive_launcher is not None:
  if reallive_launcher.is_symlink() or not reallive_launcher.is_file() or not 1024<=reallive_launcher.stat().st_size<=32*1024*1024:
   raise ValueError("IA_REALLIVE_LANZADOR_INVALIDO")
  raw=reallive_launcher.read_bytes()
  offset=int.from_bytes(raw[0x3c:0x40],"little")
  if raw[:2]!=b"MZ" or not 64<=offset<=len(raw)-26 or raw[offset:offset+4]!=b"PE\\0\\0" or int.from_bytes(raw[offset+4:offset+6],"little")!=0x8664:
   raise ValueError("IA_REALLIVE_LANZADOR_INVALIDO")
  files["reallive/REALLIVE IA.exe"]=reallive_launcher
''')
    a=" a.add_argument('--mages-launcher',type=Path)"
    one(a,a+"\n a.add_argument('--reallive-launcher',type=Path)")
    one("mages_launcher=args.mages_launcher","mages_launcher=args.mages_launcher,reallive_launcher=args.reallive_launcher")
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
