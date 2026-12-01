"""R8: immutable, verified sidecar install; original game files never written."""
import argparse,contextlib,hashlib,json,os,shutil,stat,sys,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
from player import ordinary,inside,root_dir,relative_parts,digest,read_json,pe,verify_owner,SHA
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
from opus_source import REQUIRED

RUNTIME="UnityRuntime.exe"
FILES=frozenset(REQUIRED|{RUNTIME})
MANIFEST="manifest.json"
RECEIPT="installed.json"
SCHEMA="ia-unity-runtime-package-v1"
MAX_TOTAL=900*1024*1024
def canonical(data):return (json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode("utf8")
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def checked_hash(value):
    if not isinstance(value,str) or not SHA.fullmatch(value):raise ValueError("invalid-sha")
    return value
def sidecar(game,create=False):
    p=root_dir(game)
    for name in ("IA Traductora",".local","Unity"):
        p=p/name
        if create and not p.exists() and not p.is_symlink():
            try:p.mkdir()
            except FileExistsError:pass
        if not ordinary(p,True):raise ValueError("unsafe-sidecar")
    return p
@contextlib.contextmanager
def operation_lock(side):
    """OS-owned advisory lock. It releases automatically if the worker dies."""
    file=side/"r8-operation.lock"
    if file.exists() or file.is_symlink():
        if not ordinary(file):raise ValueError("unsafe-lock")
    flags=os.O_RDWR|os.O_CREAT|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)
    fd=os.open(file,flags,0o600);stream=os.fdopen(fd,"r+b",buffering=0);locked=False
    try:
        if not ordinary(file) or not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError("unsafe-lock")
        if os.name=="nt":
            import msvcrt
            if os.fstat(fd).st_size==0:stream.write(b"\0")
            stream.seek(0)
            try:msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError("UNITY_SESSION_OR_OPERATION_ACTIVE") from None
        else:
            import fcntl
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:raise RuntimeError("UNITY_SESSION_OR_OPERATION_ACTIVE") from None
        locked=True;yield
    finally:
        try:
            if locked:
                if os.name=="nt":
                    stream.seek(0);msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
                else:fcntl.flock(fd,fcntl.LOCK_UN)
        finally:stream.close()
def manifest_data(data):
    if not isinstance(data,dict) or set(data)!={"schema","files"} or data["schema"]!=SCHEMA or not isinstance(data["files"],dict) or set(data["files"])!=FILES:raise ValueError("runtime-manifest")
    total=0
    for name,entry in data["files"].items():
        if not isinstance(entry,dict) or set(entry)!={"sha256","size"} or type(entry["size"]) is not int or not 0<entry["size"]<=600*1024*1024:raise ValueError("runtime-entry")
        checked_hash(entry["sha256"]);total+=entry["size"]
    if total>MAX_TOTAL:raise ValueError("runtime-size")
    return data["files"]
def model_identity(engine):
    """Persistent cache identity excludes changes to the frozen launcher bytes."""
    files=manifest_data(read_json(inside(engine,MANIFEST)))
    return sha_bytes(canonical({"policy":"unity-r8-structured-v1","models":{name:files[name] for name in sorted(REQUIRED)}}))
def build_package(worker,engine,output):
    worker=Path(worker);engine=root_dir(engine);output=Path(output)
    if not ordinary(worker) or pe(worker)!="x64":raise ValueError("runtime-x64-required")
    if output.exists() or output.is_symlink():raise ValueError("output-exists")
    sources={RUNTIME:worker}
    sources.update({name:inside(engine,name) for name in REQUIRED})
    data={"schema":SCHEMA,"files":{n:{"sha256":digest(f),"size":f.stat().st_size} for n,f in sources.items()}}
    manifest_data(data);raw=canonical(data)
    try:
        with output.open("xb") as f,zipfile.ZipFile(f,"w",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            for name,source in sorted(sources.items()):z.write(source,name)
            z.writestr(MANIFEST,raw)
    except BaseException:
        # Do not remove an unrelated path if exclusive creation failed.
        raise
    return {"package_sha256":digest(output),"manifest_sha256":sha_bytes(raw)}
def _inventory(folder):
    seen=set();dirs=set()
    allowed_dirs={str(PurePosixPath(name).parent).casefold() for name in FILES}
    allowed_dirs.discard(".")
    allowed_dirs|={str(parent).casefold() for name in tuple(allowed_dirs) for parent in PurePosixPath(name).parents if str(parent)!="."}
    for p in folder.rglob("*"):
        name=p.relative_to(folder).as_posix().casefold()
        if ordinary(p,True):
            if name not in allowed_dirs or name in dirs:raise ValueError("unexpected-directory")
            dirs.add(name);continue
        if not ordinary(p):raise ValueError("unexpected-link-or-type")
        if name in seen:raise ValueError("case-alias")
        seen.add(name)
    return seen
def _verify_tree(folder,manifest_sha,approval_sha,package_sha=None):
    if not ordinary(folder,True):raise ValueError("runtime-path")
    m=inside(folder,MANIFEST);receipt=inside(folder,RECEIPT)
    if digest(m)!=checked_hash(manifest_sha):raise ValueError("installed-manifest-sha")
    files=manifest_data(read_json(m));r=read_json(receipt)
    if not isinstance(r,dict) or set(r)!={"schema","manifest_sha256","approval_sha256","package_sha256"} or r["schema"]!="ia-unity-install-v1" or r["manifest_sha256"]!=manifest_sha or r["approval_sha256"]!=checked_hash(approval_sha):raise ValueError("installed-receipt")
    checked_hash(r["package_sha256"])
    if package_sha is not None and r["package_sha256"]!=checked_hash(package_sha):raise ValueError("installed-package-sha")
    if _inventory(folder)!={n.casefold() for n in FILES|{MANIFEST,RECEIPT}}:raise ValueError("runtime-extra-or-missing")
    for name,expected in files.items():
        f=inside(folder,name)
        if f.stat().st_size!=expected["size"] or digest(f)!=expected["sha256"]:raise ValueError("runtime-file-sha")
    return r
def verify_installed(exe,approval_sha,manifest_sha):
    exe=Path(exe).absolute()
    info,approval=verify_owner(exe,exe.parent/"unity-translation-owner.json",approval_sha)
    side=sidecar(exe.parent)
    return side/"r8-runtime",_verify_tree(side/"r8-runtime",manifest_sha,approval_sha)
def install(exe,package,package_sha,manifest_sha,approval_sha):
    exe=Path(exe).absolute();package=Path(package).absolute()
    verify_owner(exe,exe.parent/"unity-translation-owner.json",approval_sha)
    if not ordinary(package) or package.stat().st_size>MAX_TOTAL+2*1024*1024 or digest(package)!=checked_hash(package_sha):raise ValueError("package-sha")
    checked_hash(manifest_sha)
    side=sidecar(exe.parent,True)
    with operation_lock(side):
        dest=side/"r8-runtime"
        if dest.exists() or dest.is_symlink():
            _verify_tree(dest,manifest_sha,approval_sha,package_sha);return "already-installed"
        with tempfile.TemporaryDirectory(prefix=".r8-stage-",dir=side) as temp,zipfile.ZipFile(package) as z:
            stage=Path(temp)/"payload";stage.mkdir()
            infos=z.infolist();names=[i.filename for i in infos]
            if set(names)!=FILES|{MANIFEST} or len(names)!=len(set(n.casefold() for n in names)):raise ValueError("package-inventory")
            for i in infos:
                if i.is_dir() or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("package-entry-type")
                relative_parts(i.filename)
            mi=z.getinfo(MANIFEST)
            if not 0<mi.file_size<=256*1024:raise ValueError("manifest-size")
            raw=z.read(mi)
            if sha_bytes(raw)!=manifest_sha:raise ValueError("manifest-sha")
            (stage/MANIFEST).write_bytes(raw)
            files=manifest_data(read_json(stage/MANIFEST))
            for name,expected in sorted(files.items()):
                info=z.getinfo(name)
                if info.file_size!=expected["size"]:raise ValueError("entry-size")
                out=stage.joinpath(*relative_parts(name));out.parent.mkdir(parents=True,exist_ok=True)
                h=hashlib.sha256()
                with z.open(info) as source,out.open("xb") as target:
                    for block in iter(lambda:source.read(1024*1024),b""):h.update(block);target.write(block)
                    target.flush();os.fsync(target.fileno())
                if h.hexdigest()!=expected["sha256"]:raise ValueError("entry-sha")
            if pe(stage/RUNTIME)!="x64":raise ValueError("runtime-pe")
            (stage/RECEIPT).write_bytes(canonical({"schema":"ia-unity-install-v1","manifest_sha256":manifest_sha,"approval_sha256":approval_sha,"package_sha256":package_sha}))
            _verify_tree(stage,manifest_sha,approval_sha,package_sha)
            if dest.exists() or dest.is_symlink():raise ValueError("destination-race")
            stage.rename(dest) # final publication; no original files replaced
        return "installed"
# Bounded retry for transient Windows directory locks after the owned
# worker has stopped. No permission changes, process termination, deletion,
# copy fallback or overwrite of an existing destination.
_RUNTIME_MOVE_DELAYS=(.25,.5,1.0,2.0,3.0,4.0,5.0)

def _move_verified(source,target,manifest_sha,approval_sha,package_sha,before_move=None):
    """Caller holds the same sidecar operation lock throughout.
    Revalidate the complete original package and the destination before
    every attempt. A failed move is never treated as a successful restore.
    """
    if source.parent!=target.parent or source==target:
        raise ValueError("runtime-move-scope")
    for attempt in range(len(_RUNTIME_MOVE_DELAYS)+1):
        if os.path.lexists(target):raise ValueError("runtime-move-destination-exists")
        _verify_tree(source,manifest_sha,approval_sha,package_sha)
        if before_move is not None:before_move()
        if os.path.lexists(target):raise ValueError("runtime-move-destination-exists")
        try:source.rename(target)
        except OSError as error:
            # Windows may report ACCESS_DENIED rather than SHARING_VIOLATION
            # when a scanner or another reader still holds the directory.
            # Neither code proves the identity of the locking process.
            code=getattr(error,"winerror",None)
            if code not in (5,32,33):raise
            if attempt==len(_RUNTIME_MOVE_DELAYS):
                raise RuntimeError("UNITY_RUNTIME_MOVE_BUSY") from None
            print("UNITY_RUNTIME_MOVE_RETRY winerror=%d attempt=%d"%(code,attempt+1),
                  file=sys.stderr,flush=True)
            time.sleep(_RUNTIME_MOVE_DELAYS[attempt])
            continue
        if os.path.lexists(source):raise RuntimeError("UNITY_RUNTIME_MOVE_POSTCONDITION")
        _verify_tree(target,manifest_sha,approval_sha,package_sha)
        return
    raise RuntimeError("UNITY_RUNTIME_MOVE_BUSY")

def restore(game,manifest_sha,approval_sha,*,before_move=None):
    """Deactivate atomically; retain exact verified package and independent memory.
    Retired package is retained to support recovery; no recursive deletion.
    """
    side=sidecar(game)
    with operation_lock(side):
        dest=side/"r8-runtime"
        if not os.path.lexists(dest):return "not-installed"
        receipt=_verify_tree(dest,manifest_sha,approval_sha)
        package_sha=receipt["package_sha256"]
        retired=side/("r8-retired-"+package_sha)
        if os.path.lexists(retired):raise ValueError("retired-collision")
        _move_verified(dest,retired,manifest_sha,approval_sha,package_sha,before_move)
        return "restored"

def reactivate(exe,manifest_sha,approval_sha,package_sha,*,before_move=None):
    exe=Path(exe).absolute();verify_owner(exe,exe.parent/"unity-translation-owner.json",approval_sha)
    side=sidecar(exe.parent)
    with operation_lock(side):
        dest=side/"r8-runtime";retired=side/("r8-retired-"+checked_hash(package_sha))
        if os.path.lexists(dest):raise ValueError("runtime-exists")
        _move_verified(retired,dest,manifest_sha,approval_sha,package_sha,before_move)
        return "reactivated"

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    i=sub.add_parser("build");i.add_argument("--worker",required=True,type=Path);i.add_argument("--engine",required=True,type=Path);i.add_argument("--output",required=True,type=Path)
    for verb in ("install","restore","reactivate"):
        s=sub.add_parser(verb);s.add_argument("--exe",required=True,type=Path);s.add_argument("--manifest-sha",required=True);s.add_argument("--approval-sha",required=True)
        if verb in ("install","reactivate"):s.add_argument("--package-sha",required=True)
        if verb=="install":s.add_argument("--package",required=True,type=Path)
    args=p.parse_args()
    if args.action=="build":result=build_package(args.worker,args.engine,args.output)
    elif args.action=="install":result=install(args.exe,args.package,args.package_sha,args.manifest_sha,args.approval_sha)
    elif args.action=="restore":result=restore(args.exe.parent,args.manifest_sha,args.approval_sha)
    else:result=reactivate(args.exe,args.manifest_sha,args.approval_sha,args.package_sha)
    print(json.dumps(result))
