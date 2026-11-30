"""Compile the original legacy projection sources against actual historical
player references. No old player, external game assembly or code is executed.
Measured R15 archive hashes are not publisher-signed hashes.
"""
import argparse,json,re,subprocess,sys,tempfile,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for name in ("r8","r15"):sys.path.insert(0,str(ROOT/name))
from historical_probe import SAMPLES,acquire,examine
from player import relative_parts,ordinary,digest

PINS={
    "2017-release":("75bd0d43c2af5837a39a65d6e27dae26844814fff5bd7cbcdf81c0df7e44bcfc","5.4.1f1","net35"),
    "2018-release":("d66b033f14c5372bff0d73d49e39b2dc3278b39c37e638926ab8b266dc86fab4","2018.2.18f1","net472")}
FLAGS="IA_UNITY_TEXTMESH;IA_UNITY_GUITEXT;IA_UNITY_IMGUI;IA_UNITY_UGUI"

def references(archive,workspace,exe_name):
    refs=workspace/"references";refs.mkdir()
    with zipfile.ZipFile(archive) as z:
        names=[i for i in z.infolist() if not i.is_dir()]
        candidates=[i.filename for i in names if i.filename.rsplit("/",1)[-1].casefold()==exe_name.casefold()]
        if len(candidates)!=1:raise ValueError("legacy-exe")
        name=candidates[0];base=name[:-4]+"_Data/Managed/"
        selected=[]
        for i in names:
            if not i.filename.casefold().startswith(base.casefold()):continue
            leaf=i.filename[len(base):]
            if re.fullmatch(r"UnityEngine(?:\.[A-Za-z0-9_]+)*\.dll",leaf,re.I):
                relative_parts(i.filename)
                selected.append((i,leaf))
        if len(selected)<2 or len({leaf.casefold() for _,leaf in selected})!=len(selected) or sum(i.file_size for i,_ in selected)>200*1024*1024:raise ValueError("legacy-reference-inventory")
        for i,leaf in selected:
            target=refs/leaf
            with z.open(i) as src,target.open("xb") as out:
                while block:=src.read(1024*1024):out.write(block)
            if target.stat().st_size!=i.file_size:raise ValueError("legacy-reference-size")
        # Diagnostic only: report known Mono-related native library basenames.
        runtime=sorted({i.filename.rsplit("/",1)[-1] for i in names
            if re.fullmatch(r"(?:lib)?mono(?:-2\.0)?(?:-bdwgc|-sgen)?\.dll",i.filename.rsplit("/",1)[-1],re.I)})
    return refs,runtime

def project(out,refs,framework):
    out.mkdir()
    tree=ET.Element("Project",Sdk="Microsoft.NET.Sdk")
    prop=ET.SubElement(tree,"PropertyGroup")
    for k,v in {"TargetFramework":framework,"LangVersion":"3","EnableDefaultCompileItems":"false","ImplicitUsings":"disable",
        "Nullable":"disable","GenerateAssemblyInfo":"false","GenerateTargetFrameworkAttribute":"false",
        "DefineConstants":FLAGS,"AssemblyName":"IAUnityLegacyReferenceCheck"}.items():ET.SubElement(prop,k).text=v
    items=ET.SubElement(tree,"ItemGroup")
    for name in ("Projection.cs","NativeSurfaces.cs"):ET.SubElement(items,"Compile",Include=str((ROOT/"r2"/name).resolve()))
    for f in sorted(refs.glob("*.dll")):
        ref=ET.SubElement(items,"Reference",Include=f.stem)
        ET.SubElement(ref,"HintPath").text=str(f.resolve());ET.SubElement(ref,"Private").text="false"
    path=out/"ReferenceCheck.csproj";ET.ElementTree(tree).write(path,encoding="utf-8")
    return path

def main():
    a=argparse.ArgumentParser();a.add_argument("--sample",choices=PINS,required=True);v=a.parse_args()
    pin,version,framework=PINS[v.sample]
    with tempfile.TemporaryDirectory(prefix="unity-r18-legacy-reference-") as d:
        work=Path(d);archive=work/"release.zip"
        if acquire(SAMPLES[v.sample],archive)!=pin or digest(archive)!=pin:raise ValueError("measured-archive-pin")
        evidence=examine(archive,work)
        if len(evidence)!=1 or evidence[0]["version"]!=version:raise RuntimeError("legacy-version")
        candidates=list((work/"player-0").glob("*.exe"))
        if len(candidates)!=1:raise ValueError("legacy-executable")
        refs,runtimes=references(archive,work,candidates[0].name)
        report={"version":version,"target_framework":framework,"references":len(list(refs.glob("*.dll"))),
            "runtime_names":runtimes,"backend":evidence[0]["backend"],"archive_sha256":pin,
            "publisher_sha256_available":False,"executed":False}
        print("UNITY_R18_LEGACY_REFERENCE_INPUT "+json.dumps(report,sort_keys=True),flush=True)
        subprocess.run(["dotnet","build",str(project(work/"compile",refs,framework)),"--configuration","Release","--nologo"],check=True,timeout=300)
        print("UNITY_R18_LEGACY_API_COMPILE_PASS "+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
