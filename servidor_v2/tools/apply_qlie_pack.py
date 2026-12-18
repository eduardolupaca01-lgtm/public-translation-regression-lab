from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"tools"/"pack.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_QLIE_PACK_ANCHOR")
        s=s.replace(a,b,1)
    one("catsystem2_launcher=None):","catsystem2_launcher=None,qlie_launcher=None):")
    a='  files["catsystem2/CatSystem2 IA.exe"]=catsystem2_launcher\n'
    one(a,a+''' if qlie_launcher is not None:
  if qlie_launcher.is_symlink() or not qlie_launcher.is_file() or not 1024<=qlie_launcher.stat().st_size<=32*1024*1024:
   raise ValueError("IA_QLIE_LANZADOR_INVALIDO")
  raw=qlie_launcher.read_bytes()
  offset=int.from_bytes(raw[0x3c:0x40],"little")
  if raw[:2]!=b"MZ" or not 64<=offset<=len(raw)-26 or raw[offset:offset+4]!=b"PE\\0\\0" or int.from_bytes(raw[offset+4:offset+6],"little")!=0x8664:
   raise ValueError("IA_QLIE_LANZADOR_INVALIDO")
  files["qlie/QLIE IA.exe"]=qlie_launcher
''')
    a=" a.add_argument('--catsystem2-launcher',type=Path)"
    one(a,a+"\n a.add_argument('--qlie-launcher',type=Path)")
    one("catsystem2_launcher=args.catsystem2_launcher","catsystem2_launcher=args.catsystem2_launcher,qlie_launcher=args.qlie_launcher")
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
