"""Compose the independent NeXAS dispatch after all existing PC workers."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"worker"/"IATraductora.py"
    s=p.read_text("utf8")
    anchor='if __name__=="__main__":main()'
    replacement='''if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--nexas-live":
        from nexas_live import cli
        sys.exit(cli(sys.argv[2:],(NeuralOPUS,native_quality_reason)))
    elif len(sys.argv)>1 and sys.argv[1]=="--nexas-session":
        from nexas_session import cli
        sys.exit(cli(sys.argv[2:],(NeuralOPUS,native_quality_reason)))
    elif len(sys.argv)>1 and sys.argv[1]=="--nexas-adapter":
        from nexas_runtime import main as nexas_main
        nexas_main(sys.argv[2:],provider=(NeuralOPUS,native_quality_reason))
    else:
        main()'''
    if replacement in s:return
    if s.count(anchor)!=1:raise RuntimeError("IA_NEXAS_WORKER_ANCHOR")
    new=s.replace(anchor,replacement,1)
    compile(new,str(p),"exec");p.write_text(new,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
