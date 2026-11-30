"""Compile our native surface adapters against actual publisher Mono assemblies.

No editor license, no game execution, no binary patching. Real archived engine
metadata, not fabricated Unity stubs. A missing/removed/stripped surface stays
explicitly unavailable, and a compile failure on a present API is a blocker.
"""
import argparse,hashlib,json,re,shutil,stat,subprocess,sys,tempfile,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r19","r23"):sys.path.insert(0,str(HERE.parent/part))
import real_matrix as r19
import remaining_matrix as r23
from player import ordinary,relative_parts,digest
VERSIONS=("5.0.0f4","5.6.2f1","2017.1.0f1","2017.4.6f1","2018.1.7f1",
    "2021.1.0f1","2022.3.5f1","2023.1.4f1","6000.2.0f1","6000.5.10f1")
SURFACES={
    "TEXTMESH":("UnityEngine.TextMesh",),
    "GUITEXT":("UnityEngine.GUIText",),
    "IMGUI":("UnityEngine.GUIContent","UnityEngine.GUIStyle","UnityEngine.Rect"),
    "UGUI":("UnityEngine.UI.Text","UnityEngine.UI.InputField"),
    "TMP":("TMPro.TMP_Text","TMPro.TMP_InputField"),
    "UITOOLKIT":("UnityEngine.UIElements.TextElement","UnityEngine.UIElements.TextField"),
}
REFERENCE=re.compile(r"(?:mscorlib|netstandard|System(?:\.[A-Za-z0-9_.]+)?|UnityEngine(?:\.[A-Za-z0-9_.]+)?|Unity\.TextMeshPro)\.dll\Z",re.I)
MISSING_CODES={"0246","0234","0619","1069","1070"}

def matrix():
    rows=r19.load_manifest()+r23.load()
    result={}
    for version in VERSIONS:
        choices=[r for r in rows if r["version"]==version and r["arch"]=="x64" and r["backend"]=="mono"]
        if len(choices)!=1:raise ValueError("ambiguous-matrix:"+version)
        result[version]=choices[0]
    return result

def reference_name(path):
    parts=relative_parts(path)
    if len(parts)<3 or parts[-2].casefold()!="managed" or not parts[-3].casefold().endswith("_data"):
        return None
    leaf=parts[-1]
    return leaf if REFERENCE.fullmatch(leaf) else None

def extract_references(archive,row,dest):
    if not ordinary(archive) or archive.stat().st_size!=row["size"] or digest(archive)!=row["sha256"]:
        raise ValueError("archive-pin")
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        seen=set();chosen={};owners=set()
        if len(z.infolist())>20000:raise ValueError("archive-entry-count")
        for e in z.infolist():
            path=e.filename.rstrip("/");relative_parts(path)
            if path.casefold() in seen or stat.S_ISLNK(e.external_attr>>16) or e.flag_bits&1:raise ValueError("archive-path")
            seen.add(path.casefold())
            if e.is_dir():continue
            name=reference_name(path)
            if name:
                if name.casefold() in chosen:raise ValueError("duplicate-reference")
                chosen[name.casefold()]=(name,e);owners.add(path.rsplit("/",2)[0].casefold())
        if len(owners)!=1 or "mscorlib.dll" not in chosen or not any(k.startswith("unityengine") for k in chosen):
            raise ValueError("managed-reference-root")
        if sum(e.file_size for _,e in chosen.values())>256*1024*1024:raise ValueError("reference-size")
        for name,e in chosen.values():
            with z.open(e) as src,(dest/name).open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
            if (dest/name).stat().st_size!=e.file_size:raise ValueError("reference-size-drift")
    return sorted(dest.glob("*.dll"))

def compiler():
    output=subprocess.check_output(["dotnet","--list-sdks"],text=True,timeout=30)
    matches=[]
    for line in output.splitlines():
        m=re.fullmatch(r"(8\.\d+\.\d+) \[(.+)\]",line.strip())
        if m:matches.append((tuple(map(int,m[1].split("."))),Path(m[2])/m[1]/"Roslyn/bincore/csc.dll"))
    if not matches:raise RuntimeError("dotnet-8-sdk-absent")
    path=max(matches)[1]
    if not path.is_file():raise RuntimeError("roslyn-absent")
    return path

def compile_files(csc,refs,files,out,define=None):
    args=["dotnet",str(csc),"/nologo","/noconfig","/nostdlib+","/target:library","/langversion:3",
        "/out:"+str(out)]
    if define:args.append("/define:"+define)
    args.extend("/reference:"+str(p) for p in refs)
    args.extend(str(p) for p in files)
    p=subprocess.run(args,text=True,encoding="utf-8",errors="replace",stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90,check=False)
    lines=[x.strip() for x in p.stdout.splitlines() if "error CS" in x]
    result={"success":p.returncode==0 and out.is_file(),"diagnostic_codes":sorted(set(re.findall(r"error CS(\d+)",p.stdout))),
        "diagnostics":[x.replace(str(HERE.parent),"<unity-source>").replace(str(out.parent),"<qa-build>")[:350] for x in lines[:8]]}
    return result

def unavailable(result):
    codes=set(result["diagnostic_codes"])
    return not result["success"] and bool(codes) and codes<=MISSING_CODES

def run(version,out):
    row=matrix()[version]
    report={"schema":"unity-r25-api-compile-v1","version":version,"backend":"mono","arch":"x64",
        "archive_sha256":row["sha256"],"game_executed":False,"native_translation_certified":False,
        "owner_adapter_required":True,"pass":False,"surfaces":{}}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r25-api-") as d:
            root=Path(d);archive=root/"publisher.zip";r19.download(row,archive)
            refs=extract_references(archive,row,root/"refs")
            report["real_reference_count"]=len(refs)
            csc=compiler()
            sources=[HERE.parent/"r2/Projection.cs",HERE.parent/"r2/NativeSurfaces.cs"]
            baseline=compile_files(csc,refs,sources,root/"core.dll");report["core"]=baseline
            if not baseline["success"]:raise RuntimeError("core-compile")
            for key,types in SURFACES.items():
                probe=root/(key+".cs")
                probe.write_text("public class ApiProbe { "+" ".join("public "+t+" V"+str(i)+";" for i,t in enumerate(types))+" }",encoding="utf8")
                type_result=compile_files(csc,refs,[probe],root/(key+"-probe.dll"))
                if type_result["success"]:
                    adapter=compile_files(csc,refs,sources,root/(key+"-adapter.dll"),"IA_UNITY_"+key)
                    report["surfaces"][key]={"status":"compiled" if adapter["success"] else "adapter-compile-hold","probe":type_result,"adapter":adapter}
                else:report["surfaces"][key]={"status":"absent-removed-or-stripped" if unavailable(type_result) else "probe-hold","probe":type_result}
            report["compiled_surfaces"]=sum(r["status"]=="compiled" for r in report["surfaces"].values())
            report["pass"]=(report["compiled_surfaces"]>0 and all(r["status"] in ("compiled","absent-removed-or-stripped") for r in report["surfaces"].values()))
            if not report["pass"]:raise RuntimeError("r25-real-api-hold")
    except BaseException as e:
        report["pass"]=False;report["failure"]=type(e).__name__+":"+str(e)[:180];raise
    finally:
        out.write_text(json.dumps(report,indent=2),encoding="utf8")
        print("UNITY_R25_REAL_API "+json.dumps(report,sort_keys=True),flush=True)

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--version",choices=VERSIONS,required=True)
    a.add_argument("--out",type=Path,required=True);v=a.parse_args();run(v.version,v.out)
