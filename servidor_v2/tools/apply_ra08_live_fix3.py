#!/usr/bin/env python3
"""Reproducible RA08 Fix3 source overlay. Run before tests and compilation.
Only enumerated Unity paths are modified. Validate every anchor before writes;
subsequent invocations verify the generated-source SHA-256 receipt.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STAMP='.ra08-fix3-source-state.json'

def one(s,old,new):
    if s.count(old)!=1:raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR:'+old[:70].replace('\n',' '))
    return s.replace(old,new,1)

def preparation(s):
    # RA08 Fix3 is composed over several earlier Unity source generations.
    # Some branches already contain the omission counters; do not insert them twice.
    if ' OmittedReasons map[string]int' not in s:
        s=one(s,' Limited bool \`json:"limited"\`',' Limited bool \`json:"limited"\`\\n OmittedReasons map[string]int \`json:"omitted_reasons,omitempty"\`')
    if 'OmittedReasons:map[string]int{}' not in s:
        s=one(s,'Candidates:len(inv.Units),Units:[]PreparationUnit{}','Candidates:len(inv.Units),OmittedReasons:map[string]int{},Units:[]PreparationUnit{}')

    combined='  if (u.Locale!="en"&&u.Locale!="ja")||!validNodeName(u.Resource)||len(u.Resource)>2048||u.Context==""||len(u.Context)>4096||strings.ContainsRune(u.Context,0)||!validDigest(u.SHA256)||!validPreparationText(u.Text){p.Skipped++;continue}'
    inferred='  if !validNodeName(u.Resource)||len(u.Resource)>2048||u.Context==""||len(u.Context)>4096||strings.ContainsRune(u.Context,0)||!validDigest(u.SHA256)||!validPreparationText(u.Text){p.Skipped++;p.OmittedReasons["text_or_identity"]++;continue}\\n  locale:=preparationLocale(u)\\n  if locale==""{p.Skipped++;p.OmittedReasons["language"]++;continue}'
    if combined in s:
        s=one(s,combined,inferred)
    elif 'locale:=preparationLocale(u)' not in s:
        old_locale='  if u.Locale!="en"&&u.Locale!="ja"{p.Skipped++;p.OmittedReasons["language"]++;continue}'
        old_text='  if !validNodeName(u.Resource)||len(u.Resource)>2048||u.Context==""||len(u.Context)>4096||strings.ContainsRune(u.Context,0)||!validDigest(u.SHA256)||!validPreparationText(u.Text){p.Skipped++;p.OmittedReasons["text_or_identity"]++;continue}'
        if old_locale not in s or old_text not in s:
            raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: preparation locale/text validation')
        s=one(s,old_locale+'\\n'+old_text,old_text+'\\n  locale:=preparationLocale(u)\\n  if locale==""{p.Skipped++;p.OmittedReasons["language"]++;continue}')

    old_unit='PreparationUnit{u.Resource,u.Context,u.Locale,u.Text'
    new_unit='PreparationUnit{u.Resource,u.Context,locale,u.Text'
    if old_unit in s:
        s=one(s,old_unit,new_unit)
    elif new_unit not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: preparation locale assignment')

    old_duplicate='   p.Skipped++;continue\\n  }'
    if old_duplicate in s:
        s=one(s,old_duplicate,'   p.Skipped++;p.OmittedReasons["duplicate"]++;continue\\n  }')
    elif 'p.OmittedReasons["duplicate"]++' not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: duplicate omission count')

    old_budget='{p.Limited=true;p.Skipped++;continue}'
    if old_budget in s:
        s=one(s,old_budget,'{p.Limited=true;p.Skipped++;p.OmittedReasons["budget"]++;continue}')
    elif 'p.OmittedReasons["budget"]++' not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: budget omission count')

    report_anchor=' data,e:=readPreparationFile(filepath.Join(stage,"translation-status-v1.json"),8192);'
    if report_anchor in s and 'preparationOmissions(p)' not in s:
        s=one(s,report_anchor,' out+=preparationOmissions(p)\\n'+report_anchor)
    elif report_anchor not in s and 'preparationOmissions(p)' not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: preparation omission report')

    old_status='   StartupReleased bool \`json:"startup_released"\`'
    if old_status in s and '   Scanned int \`json:"scanned"\`' not in s:
        s=one(s,old_status,old_status+'\\n   Scanned int \`json:"scanned"\`\\n   CaptureErrors int \`json:"capture_errors"\`\\n   LanguageExcluded int \`json:"language_excluded"\`\\n   SensitiveExcluded int \`json:"sensitive_excluded"\`\\n   ElapsedMS int \`json:"elapsed_ms"\`')

    old_fields='[]int{n.Observed,n.Applied,n.Excluded,n.FontRejected,n.Errors}'
    new_fields='[]int{n.Observed,n.Applied,n.Excluded,n.FontRejected,n.Errors,n.Scanned,n.CaptureErrors,n.LanguageExcluded,n.SensitiveExcluded,n.ElapsedMS}'
    if old_fields in s:
        s=one(s,old_fields,new_fields)
    elif new_fields not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: presentation counters')

    old_summary=' }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}'
    new_summary='  out+=fmt.Sprintf("\\r\\n[UNITY_RA_CAPTURE_LAST_REPORT] vistos: %d | captura: %d | idioma: %d | privados: %d | tiempo observado ms: %d",n.Scanned,n.CaptureErrors,n.LanguageExcluded,n.SensitiveExcluded,n.ElapsedMS)\\n }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}'
    if old_summary in s:
        s=one(s,old_summary,new_summary)
    elif 'UNITY_RA_CAPTURE_LAST_REPORT' not in s:
        raise RuntimeError('RA08_FIX3_SOURCE_ANCHOR: presentation capture report')
    return s

def deployment(s):
    s=one(s,'const deploymentDir="UnityRA"','const deploymentDir="IA Traductora"')
    s=one(s,'func DeploymentExists(exe string)(bool,error){','func DeploymentExists(exe string)(bool,error){\n if e:=guardLegacyStage(filepath.Dir(exe));e!=nil{return false,e}')
    s=one(s,'func ReadDeploymentID(exe string)(string,error){','func ReadDeploymentID(exe string)(string,error){\n if e:=guardLegacyStage(filepath.Dir(exe));e!=nil{return "",e}')
    return s

def worker(s):
    s=one(s,'from pathlib import Path','from pathlib import Path\nfrom unity_ra_sidecar import select_sidecar')
    s=one(s,'    side = exe.parent / "UnityRA"','    side = select_sidecar(exe.parent, physical)')
    s=one(s,'        canonical_side = canonical_exe.parent / "UnityRA"','        canonical_side = canonical_exe.parent / side.name')
    s=one(s,'set(raw) != expected or raw["schema"] != PLAN_SCHEMA','(set(raw) - {"omitted_reasons"}) != expected or raw["schema"] != PLAN_SCHEMA')
    s=one(s,'    units = [read_unit(row) for row in rows]','    reasons=raw.get("omitted_reasons")\n    if reasons is not None:\n        if not isinstance(reasons,dict) or not set(reasons)<={"language","text_or_identity","duplicate","budget"} or any(type(v) is not int or v<0 for v in reasons.values()) or sum(reasons.values())!=raw["skipped"]:\n            fail("PLAN_OMISSION_COUNTS")\n    units = [read_unit(row) for row in rows]')
    s=one(s,'        if not isinstance(data,dict) or set(data)!={"backend","startup_released",*fields}:','        optional={"scanned","capture_errors","language_excluded","sensitive_excluded","elapsed_ms"}\n        if not isinstance(data,dict) or set(data)-optional!={"backend","startup_released",*fields}:')
    s=one(s,'        if any(type(data[f]) is not int or not 0<=data[f]<=2147483647 for f in fields):','        fields=(*fields,*(sorted(set(data)&optional)))\n        if any(type(data[f]) is not int or not 0<=data[f]<=2147483647 for f in fields):')
    return one(s,'any(data[f]<self.presentation[f] for f in fields)','any(data[f]<self.presentation.get(f,0) for f in fields)')

def presentation(s):
    s=one(s,'            if(known=="en"&&Identity.Latin(original)&&!Identity.Han(original))return "en";\n            return null;','            if(known=="en"&&Identity.Latin(original)&&!Identity.Han(original))return "en";\n            return SourceLanguage.Infer(original);')
    s=one(s,'        [DataMember(Name="startup_released")] public bool StartupReleased;','        [DataMember(Name="startup_released")] public bool StartupReleased;\n        [DataMember(Name="scanned")] public int Scanned;\n        [DataMember(Name="capture_errors")] public int CaptureErrors;\n        [DataMember(Name="language_excluded")] public int LanguageExcluded;\n        [DataMember(Name="sensitive_excluded")] public int SensitiveExcluded;\n        [DataMember(Name="elapsed_ms")] public int ElapsedMS;')
    s=one(s,'        readonly string declaredLocale;','        string declaredLocale;\n        public string SourceLocale{get{return declaredLocale;}}\n        public int LanguageExcluded{get;private set;}\n        public int SensitiveExcluded{get;private set;}\n        public void ChangeLocale(string locale){if(locale!="auto"&&locale!="en"&&locale!="ja")return;RestoreAll();declaredLocale=locale;}')
    s=one(s,'states.Remove(id);Excluded++;return;','states.Remove(id);Excluded++;SensitiveExcluded++;return;')
    s=one(s,'if(locale==null){Excluded++;return;}','if(locale==null){Excluded++;LanguageExcluded++;return;}')
    s=one(s,'if(entry.Terminal||!StartupReleased)return;','// Ready text must not wait for the background preparation queue.\n                if(entry.Terminal)return;')
    return one(s,'Errors=Errors,StartupReleased=StartupReleased','Errors=Errors,LanguageExcluded=LanguageExcluded,SensitiveExcluded=SensitiveExcluded,StartupReleased=StartupReleased')

def bridge(s):
    s=one(s,'        [DataMember(Name="state")] public string State;','        [DataMember(Name="state")] public string State;\n        [DataMember(Name="prepared")] public int Prepared;\n        [DataMember(Name="cache_hits")] public int CacheHits;\n        [DataMember(Name="rejected")] public int Rejected;\n        [DataMember(Name="pending")] public int Pending;\n        [DataMember(Name="initial_total")] public int InitialTotal;\n        [DataMember(Name="initial_pending")] public int InitialPending;')
    s=one(s,'        string revision="";','        string revision="";\n        WorkerView view=new WorkerView();\n        DateTime statusAt=DateTime.MinValue;\n        public WorkerView Snapshot{get{lock(sync){var v=view.Copy();v.Connected=connected;v.AgeSeconds=statusAt==DateTime.MinValue?-1:(DateTime.UtcNow-statusAt).TotalSeconds;return v;}}}\n        void Stage(string stage){lock(sync)view.State=stage;}')
    s=one(s,'var side=Path.Combine(Path.GetDirectoryName(exe),"UnityRA");','var side=InstallFolder.Resolve(Path.GetDirectoryName(exe));')
    s=one(s,'                worker=Process.Start(info);','                Stage("Iniciando OPUS");\n                worker=Process.Start(info);')
    s=one(s,'                var descriptorPath=Path.Combine(side,"session-"+nonce+".json");','                Stage("Esperando conexion local");\n                var descriptorPath=Path.Combine(side,"session-"+nonce+".json");')
    s=one(s,'connected=true;released=released||status.Released;nextStatus=DateTime.UtcNow.AddMilliseconds(500);','connected=true;released=released||status.Released;nextStatus=DateTime.UtcNow.AddMilliseconds(500);\n                                lock(sync){view=new WorkerView{State=status.State,Connected=true,Prepared=status.Prepared,CacheHits=status.CacheHits,Rejected=status.Rejected,Pending=status.Pending,InitialTotal=status.InitialTotal,InitialPending=status.InitialPending};statusAt=DateTime.UtcNow;}')
    s=one(s,'nextPresentation=DateTime.UtcNow.AddSeconds(5);','nextPresentation=DateTime.UtcNow.AddSeconds(1);')
    return one(s,'catch(Exception){log("RA06_LOCAL_BRIDGE_UNAVAILABLE");}','catch(Exception){Stage("Error de conexion: consultar Estado IA Traductora");log("RA06_LOCAL_BRIDGE_UNAVAILABLE");}')

SESSION=r'''    internal sealed class UnitySession : IDisposable
    {
        readonly LocalBridge bridge;
        readonly Presentation presentation;
        readonly Stopwatch elapsed=Stopwatch.StartNew();
        readonly SurfaceScanner scanner=new SurfaceScanner();
        readonly Action<string> log;
        readonly string backend;
        readonly Action<string> persistLocale;
#if RA_LIVE_HUD && !RA_IL2CPP
        readonly LiveHud hud=new LiveHud();
#endif
        List<ISurface> batch=new List<ISurface>();
        int cursor,tickErrors;
        double nextScan,nextReport;
        bool disposed;
        public UnitySession(string backend,string locale,Action<string> report,Action<string> persist=null)
        {
            log=report??(_=>{});this.backend=backend;persistLocale=persist;
            string exe;using(var self=Process.GetCurrentProcess())exe=self.MainModule.FileName;
            bridge=new LocalBridge(exe,backend,log);
            presentation=new Presentation(bridge,()=>elapsed.Elapsed.TotalSeconds,locale);
        }
        public void Tick()
        {
            if(disposed)return;
            double now=elapsed.Elapsed.TotalSeconds;
            try
            {
                if(cursor>=batch.Count&&now>=nextScan)
                {batch=scanner.Scan();cursor=0;nextScan=now+1;presentation.Prune(now);}
                var frame=Stopwatch.StartNew();int count=0;
                while(cursor<batch.Count&&count++<48&&frame.Elapsed.TotalMilliseconds<2)presentation.Observe(batch[cursor++]);
            }
            catch(Exception){tickErrors++;}
            finally
            {
                if(now>=nextReport)
                {
                    var stats=presentation.Stats(backend);
                    stats.Scanned=scanner.Scanned;stats.CaptureErrors=scanner.Errors+tickErrors;
                    stats.ElapsedMS=(int)Math.Min(int.MaxValue,Math.Max(0,now*1000));
                    bridge.Report(stats);log(presentation.Summary()+" | scanned="+stats.Scanned+" | capture_errors="+stats.CaptureErrors);nextReport=now+1;
                }
            }
        }
        void SelectLocale(string value)
        {
            presentation.ChangeLocale(value);
            try{if(persistLocale!=null)persistLocale(value);}catch(Exception){log("RA08_LOCALE_SAVE_FAILED");}
        }
        public void DrawHUD()
        {
#if RA_LIVE_HUD && !RA_IL2CPP
            if(disposed)return;
            hud.Draw(new HudView{Worker=bridge.Snapshot,Elapsed=elapsed.Elapsed.TotalSeconds,StartupReleased=presentation.StartupReleased,
                Observed=presentation.Observed,Applied=presentation.Applied,Excluded=presentation.Excluded,FontRejected=presentation.FontRejected,
                Errors=presentation.Errors,Scanned=scanner.Scanned,CaptureErrors=scanner.Errors+tickErrors,Locale=presentation.SourceLocale},SelectLocale);
#endif
        }
        public void Dispose(){if(disposed)return;disposed=true;presentation.RestoreAll();bridge.Dispose();}
    }
}
'''

def surfaces(s):
    start=s.index('    internal sealed class SurfaceScanner')
    end=s.index('#if RA_NGUI && !RA_IL2CPP\n    // NGUI',start)
    scanner=s[start:end]
    scanner=one(scanner,'        const int PerKind=1024;','        const int PerKind=1024;\n        public int Scanned{get;private set;}\n        public int Errors{get;private set;}')
    scanner=one(scanner,'if(!protection.Refresh())return result;','if(!protection.Refresh()){Errors++;return result;}')
    scanner=scanner.replace('catch(Exception){}','catch(Exception){Errors++;}')
    scanner=one(scanner,'            return result;','            Scanned=(int)Math.Min(int.MaxValue,(long)Scanned+result.Count);\n#if RA_REFLECT_UI && !RA_IL2CPP\n            Errors=(int)Math.Min(int.MaxValue,(long)Errors+ReflectionUI.TakeErrors());\n#endif\n            return result;')
    s=s[:start]+scanner+s[end:]
    return s[:s.index('    internal sealed class UnitySession : IDisposable')]+SESSION

def mono(s):
    s=one(s,'"0.8.0"','"0.8.3"')
    s=one(s,'var locale=Config.Bind','var setting=Config.Bind')
    s=one(s,'does not guess arbitrary Latin/Han text.").Value;','uses conservative English hints and kana; set en/ja when needed.");')
    s=one(s,'session=new UnitySession("Mono",locale,s=>Logger.LogInfo(s));','UnityEngine.Object.DontDestroyOnLoad(gameObject);\n                session=new UnitySession("Mono",setting.Value,s=>Logger.LogInfo(s),value=>setting.Value=value);')
    return one(s,'        void OnDestroy()','        bool hudError;\n        void OnGUI(){if(session!=null)try{session.DrawHUD();}catch(Exception){if(!hudError){hudError=true;Logger.LogWarning("RA08_HUD_DRAW_FAILED");}}}\n        void OnDestroy()')

def props(s):
    return one(s,'  <ItemGroup>','  <PropertyGroup Condition="\'$(EnableLiveHud)\'==\'true\'"><DefineConstants>$(DefineConstants);RA_LIVE_HUD</DefineConstants></PropertyGroup>\n  <ItemGroup>\n    <Reference Include="UnityEngine.IMGUIModule" Condition="\'$(EnableLiveHud)\'==\'true\'"><HintPath>$(GameReferences)/UnityEngine.IMGUIModule.dll</HintPath><Private>false</Private></Reference>')

def build(s):
    s=one(s,'"-p:EnableReflectionUI=true",','"-p:EnableReflectionUI=true","-p:EnableLiveHud=true",')
    return one(s,'("UnityEngine.CoreModule.dll","UnityEngine.TextRenderingModule.dll")','("UnityEngine.CoreModule.dll","UnityEngine.TextRenderingModule.dll","UnityEngine.IMGUIModule.dll")')

def core_tests(s):
    s=one(s,'now=24.99;p.Observe(s);Check(s.Text=="Start"&&s.Writes==0,"gate early");','now=1;p.Observe(s);Check(s.Text=="Empezar"&&s.Writes==1&&!p.StartupReleased,"ready text during preparation");')
    s=one(s,'p.Observe(new Surface());Check(b.Requests.Count==0,"unknown Latin");','p.Observe(new Surface{Text="Alice"});Check(b.Requests.Count==0,"unknown Latin proper name");')
    s=one(s,'static void Main(){Recovery();','static void Main(){Fix3Contracts.Run();Recovery();')
    return one(s,'        NativeSurfaceTests.Run();','        NativeSurfaceTests.Run();\n#if RA_LIVE_HUD && !RA_IL2CPP\n        LiveHudTests.Run();\n#endif')

def contracts_project(s):
    return one(s,'<Compile Include="Program.cs"/>','<Compile Include="Program.cs"/><Compile Include="Fix3Contracts.cs"/>')

def shims_project(s):
    return one(s,'  <ItemGroup>','  <PropertyGroup Condition="\'$(Backend)\'!=\'IL2CPP\'"><DefineConstants>$(DefineConstants);RA_LIVE_HUD</DefineConstants></PropertyGroup>\n  <ItemGroup>\n    <Compile Include="Fix3Contracts.cs"/><Compile Include="LiveHudShims.cs"/><Compile Include="LiveHudTests.cs"/>')

def api_shims(s):
    return one(s,'        public int GetInstanceID(){return id;}','        public int GetInstanceID(){return id;}\n        public static void DontDestroyOnLoad(Object value){}')

def probe(s):
    return one(s,'side=root/"UnityRA";side.mkdir()','side=root/"IA Traductora";side.mkdir()')

TRANSFORMS={
 'unity_ra/preparation.go':preparation,
 'unity_ra/deployment.go':deployment,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/LocalBridge.cs':bridge,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'unity_ra_native/NativeProfile.props':props,
 'tools/build_unity_ra08.py':build,
 'tools/probe_unity_ra07_package.py':probe,
 'unity_ra_native/tests/Program.cs':core_tests,
 'unity_ra_native/tests/Contracts.csproj':contracts_project,
 'unity_ra_native/tests/NativeShims.csproj':shims_project,
 'unity_ra_native/tests/UnityApiShims.cs':api_shims,
}

def digest(b):return hashlib.sha256(b).hexdigest()

def apply(root=ROOT):
    stamp=root/STAMP
    if stamp.exists():
        expected=json.loads(stamp.read_text('utf-8'))
        if set(expected)!=set(TRANSFORMS) or any(digest((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError('RA08_FIX3_GENERATED_SOURCE_CHANGED')
        print('RA08_FIX3_SOURCE_OVERLAY_VERIFIED')
        return
    updates={}
    for path,transform in TRANSFORMS.items():
        source=(root/path).read_text('utf-8')
        try:result=transform(source)
        except Exception as error:raise RuntimeError('RA08_FIX3_PATCH_FAILED:'+path) from error
        if result==source:raise RuntimeError('RA08_FIX3_NO_CHANGE:'+path)
        updates[path]=result.encode('utf-8')
    for path,raw in updates.items():
        target=root/path;temp=target.with_name(target.name+'.ra08-fix3-tmp')
        with temp.open('xb') as f:f.write(raw)
        os.replace(temp,target)
    stamp.write_text(json.dumps({p:digest(b) for p,b in updates.items()},sort_keys=True),'utf-8')
    print('RA08_FIX3_SOURCE_OVERLAY_APPLIED',len(updates))
if __name__=='__main__':apply()
