"""Compile the existing Unity presentation adapter against actual player DLLs.
The external compiler reads managed metadata; it never launches Unity.
"""
import argparse,subprocess,sys,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"r11"))
from prepare_transitional import assemble
from release_probe import DATA,VERSION
def project(out,managed):
    out.mkdir()
    fixture=out/"fixture";assemble(fixture,VERSION)
    runtime=fixture/"Assets/Runtime"
    # Compile only original adapter sources; no game code, fake engine or tests.
    cs=ET.Element("Project",Sdk="Microsoft.NET.Sdk")
    prop=ET.SubElement(cs,"PropertyGroup")
    for k,v in {"TargetFramework":"net472","LangVersion":"3","EnableDefaultCompileItems":"false","ImplicitUsings":"disable","Nullable":"disable","GenerateAssemblyInfo":"false","GenerateTargetFrameworkAttribute":"false","DefineConstants":"UNITY_2019_4_OR_NEWER;UNITY_2019_3_OR_NEWER;UNITY_2018_1_OR_NEWER;UNITY_2017_1_OR_NEWER","AssemblyName":"IAUnityR14ReferenceCheck"}.items():ET.SubElement(prop,k).text=v
    items=ET.SubElement(cs,"ItemGroup")
    for f in sorted(runtime.glob("*.cs")):ET.SubElement(items,"Compile",Include=str(f.resolve()))
    refs=sorted(managed.glob("UnityEngine*.dll"))
    if not (managed/"UnityEngine.UI.dll").is_file() or len(refs)<5:raise RuntimeError("actual-engine-references-missing")
    for f in refs+([managed/"netstandard.dll"] if (managed/"netstandard.dll").is_file() else []):
        r=ET.SubElement(items,"Reference",Include=f.stem);ET.SubElement(r,"HintPath").text=str(f.resolve());ET.SubElement(r,"Private").text="false"
    path=out/"ReferenceCheck.csproj";ET.ElementTree(cs).write(path,encoding="utf-8")
    return path,len(refs)
def main():
    p=argparse.ArgumentParser();p.add_argument("--player",type=Path,required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r14-reference-") as d:
        path,count=project(Path(d)/"compile",a.player/DATA/"Managed")
        subprocess.run(["dotnet","build",str(path),"--configuration","Release","--nologo"],check=True,timeout=300)
        print("UNITY_R14_ACTUAL_API_COMPILE_PASS",VERSION,count,"engine assemblies; no editor or render")
if __name__=="__main__":main()
