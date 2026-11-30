"""R15 QA worker; original R10 read-only diagnostic and R8 session preserved."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r10","r14"):sys.path.insert(0,str(HERE.parent/part))
sys.path.insert(0,str(HERE.parents[1]/"worker"))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--r15-pilot":
        from pilot import main
        raise SystemExit(main(sys.argv[2:]))
    if len(sys.argv)>1 and sys.argv[1]=="--r10-inspect":
        from diagnostic import main
        raise SystemExit(main(sys.argv[2:]))
    from unity_runtime import main
    raise SystemExit(main())
