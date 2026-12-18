from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"worker"/"IATraductora.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_REALLIVE_COMPOSE_ANCHOR")
        s=s.replace(a,b,1)
    one('if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES"):','if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES","RealLive"):')
    one('if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES"):','if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2","QLIE","MAGES","RealLive"):')
    a='    p.add_argument("--mages-selftest",action="store_true")'
    one(a,a+'\n    p.add_argument("--reallive-root",type=Path)\n    p.add_argument("--reallive-session")\n    p.add_argument("--reallive-selftest",action="store_true")')
    a='        if args.mages_selftest:'
    one(a,'''        if args.reallive_selftest:
            if any(k not in {"reallive_selftest","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_REALLIVE_ARGUMENTOS_INVALIDOS")
            from reallive_runtime import selftest as reallive_selftest
            reallive_selftest(engine,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_REALLIVE_OPUS_REAL_VERIFICADO")
            return
        if args.reallive_root is not None:
            if os.name!="nt" or not args.reallive_session or any(k not in {"reallive_root","reallive_session","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_REALLIVE_ARGUMENTOS_INVALIDOS")
            from reallive_runtime import run as run_reallive
            write_startup_code(args.diagnostic_file,"IA_REALLIVE_INICIADO")
            run_reallive(args.reallive_root,engine,args.reallive_session,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_REALLIVE_FINALIZADO")
            return
'''+a)
    a='        if (args.mages_root is not None or args.mages_selftest) and re.fullmatch(r"IA_MAGES_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)'
    one(a,a+'\n        if (args.reallive_root is not None or args.reallive_selftest) and re.fullmatch(r"IA_REALLIVE_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)')
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
