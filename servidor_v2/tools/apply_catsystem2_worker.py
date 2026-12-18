"""Compose Motor 12 after SoftPAL; no changes to existing dispatch behavior."""
from pathlib import Path
import symtable
ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/"worker"/"IATraductora.py"
def replace(s,a,b):
    if s.count(a)!=1:raise RuntimeError("IA_CATSYSTEM2_COMPOSE_ANCHOR")
    return s.replace(a,b,1)
def apply():
    s=WORKER.read_text("utf8")
    s=replace(s,'if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL"):',
                'if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL","CatSystem2"):')
    s=replace(s,'        if namespace in ("VisualNovel","BGI","SoftPAL"):','        if namespace in ("VisualNovel","BGI","SoftPAL","CatSystem2"):')
    s=replace(s,'    p.add_argument("--softpal-baseline",action="store_true")\n',
                '    p.add_argument("--softpal-baseline",action="store_true")\n    p.add_argument("--catsystem2-root",type=Path)\n    p.add_argument("--catsystem2-action",choices=("prepare","restore","launch","launch-fast","live","auto"))\n    p.add_argument("--catsystem2-live-session")\n    p.add_argument("--catsystem2-selftest",action="store_true")\n')
    anchor='        if args.softpal_cache_root is not None:\n'
    dispatch='''        if args.catsystem2_selftest:
            if any(k not in {"catsystem2_selftest","diagnostic_file"} and v!=p.get_default(k) for k,v in vars(args).items()):
                raise ValueError("IA_CATSYSTEM2_ARGUMENTOS_INVALIDOS")
            from catsystem2_runtime import selftest
            selftest(engine,lambda folder:NeuralOPUS(folder,pilot_threads=2),native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_CATSYSTEM2_OPUS_NATIVO_VERIFICADO")
            return
        if args.catsystem2_root is not None:
            if (os.name!="nt" or args.catsystem2_action is None or
                any(k not in {"catsystem2_root","catsystem2_action","catsystem2_live_session","diagnostic_file"} and
                    v!=p.get_default(k) for k,v in vars(args).items())):
                raise ValueError("IA_CATSYSTEM2_ARGUMENTOS_INVALIDOS")
            from catsystem2_runtime import run as run_catsystem2
            write_startup_code(args.diagnostic_file,"IA_CATSYSTEM2_INICIADO")
            run_catsystem2(args.catsystem2_root,engine,args.catsystem2_action,
                lambda folder:NeuralOPUS(folder,pilot_threads=2),
                TranslationMemory,native_quality_reason,session=args.catsystem2_live_session)
            write_startup_code(args.diagnostic_file,"IA_CATSYSTEM2_FINALIZADO")
            return
'''
    s=replace(s,anchor,dispatch+anchor)
    anchor='        if (args.softpal_prepare_root is not None or args.softpal_cache_root is not None) and re.fullmatch(r"IA_SOFTPAL_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)\n'
    s=replace(s,anchor,anchor+'        if (args.catsystem2_root is not None or args.catsystem2_selftest) and re.fullmatch(r"IA_CATSYSTEM2_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)\n')
    # A branch-local import named run would hide the shared HTTP dispatcher
    # throughout main(), including modes executed before the CatSystem2 branch.
    main_scope=next(t for t in symtable.symtable(s,str(WORKER),"exec").get_children()
                    if t.get_name()=="main")
    if not main_scope.lookup("run").is_global():
        raise RuntimeError("IA_CATSYSTEM2_SHARED_RUN_SHADOWED")
    compile(s,str(WORKER),"exec");WORKER.write_text(s,encoding="utf8",newline="\n")
    print("IA_CATSYSTEM2_WORKER_APPLIED")
if __name__=="__main__":apply()
