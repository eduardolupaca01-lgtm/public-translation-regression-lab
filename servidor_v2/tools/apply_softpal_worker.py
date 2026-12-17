"""Compose the SoftPAL batch mode after the existing ten-engine worker layers.

The assembler asserts exact anchors rather than replacing or duplicating the
original OPUS worker and storage. Safe to execute only once in a clean build.
"""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/"worker"/"IATraductora.py"

def once(src,old,new,code):
    if src.count(old)!=1:
        raise RuntimeError(code)
    return src.replace(old,new,1)

def apply():
    s=WORKER.read_text("utf-8")
    s=once(s,
        '        if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI"):',
        '        if namespace not in ("Rpg","SiglusBeta","VisualNovel","BGI","SoftPAL"):',
        "IA_SOFTPAL_MEMORY_ANCHOR_INVALID")
    s=once(s,
        '        if namespace in ("VisualNovel","BGI"):',
        '        if namespace in ("VisualNovel","BGI","SoftPAL"):',
        "IA_SOFTPAL_CACHE_ANCHOR_INVALID")
    s=once(s,
        '    p.add_argument("--bgi-root",type=Path)\n',
        '    p.add_argument("--bgi-root",type=Path)\n    p.add_argument("--softpal-prepare-root",type=Path)\n    p.add_argument("--softpal-game-pid",type=int,default=0)\n    p.add_argument("--softpal-mutex")\n    p.add_argument("--softpal-cache-root",type=Path)\n    p.add_argument("--softpal-prime",action="store_true")\n    p.add_argument("--softpal-live",action="store_true")\n    p.add_argument("--softpal-baseline",action="store_true")\n',
        "IA_SOFTPAL_PARSER_ANCHOR_INVALID")
    anchor='        if args.siglus_live_restore:\n'
    injection='''        if args.softpal_prepare_root is not None:
            if (os.name!="nt" or args.parent_pid!=0 or ((not args.softpal_prime) and args.softpal_game_pid<=0) or
                (args.softpal_prime and (args.softpal_game_pid!=0 or args.softpal_live)) or
                args.softpal_mutex is None or
                any(k not in {"softpal_prepare_root","diagnostic_file","softpal_game_pid","softpal_mutex","softpal_prime","softpal_live"} and
                    v!=p.get_default(k) for k,v in vars(args).items())):
                raise ValueError("IA_SOFTPAL_ARGUMENTOS_INVALIDOS")
            from softpal_batch import run_prepare, run_live
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_PREPARANDO_OPUS")
            import hashlib
            expected="Local\\IA_SOFTPAL_GAME_"+hashlib.sha256(
                str(args.softpal_prepare_root.resolve(strict=True)).lower().encode("utf8")
            ).hexdigest()[:24]
            if args.softpal_mutex!=expected:
                raise ValueError("IA_SOFTPAL_MUTEX_NO_VERIFICADO")
            if args.softpal_live:
                write_startup_code(args.diagnostic_file,"IA_SOFTPAL_LIVE_LISTO")
                run_live(args.softpal_prepare_root,engine,
                         lambda folder:NeuralOPUS(folder,pilot_threads=2),
                         TranslationMemory,native_quality_reason,
                         game_pid=args.softpal_game_pid,mutex_name=args.softpal_mutex,
                         checkpoint=lambda code:write_startup_code(args.diagnostic_file,code))
                write_startup_code(args.diagnostic_file,"IA_SOFTPAL_SESION_FINALIZADA")
                return
            run_prepare(args.softpal_prepare_root,engine,
                        lambda folder:NeuralOPUS(folder,pilot_threads=2),
                        TranslationMemory,native_quality_reason,
                        game_pid=args.softpal_game_pid,mutex_name=args.softpal_mutex,
                        prime=args.softpal_prime)
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_PRIMER_LOTE_LISTO" if args.softpal_prime else "IA_SOFTPAL_SESION_FINALIZADA")
            return
'''
    cache_dispatch='''        if args.softpal_cache_root is not None:
            allowed={"softpal_cache_root","diagnostic_file","softpal_baseline"}
            if (os.name!="nt" or args.parent_pid!=0 or
                any(k not in allowed and v!=p.get_default(k)
                    for k,v in vars(args).items())):
                raise ValueError("IA_SOFTPAL_CACHE_ARGUMENTOS_INVALIDOS")
            from softpal_cache_runtime import apply_cache
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_CACHE_VALIDANDO")
            applied=apply_cache(args.softpal_cache_root,engine,baseline=args.softpal_baseline)
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_CACHE_LISTO")
            return
'''
    s=once(s,anchor,cache_dispatch+injection+anchor,"IA_SOFTPAL_DISPATCH_ANCHOR_INVALID")
    exception_anchor='        if args.bgi_root is not None and re.fullmatch(r"IA_BGI_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)\n'
    s=once(s,exception_anchor,
        exception_anchor+'        if (args.softpal_prepare_root is not None or args.softpal_cache_root is not None) and re.fullmatch(r"IA_SOFTPAL_[A-Z0-9_]{1,64}",str(exc)): code=str(exc)\n',
        "IA_SOFTPAL_ERROR_CODE_ANCHOR")
    s=once(s,
      '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore:',
      '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore or args.softpal_prepare_root is not None or args.softpal_cache_root is not None:',
      "IA_SOFTPAL_ERRORS_ANCHOR_INVALID")
    compile(s,str(WORKER),"exec")
    WORKER.write_text(s,encoding="utf-8",newline="\n")
    print("IA_SOFTPAL_WORKER_BATCH_APPLIED")

if __name__=="__main__":apply()
