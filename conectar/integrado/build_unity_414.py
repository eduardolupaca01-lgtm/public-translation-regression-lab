"""Build two version-targeted experimental adapters. Never publish game files."""
import hashlib,json,os,re,shutil,struct,subprocess,sys,zipfile
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path("tools").resolve()))
from build_unity_ra08 import download,entries,write_json
from unity_ra_experimental import PINNED_LOADER,PLUGIN,sha
from build_unity_legacy import adapt_source,clr,BOOT
OLD="ra08-mono-x86-legacy"
LEGACY=OLD+"-r16"
MODERN="ra08-mono-x86-corlib-r16"
BASE_NAMES={"mscorlib.dll","System.dll","System.Core.dll","System.Configuration.dll","System.Xml.dll","System.Numerics.dll","System.Drawing.dll","Mono.Security.dll"}
MORE_NAMES={"System.Runtime.Serialization.dll","System.Xml.Linq.dll","System.Data.dll","System.Security.dll","netstandard.dll"}
NEEDED={"mscorlib.dll":("MethodBody",),"System.dll":("TraceEventCache","SortedDictionary`2","FileVersionInfo","ProcessModule"),"System.Core.dll":("IGrouping`2",)}
EDITOR_URL="https://download.unity3d.com/download_unity/0da89fac8e79/Windows64EditorInstaller/UnitySetup64-2021.3.45f1.exe"
MODERN_LOADER_SHA="a4024dafaca5d3784097e34b3c2921415030c0b461e52f30053ed8914be9622d"
EDITOR_SHA="1970ce1833e6c2b87fa39dbc37ea0e7d8bf219471b7c5e7f21067deb755af28c"
OLD_SHA="689febb7ab4f8d664c5cbfaa7c83a9e682db430e6a19833508ce9e0fd8da9b06"

def old_delivery(out):
    previous=Path(os.environ["CN_UNITY_PREV"])
    with previous.open("rb") as f:
        f.seek(-56,2)
        size,digest,magic=struct.unpack("<Q32s16s",f.read(56))
        assert magic==b"SERVIDOR2ZIPSHA1" and 0<size<=900<<20
        f.seek(0);head=f.read(previous.stat().st_size-size-56)
    key=b'[{"Arch":"x86","ArchiveSHA256":'
    assert head.count(key)==1
    i=head.index(key)
    pins,_=json.JSONDecoder().raw_decode(head[i:i+8192].decode("utf8","replace"));assert len(pins)==4
    pin=next(p for p in pins if p["ID"]==OLD)
    assert pin["ArchiveSHA256"]==OLD_SHA
    assert len(pin["BuildEvidenceSHA256"])==64
    with zipfile.ZipFile(previous) as z:
        raw=z.read("unity-ra/"+OLD+".zip")
    assert sha(raw)==OLD_SHA
    (out/(OLD+".zip")).write_bytes(raw)
    return pin,raw

def contains_required(d,exact_windows_path=False):
    if not BASE_NAMES<=d.keys():return False
    if not all(clr(d[n])=="v4.0.30319" for n in BASE_NAMES):return False
    if not all(all(name.encode()+b"\0" in d[n] for name in names) for n,names in NEEDED.items()):return False
    # Windows-only Mono P/Invoke map: reject platform-neutral/Linux corlib.
    import dnfile
    p=dnfile.dnPE(data=d["mscorlib.dll"])
    try:
        mods={str(row.Name).lower() for row in p.net.mdtables.ModuleRef.rows}
    finally:p.close()
    return any("kernel32" in n for n in mods) and (exact_windows_path or not any(n in ("system.native","libsystem.native","libsystem.native.so") for n in mods))

def exact_corlibs(out):
    # First use the public version-matched Mono core-library archive, but ONLY
    # if its concrete Windows platform and necessary APIs are proven.
    d={}
    try:
        raw=download("https://unity.bepinex.dev/corlibs/2021.3.45.zip",32<<20)
        for n,b in entries(raw):
            name=PurePosixPath(n).name
            if name in BASE_NAMES|MORE_NAMES:
                if name in d:raise RuntimeError("CORLIB_DUPLICATE")
                d[name]=b
        if contains_required(d):
            print("UNITY_414_WINDOWS_CORLIB_ARCHIVE",sha(raw),flush=True)
            origin="https://unity.bepinex.dev/corlibs/2021.3.45.zip SHA256 "+sha(raw)
        else:d={}
    except Exception as e:
        print("UNITY_414_CORLIB_MIRROR_REJECTED",type(e).__name__,flush=True);d={}
    if not d:
        # Unity 2021.2+ Mono library binaries can differ by platform. Obtain
        # the exact Windows editor, authenticate the installer hash, and
        # extract only the open-source Mono BCL. If the NSIS path table is incomplete,
        # use the verified installer in a disposable Windows CI directory.
        setup=out/"UnitySetup.exe";extract=out/"corlib";extract.mkdir()
        subprocess.run(["curl.exe","--fail","--location","--retry","2","--output",str(setup),EDITOR_URL],check=True)
        assert hashlib.file_digest(setup.open("rb"),"sha256").hexdigest()==EDITOR_SHA
        z=r"C:\Program Files\7-Zip\7z.exe"
        listing=subprocess.run([z,"l","-slt",str(setup)],check=True,stdout=subprocess.PIPE,text=True,encoding="utf8",errors="replace").stdout
        matches={}
        for line in listing.splitlines():
            if not line.startswith("Path = "):continue
            path=line[7:].replace("\\","/")
            m=re.search(r"(?:^|/)MonoBleedingEdge/lib/mono/unityjit-win32/([^/]+)$",path,re.I)
            if m and m[1] in BASE_NAMES|MORE_NAMES:
                if m[1] in matches:raise RuntimeError("UNITY_414_CORLIB_DUPLICATE")
                matches[m[1]]=line[7:]
        if BASE_NAMES<=matches.keys():
            files=out/"corlib-extract.txt";files.write_text("\n".join(matches.values())+"\n",encoding="utf8")
            subprocess.run([z,"e","-y","-scsUTF-8","-o"+str(extract),str(setup),"@"+str(files)],check=True)
            d={n:(extract/n).read_bytes() for n in matches}
        else:
            # NSIS sometimes exposes only abbreviated path-table entries to
            # 7-Zip. Run the exact hash-pinned publisher installer silently in
            # the isolated Windows runner, not on a user machine. Unity's
            # documented /S /D= options do not open/activate the editor.
            install=out/"editor"
            assert not install.exists() and " " not in str(install)
            print("UNITY_414_EXACT_OFFICIAL_EDITOR_TEMP_INSTALL",flush=True)
            subprocess.run([str(setup),"/S","/D="+str(install)],check=True,timeout=900)
            options=[install/"Editor/Data/MonoBleedingEdge/lib/mono/unityjit-win32",
                     install/"Data/MonoBleedingEdge/lib/mono/unityjit-win32"]
            found=[p for p in options if all((p/n).is_file() for n in BASE_NAMES)]
            assert len(found)==1,"UNITY_414_EDITOR_WINDOWS_PROFILE_NOT_FOUND"
            d={n:(found[0]/n).read_bytes() for n in BASE_NAMES|MORE_NAMES if (found[0]/n).is_file()}
            # Only the requested BCL bytes are read; no Unity editor assets
            # enter the release archive. The disposable installation is removed.
            shutil.rmtree(install,ignore_errors=True)
        assert contains_required(d,exact_windows_path=True),"UNITY_414_EDITOR_WINDOWS_CORLIB_UNVERIFIED"
        setup.unlink()
        origin=EDITOR_URL+" SHA256 "+EDITOR_SHA
    # Mono runtime libraries are open-source. Unity engine/editor DLLs are
    # never included. Preserve corresponding license and exact provenance.
    lic=download("https://raw.githubusercontent.com/mono/mono/main/LICENSE",1<<20)
    assert b"Permission is hereby granted" in lic
    d["MONO-LICENSE.txt"]=lic
    d["SOURCE.txt"]=(origin+"\nMono open-source runtime class libraries, Windows profile only.\nCorresponding source: https://github.com/Unity-Technologies/mono\nUnity engine and game assemblies are not distributed.\n").encode()
    return d

def stripped_surfaces(src):
    # KoiChoco retains Object.FindObjectsOfType(Type,bool), but removes
    # Resources.FindObjectsOfTypeAll(Type), SceneManager accessors/events,
    # Transform.GetSiblingIndex and the TextMesh type. Keep privacy checks
    # over inactive inputs by using the verified includeInactive overload.
    p=src/"unity/RuntimeObjectIndex.cs";s=p.read_text("utf8")
    for line in ["            SceneManager.sceneLoaded+=SceneLoaded;SceneManager.sceneUnloaded+=SceneUnloaded;","            if(started){SceneManager.sceneLoaded-=SceneLoaded;SceneManager.sceneUnloaded-=SceneUnloaded;}"]:
        assert s.count(line)==1;s=s.replace(line,"")
    # Actual sceneLoaded delegate exists but its add/remove accessors do not.
    # Periodic bounded discovery also detects newly created UI objects.
    s=s.replace("        static volatile bool typesDirty;","        static volatile bool typesDirty;\n        static long nextDiscovery;")
    old="            if(discovery==null)return;var watch=Stopwatch.StartNew();"
    assert s.count(old)==1
    s=s.replace(old,"""            if(discovery==null&&!invalid&&Stopwatch.GetTimestamp()>=nextDiscovery)
            {
                privacyReady=false;discovery=Enumerate().GetEnumerator();
            }
            if(discovery==null)return;var watch=Stopwatch.StartNew();""")
    old="discovery=null;privacyReady=true;break;"
    assert s.count(old)==1
    s=s.replace(old,"discovery=null;privacyReady=true;nextDiscovery=Stopwatch.GetTimestamp()+2*Stopwatch.Frequency;break;")
    start=s.index("        static IEnumerable<Component> Enumerate()")
    end=s.index("        public static void Reset()",start)
    s=s[:start]+"""        static IEnumerable<Component> Enumerate()
        {
            foreach(var name in new[]{"UnityEngine.UI.InputField","TMPro.TMP_InputField","UnityEngine.UI.Text","TMPro.TMP_Text"})
            {
                var type=Known(name);if(type==null)continue;
                GlobalQueries++;
                var all=UnityEngine.Object.FindObjectsOfType(type,true);
                if(all.Length>8192)throw new InvalidOperationException("RA14_COMPONENT_LIMIT");
                yield return null;
                foreach(var item in all)yield return item as Component;
            }
            // A limited optional look-ahead for scenario fields, without
            // scanning every asset or touching the game's scripts on disk.
            if(!textsBootstrapped){
                textsBootstrapped=true;
                var type=Known("UnityEngine.MonoBehaviour");
                if(type!=null){
                    GlobalQueries++;var all=UnityEngine.Object.FindObjectsOfType(type,true);
                    if(all.Length<=8192){yield return null;foreach(var item in all)yield return item as Component;}
                }
            }
        }
"""+s[end:]
    p.write_text(s,encoding="utf8")
    p=src/"unity/UnitySurfaces.cs";s=p.read_text("utf8")
    start=s.index("        public static string Context(Component c,int ordinal)")
    end=s.index("        public static bool SensitiveName",start)
    s=s[:start]+"""        public static string Context(Component c,int ordinal)
        {
            if(c==null||ordinal<0)return null;
            // The scene API is absent. Do not invent a resource binding:
            // identify the actual component for this live runtime only.
            return "runtime-component:"+c.GetInstanceID().ToString(CultureInfo.InvariantCulture)+"|"+ordinal.ToString(CultureInfo.InvariantCulture);
        }
"""+s[end:]
    p.write_text(s,encoding="utf8")

def prepare_source(src,legacy):
    p=src/"common/LocalBridge.cs";s=p.read_text("utf8")
    assert s.count("InvalidDataException")==2
    s=s.replace("InvalidDataException","UnityIdentityException")
    s=s.replace('Stage("Error de arranque del puente");BootRecord.Mark(BootDiagnosis.Category(error));','Stage("Error de arranque del puente: "+BootDiagnosis.Category(error));BootRecord.Mark(BootDiagnosis.Category(error));')
    p.write_text(s,encoding="utf8")
    (src/"common/UnityIdentityException.cs").write_text('namespace UnityRA.Native { internal sealed class UnityIdentityException:System.IO.IOException { internal UnityIdentityException(string s):base(s){} } }',encoding="utf8")
    for f in [src/"mono/MonoPlugin.cs",src/"common/BootRecord.cs"]:
        s=f.read_text("utf8");assert "0.8.11" in s;f.write_text(s.replace("0.8.11","0.8.14"),encoding="utf8")
    p=src/"mono/MonoPlugin.cs";s=p.read_text("utf8")
    assert "void OnGUI()" in s and "void Update()" in s
    s=s.replace("void OnGUI()","void DrawDiagnostic()").replace("void Update(){","void Update(){DrawDiagnostic();",1)
    s=s.replace('if(!hudReady){hudReady=true;BootRecord.Mark("hud-visible");}','if(!hudReady){hudReady=true;}')
    s=s.replace('void OnDestroy(){','void OnDestroy(){LiveHud.Close();')
    p.write_text(s,encoding="utf8")
    # Only the diagnostics change appearance; game component font, text and
    # layout remain subject to the original native presentation path.
    shutil.copyfile(Path(__file__).parent/"unity414/PurpleHud.cs",src/"unity/LiveHud.cs")
    if legacy:adapt_source(src)
    else:stripped_surfaces(src)
    from unity415.repair import repair
    repair(src,legacy)
    from unity416.repair import repair as repair16
    repair16(src,legacy)

def build(out,ident,version,payload,legacy,corlibs=None,loader_sha=None):
    folder=out/ident;folder.mkdir()
    source=folder/"source";shutil.copytree(Path("unity_ra_native"),source)
    prepare_source(source,legacy)
    loader=folder/"loader";loader.mkdir()
    refs=folder/"references";refs.mkdir()
    for n,b in payload.items():
        if n.startswith("BepInEx/core/"):(loader/PurePosixPath(n).name).write_bytes(b)
    url="https://unity.bepinex.dev/libraries/"+("2017.2.0" if legacy else "2021.3.45")+".zip"
    raw=download(url)
    refs_sha=sha(raw)
    if legacy:assert refs_sha=="7914682da55a6353f2005e08bec0927ce1f0af677c782648d753687c94ed48b5"
    for n,b in entries(raw):
        name=PurePosixPath(n).name
        if name.lower().endswith(".dll"):
            assert not (refs/name).exists()
            (refs/name).write_bytes(b)
    # Stripped players can lack every high-level Unity IMGUI label/button
    # method. Do not couple native replacement to that presentation API.
    if not legacy:
        for n in ("UnityEngine.dll","UnityEngine.CoreModule.dll","UnityEngine.IMGUIModule.dll"):
            assert (refs/n).is_file()
    for project,result,key in (("mono/UnityRA.Mono.csproj","UnityRA.Mono.dll",PLUGIN),("boot/UnityRA.Boot.csproj","UnityRA.Boot.dll",BOOT)):
        target=folder/result.removesuffix(".dll");target.mkdir()
        cmd=["dotnet","build",str(source/project),"-c","Release","-o",str(target),
             "-p:LoaderReferences="+str(loader),"-p:GameReferences="+str(refs),
             "-p:ContinuousIntegrationBuild=true","-p:EnableReflectionUI=true","-p:EnableLiveHud=true",
             "-p:EnableNativeHooks=false","-p:EnableUGUI=false","-p:EnableTMP=false","-p:EnableTextMesh="+("true" if legacy else "false"),
             "-p:EnableLegacyInput=false","-p:EnableToolkit=false","-p:EnableNgui=false"]
        subprocess.run(cmd,check=True)
        dll=(target/result).read_bytes();assert clr(dll)==("v2.0.50727" if legacy else "v4.0.30319")
        assert b"InvalidDataException\0" not in dll
        payload[key]=dll
    if callable(corlibs):corlibs=corlibs()
    if corlibs:
        ini=payload["doorstop_config.ini"].decode("utf8")
        ini,n=re.subn(r"(?m)^[ \t]*dll_search_path_override[ \t]*=[ \t]*[^\r\n]*","dll_search_path_override=BepInEx/unstripped_corlib",ini)
        assert n==1,"UNITY_414_DOORSTOP_CONFIG"
        # Early loader output is kept in its own file, not confused with OPUS.
        payload["doorstop_config.ini"]=ini.encode("utf8")
        for n,b in corlibs.items():payload["BepInEx/unstripped_corlib/"+n]=b
    archive=out/(ident+".zip")
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.external_attr=0o100644<<16
            z.writestr(zi,b)
    h=sha(archive.read_bytes())
    evidence={"schema":"unity-ra08-experimental-build-v1","profile":ident,"version":version,"backend":"Mono","arch":"x86","loader":"bepinex5-mono","archive_sha256":h,"plugin_sha256":sha(payload[PLUGIN]),"loader_sha256":loader_sha or PINNED_LOADER["x86"],"references_sha256":refs_sha,"runtime_tested":False}
    proof=write_json(out/(ident+".evidence.json"),evidence)
    print("UNITY_416_BUILT_NOT_RUNTIME_CERTIFIED",ident,h,flush=True)
    return dict(ID=ident,Version=version,Backend="Mono",Arch="x86",Loader="bepinex5-mono",ArchiveSHA256=h,BuildEvidenceSHA256=proof)

def modern_loader():
    tag="v5.4.23.6"
    api="https://api.github.com/repos/BepInEx/BepInEx/releases/tags/"+tag
    release=json.loads(download(api,4<<20))
    assert release["tag_name"]==tag and not release["draft"] and not release["prerelease"]
    name="BepInEx_win_x86_5.4.23.6.zip"
    asset=next(a for a in release["assets"] if a["name"]==name)
    url="https://github.com/BepInEx/BepInEx/releases/download/"+tag+"/"+name
    assert asset["browser_download_url"]==url and re.fullmatch(r"sha256:[0-9a-f]{64}",asset["digest"])
    raw=download(url,32<<20);assert sha(raw)==asset["digest"].split(":")[1]==MODERN_LOADER_SHA
    payload={n:b for n,b in entries(raw) if n in ("winhttp.dll","doorstop_config.ini",".doorstop_version") or n.startswith("BepInEx/core/")}
    assert {"winhttp.dll","doorstop_config.ini","BepInEx/core/BepInEx.dll"}<=set(payload)
    lic=download("https://raw.githubusercontent.com/BepInEx/BepInEx/"+tag+"/LICENSE",1<<20)
    assert b"Permission is hereby granted" in lic
    payload["BepInEx/core/RA08-BepInEx-LICENSE.txt"]=lic
    for n,b in entries(raw):
        if not n.startswith("BepInEx/core/") and PurePosixPath(n).name.lower().startswith(("license","licence","notice","copying")):
            payload["BepInEx/core/RA08-Upstream-"+PurePosixPath(n).name]=b
    payload["BepInEx/core/RA08-THIRD-PARTY-NOTICES.txt"]=("BepInEx "+tag+" MIT; unmodified public release SHA256 "+sha(raw)+"\nSource: https://github.com/BepInEx/BepInEx/tree/"+tag+"\n").encode()
    print("UNITY_414_MODERN_LOADER",sha(raw),flush=True)
    return payload,sha(raw)

def main():
    out=Path(os.environ["RUNNER_TEMP"])/"unity-legacy";out.mkdir()
    previous=Path(os.environ["CN_UNITY_PREV"])
    with previous.open("rb") as f:
        f.seek(-56,2);size,digest,magic=struct.unpack("<Q32s16s",f.read(56))
        assert magic==b"SERVIDOR2ZIPSHA1" and 0<size<=900<<20
        f.seek(0);head=f.read(previous.stat().st_size-size-56)
        remaining=size;actual=hashlib.sha256()
        while remaining:
            chunk=f.read(min(remaining,1<<20));assert chunk;actual.update(chunk);remaining-=len(chunk)
        assert actual.digest()==digest
    key=b'[{"Arch":"x86","ArchiveSHA256":'
    assert head.count(key)==1
    pins,_=json.JSONDecoder().raw_decode(head[head.index(key):head.index(key)+16384].decode("utf8","replace"))
    assert len(pins)==8
    expected={OLD:OLD_SHA,OLD+"-r14":"46a457c623cb9ccfcee63addb6c71819d1c76b462a86119a98a926b0b95034ec","ra08-mono-x86-corlib-r14":"88738ed7c73441c98790a53261d26b719ef931d7d2741975c1acb71b83e064e9",OLD+"-r15":"1bb26624374603c9d5a70253df3678870b58d3c81afb7ecdc9659f84790a8dc0","ra08-mono-x86-corlib-r15":"31c2d3ab3a41ddb532946ea0c6edb4fa295afdf66689fc9783f26a171452b0f4"}
    extras=[];previousPayload={}
    with zipfile.ZipFile(previous) as z:
        manifest=json.loads(z.read("manifest.json"))["files"]
        for ident,h in expected.items():
            pin=next(p for p in pins if p["ID"]==ident)
            member="unity-ra/"+ident+".zip";raw=z.read(member)
            assert sha(raw)==manifest[member]==pin["ArchiveSHA256"]==h
            (out/(ident+".zip")).write_bytes(raw)
            extras.append(pin);previousPayload[ident]=dict(entries(raw))
    extras.append(build(out,LEGACY,"2017.2.0f3",previousPayload[OLD+"-r15"],True))
    # Exact Windows Mono BCL and Doorstop remain byte-identical to v4.14.
    extras.append(build(out,MODERN,"2021.3.45f1",previousPayload["ra08-mono-x86-corlib-r15"],False,loader_sha=MODERN_LOADER_SHA))
    write_json(out/"pins14.json",extras)
if __name__=="__main__": main()
