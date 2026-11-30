"""Data-only acquisition for the next genuine gameplay QA, not a product dependency.
Source: publisher's recommended public DaggerfallGameFiles link.
The external archive has no independently published SHA256; measure, do not
represent the measured digest as publisher authentication. Never run its files.
"""
import argparse,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import relative_parts,digest,ordinary
DRIVE_ID="0B0i8ZocaUWLGWHc1WlF3dHNUNTQ"
MAX_ARCHIVE=500*1024*1024
MAX_DATA=850*1024*1024
BASE_REQUIRED={"ARCH3D.BSA","BLOCKS.BSA","MAPS.BSA","WOODS.WLD","TEXTURE.000","DAGGER.SND"}
# Native DFU 1.1.1 reads SPELLS.STD in EntityEffectBroker.Start and these
# exact HUD assets in HUDLarge.LoadAssets (publisher source, v1.1.1-cve-2025).
STARTUP_REQUIRED={"SPELLS.STD","MAIN00I0.IMG","MAIN01I0.IMG","MCOL00I0.CIF","CMPA00I0.BSS"}
REQUIRED=BASE_REQUIRED|STARTUP_REQUIRED
DATA_EXT=re.compile(r"\.(?:bsa|wld|snd|vid|cif|img|bss|rci|cfa|gfx|std|fli|flc|pal|col|dat|txt|bin|rsc|set|fnt|raw|mus|mid|inf|cfg|lst|map|\d{3})\Z",re.I)
def acquire(path):
    if path.exists() or path.is_symlink():raise ValueError("existing-download")
    # Hosted Linux runner only; apply a hard cap to downloaded file bytes.
    if sys.platform!="linux":raise RuntimeError("CI download requires isolated Linux")
    import resource
    script="import gdown,sys; p=gdown.download(id=sys.argv[1],output=sys.argv[2],quiet=True,use_cookies=False);sys.exit(0 if p else 2)"
    def limit():resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_ARCHIVE,MAX_ARCHIVE))
    result=subprocess.run([sys.executable,"-c",script,DRIVE_ID,str(path)],timeout=180,check=False,preexec_fn=limit)
    if result.returncode!=0 or not ordinary(path) or not 0<path.stat().st_size<=MAX_ARCHIVE:
        raise RuntimeError("UNITY_R21_PUBLIC_DATA_UNAVAILABLE")
def extract(path,dest):
    if not ordinary(path) or not 0<path.stat().st_size<=MAX_ARCHIVE or dest.exists() or dest.is_symlink():
        raise ValueError("data-input")
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>20000:raise ValueError("archive-inventory")
        selected={};prefixes=set()
        for i in z.infolist():
            if i.is_dir():continue
            parts=relative_parts(i.filename)
            positions=[j for j,x in enumerate(parts) if x.casefold()=="arena2"]
            if not positions:continue
            if len(positions)!=1:raise ValueError("arena2-ambiguous")
            idx=positions[0]
            if stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("unsafe-data-file")
            # The actual public archive also contains auxiliary subfolders.
            # The flat classic ARENA2 assets are the only allowed extraction.
            # All paths have already passed traversal validation.
            if len(parts)!=idx+2 or parts[0].casefold()=="__macosx":continue
            leaf=parts[-1]
            if not DATA_EXT.search(leaf):continue
            prefixes.add("/".join(parts[:idx+1]).casefold())
            key=leaf.upper()
            if key in selected:raise ValueError("duplicate-data-file")
            selected[key]=i
        if len(prefixes)!=1:raise ValueError("arena2-root-count")
        missing=REQUIRED-set(selected)
        if missing:raise ValueError("required-game-data-missing:"+",".join(sorted(missing)))
        if sum(i.file_size for i in selected.values())>MAX_DATA:raise ValueError("data-size")
        if sum(bool(re.fullmatch(r"TEXTURE\.\d{3}",name)) for name in selected)<100:
            raise ValueError("texture-inventory")
        if not any(name.endswith(".VID") for name in selected):raise ValueError("video-inventory")
        dest.mkdir();arena=dest/"ARENA2";arena.mkdir()
        try:
            for name,i in selected.items():
                target=arena/name
                with z.open(i) as src,target.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
                if target.stat().st_size!=i.file_size:raise ValueError("data-entry-size")
            if any((arena/name).stat().st_size==0 for name in REQUIRED):raise ValueError("empty-required-data")
        except BaseException:
            shutil.rmtree(dest);raise
    return {"data_files":len(selected),"bytes":sum(i.file_size for i in selected.values()),
        "startup_assets_verified":sorted(STARTUP_REQUIRED),
        "archive_sha256":digest(path),"publisher_sha256_available":False,"archive_source":"publisher-recommended-public-link",
        "executables_extracted":False,"native_gameplay_certified":False}
def main():
    a=argparse.ArgumentParser();a.add_argument("--archive",type=Path);v=a.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r21-classic-data-") as d:
        root=Path(d);archive=v.archive or root/"classic.zip"
        if v.archive is None:acquire(archive)
        report=extract(archive,root/"game-data")
        print("UNITY_R21_DATA_INVENTORY_PASS "+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
