"""Single new R10 Unity worker entry. Diagnostic and existing R8 runtime.
No standalone install command and no override of the native release hold.
"""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for directory in ("r8","r5","r2"):
    sys.path.insert(0,str(HERE.parent/directory))
sys.path.insert(0,str(HERE.parents[1]/"worker"))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--r10-inspect":
        from diagnostic import main
        raise SystemExit(main(sys.argv[2:]))
    from unity_runtime import main
    raise SystemExit(main())
