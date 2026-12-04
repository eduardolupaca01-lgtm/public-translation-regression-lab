"""Genuine IL2CPP x64 build. No synthetic reference assemblies are permitted."""
from pathlib import Path, PurePosixPath
import json
import hashlib
import stat
import subprocess
import zipfile
from build_unity_ra08 import BASE, download, entries, write_json
from unity_ra_experimental import sha, IL2CPP_LOADER
COMMIT="dbc82f05b8ea34833de5b6a723eb60dd8398e0b1"
RUNTIME_URL="https://builds.bepinex.dev/projects/bepinex_be/793/BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.793%2Bdbc82f0.zip"
REF_URL="https://nuget.bepinex.dev/v3/package/il2cppinterop.referencelibs/1.0.0/il2cppinterop.referencelibs.1.0.0.nupkg"
REF_SHA="cf268c538460180e540fe89fe4cfbfb7af38515f9d63b37f31bfa4b5e73bc899"
CORE_SHA="4bcc37f551deec1d85256cb5941241724680fbe98a94b19b29ec6f92dc7720d6"
LICENSE_SHA="f2ceca48af033d8adf337a8f9453e633cfad10a1f8c9fec2e5ae55a2d8ffe952"
PLUGIN="BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll"
def compile_il2cpp(out):
    raw=download(RUNTIME_URL,64*1024*1024)
    if sha(raw)!=IL2CPP_LOADER:raise RuntimeError("RA10_IL2CPP_LOADER_HASH")
    payload={n:b for n,b in entries(raw) if n in ("winhttp.dll","doorstop_config.ini",".doorstop_version") or n.startswith(("BepInEx/core/","dotnet/"))}
    required={"winhttp.dll","doorstop_config.ini","BepInEx/core/BepInEx.Unity.IL2CPP.dll","BepInEx/core/Il2CppInterop.Runtime.dll","dotnet/coreclr.dll","dotnet/System.Private.CoreLib.dll"}
    if not required<=set(payload):raise RuntimeError("RA10_IL2CPP_RUNTIME_INCOMPLETE")
    work=out/"private-build"/"il2cpp-x64"
    for n,b in payload.items():
        p=work/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    refs=work/"compile-only";refs.mkdir(parents=True)
    package=download(REF_URL,32*1024*1024)
    if sha(package)!=REF_SHA:raise RuntimeError("RA10_IL2CPP_REFERENCES_HASH")
    libs=dict(entries(package))
    mscorlib=libs.get("lib/net6.0/Il2Cppmscorlib.dll")
    if not mscorlib:raise RuntimeError("RA10_IL2CPP_MSCORLIB_MISSING")
    (refs/"Il2Cppmscorlib.dll").write_bytes(mscorlib)
    core=download("https://raw.githubusercontent.com/BepInEx/BepInEx/"+COMMIT+"/Runtimes/Unity/BepInEx.Unity.IL2CPP/lib/UnityEngine.CoreModule.dll",8*1024*1024)
    if sha(core)!=CORE_SHA:raise RuntimeError("RA10_IL2CPP_CORE_HASH")
    (refs/"UnityEngine.CoreModule.dll").write_bytes(core)
    target=work/"adapter"
    subprocess.run(["dotnet","build",str(BASE/"unity_ra_native/il2cpp/UnityRA.IL2CPP.csproj"),"-c","Release","-o",str(target),
                    "-p:GameReferences="+str(refs),"-p:LoaderReferences="+str(work/"BepInEx/core"),
                    "-p:ContinuousIntegrationBuild=true"],check=True)
    dll=(target/"UnityRA.IL2CPP.dll").read_bytes()
    if not dll.startswith(b"MZ") or b"BSJB" not in dll:raise RuntimeError("RA10_IL2CPP_NOT_MANAGED")
    payload[PLUGIN]=dll
    for name,blob in (("LICENSE.TXT","984713a49622a96da110443c15477613bc12656b"),("THIRD-PARTY-NOTICES.TXT","e8185f3ca0d53ac277dfe129bf045ae946b50c9e")):
        notice=download("https://raw.githubusercontent.com/dotnet/runtime/v6.0.7/"+name,2*1024*1024)
        identity=hashlib.sha1(b"blob "+str(len(notice)).encode()+b"\x00"+notice).hexdigest()
        if identity!=blob:raise RuntimeError("RA10_DOTNET_NOTICE_HASH")
        payload["dotnet/"+name]=notice
    license=download("https://raw.githubusercontent.com/BepInEx/BepInEx/"+COMMIT+"/LICENSE",1024*1024).replace(b"\r\n",b"\n")
    if sha(license)!=LICENSE_SHA:raise RuntimeError("RA10_IL2CPP_LICENSE_HASH")
    payload["BepInEx/core/RA10-BepInEx-LICENSE.txt"]=license
    payload["BepInEx/core/RA10-THIRD-PARTY-NOTICES.txt"]=(
        "BepInEx build 793, MIT. Upstream binaries unmodified.\n"
        "Source: https://github.com/BepInEx/BepInEx/tree/"+COMMIT+"\n"
        "Bundled .NET runtime and dependency license files remain intact.\n"
        "The first IL2CPP launch generates game-specific interop and may retrieve Unity base libraries from the loader's upstream service.\n"
        "Compile-only Unity references are not distributed. No game compatibility certificate is claimed.\n").encode()
    ident="ra08-il2cpp-x64";archive=out/"archives"/(ident+".zip")
    archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(zi,b)
    archive_sha=sha(archive.read_bytes())
    references_sha=sha(json.dumps({"nuget":REF_SHA,"core":CORE_SHA},sort_keys=True).encode())
    evidence={"schema":"unity-ra08-experimental-build-v1","profile":ident,"version":"6000.0.0f1","backend":"IL2CPP","arch":"x64","loader":"bepinex6-il2cpp","archive_sha256":archive_sha,"plugin_sha256":sha(dll),"loader_sha256":IL2CPP_LOADER,"references_sha256":references_sha,"runtime_tested":False}
    h=write_json(out/"experimental-builds"/(ident+".json"),evidence)
    print("RA10_GENUINE_IL2CPP_ADAPTER_BUILT_NOT_GAME_CERTIFIED",flush=True)
    return {"ID":ident,"Version":"6000.0.0f1","Backend":"IL2CPP","Arch":"x64","Loader":"bepinex6-il2cpp","ArchiveSHA256":archive_sha,"BuildEvidenceSHA256":h}
