from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"worker"/"IATraductora.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_MAGES_COMPOSE_ANCHOR")
        s=s.replace(a,b,1)
    one('if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2","QLIE"):','if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES"):')
    one('if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2","QLIE"):','if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES"):')
    a='    p.add_argument("--qlie-selftest",action="store_true")'
    one(a,a+'\n    p.add_argument("--mages-root",type=Path)\n    p.add_argument("--mages-session")\n    p.add_argument("--mages-selftest",action="store_true")')
    a='        if args.qlie_selftest:'
    one(a,'''        if args.mages_selftest:
            if any(k not in {"mages_selftest","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_MAGES_ARGUMENTOS_INVALIDOS")
            from mages_runtime import selftest as mages_selftest
            mages_selftest(engine,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_MAGES_OPUS_REAL_VERIFICADO")
            return
        if args.mages_root is not None:
            if os.name!="nt" or not args.mages_session or any(k not in {"mages_root","mages_session","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_MAGES_ARGUMENTOS_INVALIDOS")
            from mages_runtime import run as run_mages
            write_startup_code(args.diagnostic_file,"IA_MAGES_INICIADO")
            run_mages(args.mages_root,engine,args.mages_session,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_MAGES_FINALIZADO")
            return
'''+a)
    a='        if (args.qlie_root is not None or args.qlie_selftest) and re.fullmatch(r"IA_QLIE_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)'
    one(a,a+'\n        if (args.mages_root is not None or args.mages_selftest) and re.fullmatch(r"IA_MAGES_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)')
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
