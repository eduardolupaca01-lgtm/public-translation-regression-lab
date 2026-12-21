"""Build a separate CLR2 Mono Unity 2017.2 adapter, from public references only.
The three baseline archives are unchanged. No game files are used or published.
"""
import hashlib, json, os, re, shutil, struct, subprocess, sys, zipfile
from pathlib import Path, PurePosixPath

sys.path.insert(0,str(Path("tools").resolve()))
from build_unity_ra08 import download, entries, write_json
from unity_ra_experimental import PINNED_LOADER, PLUGIN, sha

ID="ra08-mono-x86-legacy"
REF_URL="https://unity.bepinex.dev/libraries/2017.2.0.zip"
BOOT="BepInEx/patchers/UnityRA.Boot.dll"

def clr(raw):
    if raw[:2]!=b"MZ":raise ValueError("PE")
    e=struct.unpack_from("<I",raw,0x3c)[0]
    assert raw[e:e+4]==b"PE\0\0"
    _,ns,_,_,_,sz,_=struct.unpack_from("<HHIIIHH",raw,e+4)
    o=e+24
    magic=struct.unpack_from("<H",raw,o)[0]
    assert magic in (0x10b,0x20b)
    rv,size=struct.unpack_from("<II",raw,o+(96 if magic==0x10b else 112)+14*8)
    assert size>=72
    sections=[struct.unpack_from("<IIII",raw,o+sz+i*40+8) for i in range(ns)]
    def at(r,n):
        for _,va,rs,off in sections:
            if va<=r and r+n<=va+rs and off+r-va+n<=len(raw):
                return raw[off+r-va:off+r-va+n]
        raise ValueError("CLI_BOUNDS")
    meta,ms=struct.unpack_from("<II",at(rv,72),8)
    h=at(meta,16)
    assert h[:4]==b"BSJB"
    n=struct.unpack_from("<I",h,12)[0]
    assert 0<n<=128 and ms>=16+n
    return at(meta+16,n).rstrip(b"\0").decode()

def adapt_source(root):
    # Source-level conveniences introduced in .NET 4; keep behavior unchanged.
    for p in root.rglob("*.cs"):
        if p.parent.name not in ("common","unity","mono","boot"):continue
        s=p.read_text(encoding="utf8")
        s=s.replace("string.IsNullOrWhiteSpace(", "LegacyText.IsBlank(")
        if p.name=="LocalBridge.cs":
            old="using(var rng=RandomNumberGenerator.Create())rng.GetBytes(b);"
            assert s.count(old)==1
            s=s.replace(old,"var rng=RandomNumberGenerator.Create();try{rng.GetBytes(b);}finally{var disposal=rng as IDisposable;if(disposal!=null)disposal.Dispose();}")
        if p.name=="RevealLease.cs":
            old="ConditionalWeakTable<object,RevealLease>"
            assert s.count(old)==2
            s=s.replace(old,"LegacyRevealTable")
        s=s.replace('string.Join(" | ",parts)', 'string.Join(" | ",parts.ToArray())')
        s=s.replace('string.Join("/",indices)', 'string.Join("/",indices.ConvertAll(i=>i.ToString(System.Globalization.CultureInfo.InvariantCulture)).ToArray())')
        s=s.replace('Path.Combine(side,"engine","IATraductora.exe")','Path.Combine(Path.Combine(side,"engine"),"IATraductora.exe")')
        s=s.replace('Path.Combine(data,"Managed","Assembly-CSharp.dll")','Path.Combine(Path.Combine(data,"Managed"),"Assembly-CSharp.dll")')
        s=s.replace('Path.Combine(data,"il2cpp_data","Metadata","global-metadata.dat")','Path.Combine(Path.Combine(Path.Combine(data,"il2cpp_data"),"Metadata"),"global-metadata.dat")')
        p.write_text(s,encoding="utf8")
    (root/"common/LegacyText.cs").write_text('namespace UnityRA.Native { internal static class LegacyText { public static bool IsBlank(string s){return s==null||s.Trim().Length==0;} } }',encoding="utf8")
    # CLR2 lacks ConditionalWeakTable. Both sides are weak references so
    # the per-scene registry cannot keep destroyed Unity objects alive.
    (root/"common/LegacyRevealTable.cs").write_text(r"""
using System;
using System.Collections.Generic;
namespace UnityRA.Native
{
    internal sealed class LegacyRevealTable
    {
        sealed class Entry { internal WeakReference Key, Value; }
        readonly List<Entry> entries=new List<Entry>();
        public bool TryGetValue(object key,out RevealLease lease)
        {
            lease=null;
            for(int i=entries.Count-1;i>=0;i--)
            {
                object k=entries[i].Key.Target;
                RevealLease v=entries[i].Value.Target as RevealLease;
                if(k==null||v==null){entries.RemoveAt(i);continue;}
                if(object.ReferenceEquals(k,key)){lease=v;return true;}
            }
            return false;
        }
        public bool Remove(object key)
        {
            bool found=false;
            for(int i=entries.Count-1;i>=0;i--)
            {
                object k=entries[i].Key.Target;
                if(k==null||entries[i].Value.Target==null||object.ReferenceEquals(k,key))
                {entries.RemoveAt(i);found|=object.ReferenceEquals(k,key);}
            }
            return found;
        }
        public void Add(object key,RevealLease lease)
        {
            Remove(key);
            // The presentation state keeps active leases alive and handles
            // release. The lookup is only for reuse and never owns a lease.
            if(entries.Count<8192)entries.Add(new Entry{Key=new WeakReference(key),Value=new WeakReference(lease)});
        }
    }
}
""",encoding="utf8")
    for p in (root/"mono/UnityRA.Mono.csproj",root/"boot/UnityRA.Boot.csproj"):
        s=p.read_text(encoding="utf8")
        assert "net46" in s
        p.write_text(s.replace("net46","net35"),encoding="utf8")

def main():
    out=Path(os.environ["RUNNER_TEMP"])/"unity-legacy"
    out.mkdir()
    references=out/"references";references.mkdir()
    source=out/"source";shutil.copytree(Path("unity_ra_native"),source)
    adapt_source(source)
    raw=download(REF_URL)
    refs_sha=sha(raw);print("UNITY_413_PUBLIC_REFERENCES",refs_sha,flush=True)
    assert refs_sha=="7914682da55a6353f2005e08bec0927ce1f0af677c782648d753687c94ed48b5"
    seen=set()
    for n,b in entries(raw):
        name=PurePosixPath(n).name
        if not name.lower().endswith(".dll"):continue
        if name.casefold() in seen:raise RuntimeError("UNITY_413_REFERENCE_DUPLICATE")
        seen.add(name.casefold());(references/name).write_bytes(b)
    for name in ("UnityEngine.dll","UnityEngine.CoreModule.dll","UnityEngine.TextRenderingModule.dll","UnityEngine.IMGUIModule.dll"):
        p=references/name
        if not p.is_file():raise RuntimeError("UNITY_413_REFERENCE_MISSING "+name)
        if clr(p.read_bytes())!="v2.0.50727":raise RuntimeError("UNITY_413_REFERENCE_CLR "+name)
    with zipfile.ZipFile(os.environ["CN_SERVER"]) as base:
        name="unity-ra/ra08-mono-x86.zip"
        manifest=json.loads(base.read("manifest.json"))["files"]
        raw=base.read(name)
        assert sha(raw)==manifest[name]
    payload=dict(entries(raw))
    assert {PLUGIN,BOOT,"winhttp.dll","BepInEx/core/BepInEx.dll"}<=set(payload)
    loader=out/"loader";loader.mkdir()
    for n,b in payload.items():
        if n.startswith("BepInEx/core/"):
            (loader/PurePosixPath(n).name).write_bytes(b)
    assert clr((loader/"BepInEx.dll").read_bytes())=="v2.0.50727"
    for project,result,key in (("mono/UnityRA.Mono.csproj","UnityRA.Mono.dll",PLUGIN),("boot/UnityRA.Boot.csproj","UnityRA.Boot.dll",BOOT)):
        target=out/result.removesuffix(".dll");target.mkdir()
        cmd=["dotnet","build",str(source/project),"-c","Release","-o",str(target),
             "-p:LoaderReferences="+str(loader),"-p:GameReferences="+str(references),
             "-p:ContinuousIntegrationBuild=true","-p:EnableReflectionUI=true","-p:EnableLiveHud=true",
             "-p:EnableNativeHooks=false","-p:EnableUGUI=false","-p:EnableTMP=false","-p:EnableTextMesh=true",
             "-p:EnableLegacyInput=false","-p:EnableToolkit=false","-p:EnableNgui=false"]
        subprocess.run(cmd,check=True)
        dll=(target/result).read_bytes()
        if clr(dll)!="v2.0.50727":raise RuntimeError("UNITY_413_OUTPUT_NOT_CLR2 "+result)
        payload[key]=dll
    archive=out/(ID+".zip")
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.external_attr=0o100644<<16
            z.writestr(zi,b)
    archive_sha=sha(archive.read_bytes())
    evidence={"schema":"unity-ra08-experimental-build-v1","profile":ID,"version":"2017.2.0f3","backend":"Mono","arch":"x86","loader":"bepinex5-mono","archive_sha256":archive_sha,"plugin_sha256":sha(payload[PLUGIN]),"loader_sha256":PINNED_LOADER["x86"],"references_sha256":refs_sha,"runtime_tested":False}
    record_sha=write_json(out/(ID+".evidence.json"),evidence)
    write_json(out/"pin.json",dict(ID=ID,Version="2017.2.0f3",Backend="Mono",Arch="x86",Loader="bepinex5-mono",ArchiveSHA256=archive_sha,BuildEvidenceSHA256=record_sha))
    print("UNITY_413_LEGACY_CLR2_BUILT_NOT_RUNTIME_CERTIFIED",archive_sha,flush=True)
if __name__=="__main__":main()
