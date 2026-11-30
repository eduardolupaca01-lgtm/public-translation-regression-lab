"""R22 worker preserves R15/R10 and R8 commands."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r10","r14","r15","r16","r18","r19_catalog","r20","r21"):sys.path.insert(0,str(HERE.parent/part))
sys.path.insert(0,str(HERE.parents[1]/"worker"))
if __name__=="__main__":
    if len(sys.argv)>1:
        if sys.argv[1]=="--r22-pilot":
            from integrated import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1]=="--r20-pilot":
            from unified import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1]=="--r18-pilot":
            from combined import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1]=="--r15-pilot":
            from pilot import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1]=="--r10-inspect":
            from diagnostic import main
            raise SystemExit(main(sys.argv[2:]))
    from unity_runtime import main
    raise SystemExit(main())
