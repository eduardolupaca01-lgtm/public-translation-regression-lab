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
        '    p.add_argument("--bgi-root",type=Path)\n    p.add_argument("--softpal-prepare-root",type=Path)\n',
        "IA_SOFTPAL_PARSER_ANCHOR_INVALID")
    anchor='        engine=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent\n'
    injection='''        if args.softpal_prepare_root is not None:
            if (os.name!="nt" or args.parent_pid!=0 or
                any(k not in {"softpal_prepare_root","diagnostic_file"} and
                    v!=p.get_default(k) for k,v in vars(args).items())):
                raise ValueError("IA_SOFTPAL_ARGUMENTOS_INVALIDOS")
            from softpal_batch import run_prepare
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_PREPARANDO_OPUS")
            run_prepare(args.softpal_prepare_root,engine,
                        NeuralOPUS,TranslationMemory,native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_SOFTPAL_PREPARACION_LISTA")
            return
'''
    s=once(s,anchor,anchor+injection,"IA_SOFTPAL_DISPATCH_ANCHOR_INVALID")
    s=once(s,
      '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore:',
      '        if args.siglus_batch or args.siglus_live or args.siglus_live_restore or args.softpal_prepare_root is not None:',
      "IA_SOFTPAL_ERRORS_ANCHOR_INVALID")
    compile(s,str(WORKER),"exec")
    WORKER.write_text(s,encoding="utf-8",newline="\n")
    print("IA_SOFTPAL_WORKER_BATCH_APPLIED")

if __name__=="__main__":apply()
