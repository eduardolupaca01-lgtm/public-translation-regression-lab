"""Exact stable source inventory; three UI overlays only in disposable stage."""
import argparse,hashlib,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
OVERLAYS={"cmd/servidor/ui_windows.go","cmd/servidor/ui_renpy_windows.go","cmd/servidor/ui_theme_windows.go"}
def blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def manifest():
    d=json.loads((HERE/"stable_manifest.json").read_text(encoding="utf8"))
    if (d["commit"],d["run"],d["jobs"],len(d["files"]))!=("aafee60a4f118b98eed10d8ca53bb4297d3049fb","46362976831",56,318):
        raise ValueError("r32-stable-manifest")
    return d["files"]
def verify(source,staged=False):
    source=Path(source).resolve(strict=True);files=manifest()
    if not staged:
        raw=subprocess.check_output(["git","ls-files","-z","--",source.name],cwd=source.parent)
        tracked={v[len(source.name)+1:] for v in raw.decode("utf8").split("\0")
                 if v.startswith(source.name+"/") and not v.startswith(source.name+"/unity_r1/")}
        if tracked!=set(files):raise ValueError("r32-stable-path-drift")
    for name,sha in files.items():
        if staged and name in OVERLAYS:continue
        path=source/name
        if not path.is_file() or path.is_symlink():raise ValueError("r32-stable-file:"+name)
        raw=path.read_bytes()
        if blob(raw)!=sha and blob(raw.replace(b"\r\n",b"\n"))!=sha:
            raise ValueError("r32-stable-drift:"+name)
    return len(files)-(len(OVERLAYS) if staged else 0)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True)
    v=p.parse_args();print("UNITY_R32_STABLE_TRACKED_BLOBS",verify(v.source),flush=True)
