from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def apply():
    p=ROOT/"worker"/"IATraductora.py"
    s=p.read_text("utf8")
    def one(a,b):
        nonlocal s
        if s.count(a)!=1:raise RuntimeError("IA_QLIE_COMPOSE_ANCHOR")
        s=s.replace(a,b,1)
    one('if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2"):','if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2","QLIE"):')
    one('if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2"):','if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2","QLIE"):')
    one('    p.add_argument("--catsystem2-selftest",action="store_true")','    p.add_argument("--catsystem2-selftest",action="store_true")\n    p.add_argument("--qlie-root",type=Path)\n    p.add_argument("--qlie-session")\n    p.add_argument("--qlie-selftest",action="store_true")')
    anchor='        if args.catsystem2_selftest:'
    one(anchor,'''        if args.qlie_selftest:
            if any(k not in {"qlie_selftest","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_QLIE_ARGUMENTOS_INVALIDOS")
            from qlie_runtime import selftest as qlie_selftest
            qlie_selftest(engine,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_QLIE_OPUS_REAL_VERIFICADO")
            return
        if args.qlie_root is not None:
            if os.name!="nt" or not args.qlie_session or any(k not in {"qlie_root","qlie_session","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_QLIE_ARGUMENTOS_INVALIDOS")
            from qlie_runtime import run as run_qlie
            write_startup_code(args.diagnostic_file,"IA_QLIE_INICIADO")
            run_qlie(args.qlie_root,engine,args.qlie_session,lambda folder:NeuralOPUS(folder,pilot_threads=2),TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_QLIE_FINALIZADO")
            return
'''+anchor)
    anchor='        if (args.catsystem2_root is not None or args.catsystem2_selftest) and re.fullmatch(r"IA_CATSYSTEM2_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)'
    one(anchor,anchor+'\n        if (args.qlie_root is not None or args.qlie_selftest) and re.fullmatch(r"IA_QLIE_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)')
    compile(s,str(p),"exec");p.write_text(s,encoding="utf8",newline="\n")
if __name__=="__main__":apply()
