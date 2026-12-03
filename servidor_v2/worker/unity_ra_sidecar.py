"""Choose one ordinary translator data directory; never rename or delete it."""
from pathlib import Path
CURRENT="IA Traductora"
LEGACY="UnityRA"

def select_sidecar(root,physical):
    root=Path(root)
    found=[]
    try:
        for child in root.iterdir():
            if child.name.casefold() not in (CURRENT.casefold(),LEGACY.casefold()):
                continue
            if child.name not in (CURRENT,LEGACY) or not physical(child,True):
                raise ValueError("IA_UNITY_RA_INSTALLATION_SIDECAR_PATH")
            found.append(child)
    except OSError:
        raise ValueError("IA_UNITY_RA_INSTALLATION_SIDECAR_PATH") from None
    if len(found)!=1:
        raise ValueError("IA_UNITY_RA_INSTALLATION_SIDECAR_AMBIGUOUS" if found else "IA_UNITY_RA_INSTALLATION_SIDECAR_PATH")
    return found[0]
