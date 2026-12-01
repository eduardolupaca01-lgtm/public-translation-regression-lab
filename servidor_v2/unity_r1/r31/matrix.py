"""R31 real publisher matrix: detection, native references, typed scene data.

All 64 archives are pinned by the previous R19/R23 manifests. Nothing is
installed in a publisher game and no executable runs in this read-only lane.
Scene names are internal fixture structure, NOT translatable player text.
"""
import argparse,hashlib,json,re,shutil,stat,struct,sys,tempfile,zipfile
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
for part in ("r8","r19","r23","r25","r27"):
    sys.path.insert(0,str(HERE.parent/part))
import real_matrix as r19
import remaining_matrix as r23
import api_matrix as api
from player import ordinary,digest,relative_parts
from registry_v1 import legacy_typetrees

SCHEMA="unity-r31-matrix-shard-v1"
R30_RUN="46541930993"
R30_COMMIT="f7127c2fc4c413c04701e613de6f23c21402f540"
SCENE_SOURCE={
    "publisher":"LiveSplit/auto-splitting-test-fixtures",
    "boot_scene_blob":"3c84a2ba26c875a3973473c7e8dc293a8660e6db",
    "fixture_spec_blob":"5d3115e0be72593e353dedf9cafb2003348170d3",
    "source_is_reference_not_reproducible_build_proof":True,
}
EXPECTED={"Foo","Bar","Baz","Qux","Hidden","Quux","Corge","Fixture","SecondRoot"}
SCENE_FILES={"level0","level1","mainData","globalgamemanagers","data.unity3d"}
MAX_SCENES=128*1024*1024
CORE=["r5/Flow.cs","r5/AtomicFrame.cs","r5/FullTextLayout.cs",
      "r9/TextContract.cs","r12/DynamicText.cs","r30/FirstAppearance.cs"]
BRIDGE=[HERE/"OwnerFirstAppearanceHost.cs",HERE/"LegacySlots.cs"]
BOOT_KEYS=(
    ("5.0.0f4","win-x86-mono-legacy"),
    ("5.6.2f1","win-x64-mono-legacy"),
    ("2017.1.0f1","win-x64-mono-bdwgc"),
    ("2018.1.0f1","win-x86-il2cpp-release"),
    ("2019.1.0f1","win-x64-il2cpp-release"),
    ("2020.2.0f1","win-x64-il2cpp-release"),
    ("2021.2.0f1","win-x64-mono-bdwgc"),
    ("2022.2.0f1","win-x64-il2cpp-release"),
    ("2023.2.0f1","win-x64-mono-bdwgc"),
    ("6000.0.59f2","win-x86-mono-bdwgc"),
    ("6000.5.0f1","win-x64-il2cpp-master"),
    ("6000.6.0f1","win-x64-il2cpp-release"),
)

def identity(row):
    return row["version"],row["variant"]

def matrix():
    rows=r19.load_manifest()+r23.load()
    if (len(rows)!=64 or len({identity(x) for x in rows})!=64
        or len({x["version"] for x in rows})!=28
        or Counter(x["backend"] for x in rows)!={"mono":36,"il2cpp":28}
        or not set(BOOT_KEYS).issubset({identity(x) for x in rows})):
        raise ValueError("r31-manifest-inventory")
    return rows

def pinned(archive,row):
    if not ordinary(archive) or archive.stat().st_size!=row["size"] or digest(archive)!=row["sha256"]:
        raise ValueError("r31-archive-pin")

def zip_index(z):
    if not 1<=len(z.infolist())<=20000:
        raise ValueError("r31-zip-count")
    seen=set();files={}
    for entry in z.infolist():
        name=entry.filename.rstrip("/")
        relative_parts(name)
        if name.casefold() in seen or stat.S_ISLNK(entry.external_attr>>16) or entry.flag_bits&1:
            raise ValueError("r31-zip-entry")
        seen.add(name.casefold())
        if not entry.is_dir():
            files[name]=entry
    return files

LEGACY_SCENE_VERSION="5.0.0f4"

def legacy_serialized_head(header,size,version):
    """Recognize a genuine direct-data SerializedFile by its bounded header.

    5.0 uses old (9..21) serialized layouts; reject unrelated binary, invalid
    lengths, absent exact revision, or a later-format file. File selection is
    not scene acceptance: both named roots must still be parsed and verified.
    """
    if len(header)<21:return False
    meta,reported,fmt,offset=struct.unpack_from(">IIII",header)
    if not (9<=fmt<=21 and reported==size and 0<meta<=size-20
            and 20<offset<=size and header[16] in (0,1)):
        return False
    end=header.find(b"\0",20)
    return end>20 and header[20:end]==version.encode("ascii")

def scene_entries(files,exe,version=None,legacy_header=None):
    data=exe[:-4]+"_Data"
    matches={};direct={}
    standard={v.casefold() for v in SCENE_FILES}
    for name,entry in files.items():
        parts=name.split("/")
        if len(parts)<2 or parts[-2].casefold()!=data.casefold():
            continue
        leaf=parts[-1].casefold()
        if leaf in direct:raise ValueError("r31-ambiguous-scene-data")
        direct[leaf]=(name,entry)
        if leaf in standard:matches[leaf]=(name,entry)
    normal=("data.unity3d" in matches or {"level0","level1"}.issubset(matches))
    if not normal:
        if version!=LEGACY_SCENE_VERSION:
            raise ValueError("r31-two-scenes-not-found")
        # Both SHA-pinned 5.0.0f4 releases failed the filename-only gate.
        # Do not presume whether mainData, shifted level numbering or an
        # alternate serialized file name owns the scenes. Admit genuine
        # direct-data files by known names/headers, then prove both roots.
        for leaf,(name,entry) in sorted(direct.items()):
            known=bool(re.fullmatch(r"level[0-9]{1,3}(?:\.assets)?",leaf))
            header_ok=(legacy_header is not None and 0<entry.file_size<=MAX_SCENES
                       and legacy_header(entry))
            if known or header_ok:
                matches[leaf]=(name,entry)
        if not matches:
            raise ValueError("r31-legacy-scene-files-not-found:"+repr(sorted(direct))[:240])
    if not 1<=len(matches)<=32 or sum(e.file_size for _,e in matches.values())>MAX_SCENES:
        raise ValueError("r31-scene-data-size")
    return matches

def sha(value):
    return hashlib.sha256(value).hexdigest()

def check_scene_objects(objects,require_distinct=False):
    counts=Counter();proof={};total=0;root_files={}
    for leaf,obj in objects:
        total+=1
        if total>250000:raise ValueError("r31-object-limit")
        if obj.type.name!="GameObject":continue
        with legacy_typetrees():
            tree=obj.read_typetree()
            name=tree.get("m_Name")
            if name not in EXPECTED:continue
            counts[name]+=1
            if name in ("Foo","SecondRoot"):
                if name in proof:raise ValueError("r31-ambiguous-root")
                raw=obj.get_raw_data()
                rebuilt=obj.save_typetree(tree)
                if not raw or rebuilt!=raw:
                    raise ValueError("r31-typed-no-op:"+name)
                root_files[name]=(leaf,id(obj.assets_file))
                proof[name]={"path_id":int(obj.path_id),"raw_sha256":sha(raw),
                             "container":leaf,
                             "serialized_file":str(obj.assets_file.name)[:180],
                             "no_op_bytes_equal":True}
    if set(counts)!=EXPECTED or any(v!=1 for v in counts.values()) or set(proof)!={"Foo","SecondRoot"}:
        raise ValueError("r31-scene-identity:"+repr(dict(counts)))
    distinct=len(set(root_files.values()))==2
    if require_distinct and not distinct:
        raise ValueError("r31-legacy-two-serialized-scenes-unproven")
    return {"objects_examined":total,"named_fixture_objects":dict(counts),
            "root_roundtrips":proof,"distinct_root_serialized_files":distinct,
            "native_text_certified":False,"player_data_modified":False}

def scene_probe(archive,row,exe):
    # Read one container at a time from bytes, so no file handle or writer
    # reaches a publisher asset. UnityPy may reconstruct objects in memory.
    import UnityPy
    pinned(archive,row)
    environments=[];sources={}
    with zipfile.ZipFile(archive) as z:
        files=zip_index(z)
        def header_ok(entry):
            with z.open(entry) as stream:header=stream.read(256)
            return legacy_serialized_head(header,entry.file_size,row["version"])
        entries=scene_entries(files,exe,row["version"],header_ok)
        print("UNITY_R31_SCENE_LAYOUT "+json.dumps({"version":row["version"],
            "variant":row["variant"],"selected":{leaf:entry.file_size for leaf,(_,entry) in entries.items()}},
            sort_keys=True),flush=True)
        for leaf,(name,entry) in sorted(entries.items()):
            if not 0<entry.file_size<=MAX_SCENES:raise ValueError("r31-scene-file-size")
            raw=z.read(entry)
            if len(raw)!=entry.file_size:raise ValueError("r31-scene-file-drift")
            sources[leaf]=sha(raw)
            env=UnityPy.load(raw)
            if not env.objects:raise ValueError("r31-empty-serialized-file:"+leaf)
            environments.append((leaf,env))
    result=check_scene_objects(((leaf,obj) for leaf,env in environments for obj in env.objects),
                              require_distinct=row["version"]==LEGACY_SCENE_VERSION)
    result["source_files"]=sources
    result["source"]=SCENE_SOURCE
    pinned(archive,row)
    return result

def compile_probe(archive,row,root):
    refs=api.extract_references(archive,row,root/"refs")
    csc=api.compiler()
    core=[HERE.parent/x for x in CORE]
    baseline=api.compile_files(csc,refs,core,root/"r30-core.dll")
    host=api.compile_files(csc,refs,core+BRIDGE,root/"r31-host.dll")
    if not baseline["success"] or not host["success"]:
        return {"pass":False,"core":baseline,"owner_host":host,"surfaces":{},
                "reference_count":len(refs),"execution":False}
    surfaces={}
    r2=[HERE.parent/"r2/Projection.cs",HERE.parent/"r2/NativeSurfaces.cs"]
    for surface,types in api.SURFACES.items():
        probe=root/(surface+".cs")
        probe.write_text("public class ApiProbe { "+" ".join("public "+v+" V"+str(i)+";" for i,v in enumerate(types))+" }",encoding="utf8")
        test=api.compile_files(csc,refs,[probe],root/(surface+"-probe.dll"))
        if test["success"]:
            actual=api.compile_files(csc,refs,core+BRIDGE+r2,
                root/(surface+"-adapter.dll"),"IA_UNITY_"+surface)
            surfaces[surface]={"status":"compiled" if actual["success"] else "adapter-compile-hold",
                               "probe":test,"adapter":actual}
        else:
            surfaces[surface]={"status":"absent-removed-or-stripped" if api.unavailable(test) else "probe-hold",
                               "probe":test}
    passed=(any(v["status"]=="compiled" for v in surfaces.values())
            and all(v["status"] in ("compiled","absent-removed-or-stripped") for v in surfaces.values()))
    return {"pass":passed,"core":baseline,"owner_host":host,"surfaces":surfaces,
            "reference_count":len(refs),"execution":False,
            "native_render_certified":False}

def case(row,root):
    archive=root/"publisher.zip";r19.download(row,archive)
    detect=r19.examine(archive,root/"metadata",row)
    report={"version":row["version"],"variant":row["variant"],"arch":row["arch"],
            "backend":row["backend"],"archive_sha256":row["sha256"],"detection":detect,
            "pass":False,"native_translation_certified":False}
    if not detect["pass"]:return report
    players=list((root/"metadata").glob("*.exe"))
    # Protection indicators can never select an executable for this probe.
    players=[p for p in players if (p.parent/(p.stem+"_Data")).is_dir()]
    if len(players)!=1:raise ValueError("r31-metadata-player")
    report["scene"]=scene_probe(archive,row,players[0].name)
    if row["backend"]=="mono":
        report["api"]=compile_probe(archive,row,root)
        report["pass"]=report["api"]["pass"]
    else:
        report["api"]={"status":"not-applicable-il2cpp-aot","pass":None,
                       "native_render_certified":False}
        report["pass"]=True
    return report

def shard(index,out):
    rows=matrix()[index*4:(index+1)*4]
    reports=[]
    for row in rows:
        with tempfile.TemporaryDirectory(prefix="unity-r31-matrix-") as d:
            try:result=case(row,Path(d))
            except Exception as e:
                result={"version":row["version"],"variant":row["variant"],
                        "arch":row["arch"],"backend":row["backend"],
                        "archive_sha256":row["sha256"],"pass":False,
                        "failure":type(e).__name__+":"+str(e)[:300],
                        "native_translation_certified":False}
            reports.append(result)
            print("UNITY_R31_CASE "+json.dumps(result,ensure_ascii=True),flush=True)
    value={"schema":SCHEMA,"shard":index,"cases":reports,
           "pass":len(reports)==4 and all(r["pass"] is True for r in reports),
           "all_versions_certified":False}
    out.write_text(json.dumps(value,indent=2),encoding="utf8")
    if not value["pass"]:raise RuntimeError("r31-matrix-shard-held")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--shard",type=int,choices=range(16),required=True)
    p.add_argument("--out",type=Path,required=True)
    v=p.parse_args();shard(v.shard,v.out)
