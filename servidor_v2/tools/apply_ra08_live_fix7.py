#!/usr/bin/env python3
"""Compose verified Unity fixes with bounded capture and existing game fonts."""
import re
import apply_ra08_live_fix6 as previous
base=previous.base

def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX7_ANCHOR:'+a[:100].replace('\n',' '))
    return s.replace(a,b,1)

VERSIONS=r'''var experimentalVersion=regexp.MustCompile(`^(2019\.4|202[0-3]\.[0-9]{1,3})\.[0-9]{1,5}[fbp][0-9]{1,5}$`)
var experimentalUnity6Version=regexp.MustCompile(`^6000\.[0-9]{1,3}\.[0-9]{1,5}[fbp][0-9]{1,5}$`)
// This authorizes an experimental attempt, not compatibility certification.
// Keep backend, architecture, hash and installation ownership checks intact.
func experimentalReportVersion(r Report)bool{
 if r.Backend!="Mono"||(r.Architecture!="x86"&&r.Architecture!="x64"){return false}
 if r.Family=="modern"{return experimentalVersion.MatchString(r.Version)}
 return r.Family=="unity-6-and-later"&&r.Architecture=="x64"&&experimentalUnity6Version.MatchString(r.Version)
}
'''
def experimental(s):
    start=s.index('var experimentalVersion=');end=s.index('type experimentalBuild',start)
    if 'func experimentalReportVersion' not in s[start:end]:raise RuntimeError('RA08_FIX7_VERSION_REGION')
    return s[:start]+VERSIONS+'\n'+s[end:]

def experimental_tests(s):
    s=one(s,'"2021.3.0b1","2023.2.0f1"','"2021.3.0a1","2024.2.0f1"')
    return s

def unity6_tests(s):
    return one(s,'"6000.0.85f1","6000.3.18f1","6000.3.17b1","6000.4.0f1"',
        '"7000.0.1f1","6000.3.17a1","6000.3.invalid",""')

def bundle(s):
    pattern=r'var unity6PaddingRevision=regexp\.MustCompile\([^\n]+\)'
    if len(re.findall(pattern,s))!=1:raise RuntimeError('RA08_FIX7_BUNDLE_VERSION')
    replacement='var unity6PaddingRevision=regexp.MustCompile(`^(202[0-3]|6000)\\.[0-9]{1,3}\\.[0-9]{1,5}[fbp][0-9]{1,5}$`)'
    return re.sub(pattern,lambda m:replacement,s,count=1)

def bundle_tests(s):
    return one(s,'[]string{"2021.3.1f1","0.0.0","unknown"}',
        '[]string{"2018.4.1f1","0.0.0","unknown"}')

def rejection(s):
    return one(s,'"controls":true,"incomplete":true,"model":true',
        '"controls":true,"incomplete":true,"model":true,"model_error":true,"model_shape":true,"surface":true,"initialization":true')

def fonts(s):
    s=one(s,'public static int Count{get{return attached.Count;}}','public static int Count{get{return attached.Count+NativeGameFonts.Count;}}')
    s=one(s,'            long key=((long)unity.GetInstanceID()<<16)|(long)ch;',
        '            if(NativeGameFonts.Ensure(font,ch))return true;\n            long key=((long)unity.GetInstanceID()<<16)|(long)ch;')
    return one(s,'public static void Release(){attached.Release();failed.Clear();}',
        'public static void Release(){NativeGameFonts.Release();attached.Release();failed.Clear();}')

def hooks(s):
    s=one(s,'t.GetProperties(BindingFlags.Public|BindingFlags.Instance)',
        't.GetProperties(BindingFlags.Public|BindingFlags.Instance|BindingFlags.DeclaredOnly)')
    s=one(s,'t.GetMethods(BindingFlags.Public|BindingFlags.Instance)',
        't.GetMethods(BindingFlags.Public|BindingFlags.Instance|BindingFlags.DeclaredOnly)')
    s=one(s,'t.GetMethods(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance)',
        't.GetMethods(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.DeclaredOnly)')
    s=one(s,'public static void Drain(Action<Component> visit)',
        'public static void Drain(Action<Component> visit,Func<bool> withinBudget=null)')
    s=one(s,'int count=Math.Min(pending.Count,128);','int count=Math.Min(pending.Count,16);')
    return one(s,'while(count-->0)','while(count-->0&&(withinBudget==null||withinBudget()))')

def cadence(s):
    return one(s,'        public int Passes {get;private set;}',
        '        public int Passes {get;private set;}\n        public bool PreferNotifications {get{return (Passes&1)==1;}}')

def cadence_tests(s):
    s=one(s,'var cadence=new CaptureCadence();int count=0;',
        'var cadence=new CaptureCadence();int count=0,notificationTurns=0,periodicTurns=0;')
    s=one(s,'for(int i=0;i<600;i++)if(cadence.Begin(i/60.0))count++;',
        'for(int i=0;i<600;i++)if(cadence.Begin(i/60.0)){count++;if(cadence.PreferNotifications)notificationTurns++;else periodicTurns++;}')
    return one(s,'Check(count==200&&cadence.Passes==200,"capture_every_frame");',
        'Check(count==200&&cadence.Passes==200,"capture_every_frame");\n        Check(notificationTurns==100&&periodicTurns==100,"capture_path_starvation");')

def surfaces(s):
    s=one(s,'public void ProcessChanges(Presentation presentation)',
        'public void ProcessChanges(Presentation presentation,Stopwatch frame)')
    s=one(s,'if(!NativeWriteHooks.HasPending)return;',
        'if(!NativeWriteHooks.HasPending||frame.Elapsed.TotalMilliseconds>=1)return;')
    # The protection refresh cannot be interrupted. Once it succeeds, process
    # at least one queued component rather than refresh and defer forever.
    s=one(s,'            NativeWriteHooks.Drain(c=>{',
        '            int processed=0;\n            NativeWriteHooks.Drain(c=>{\n                processed++;')
    s=one(s,'presentation.Observe(surface);}\n            });',
        'presentation.Observe(surface);}\n            },()=>processed==0||frame.Elapsed.TotalMilliseconds<2);')
    s=one(s,'        double nextScan,nextReport,nextHooks;',
        '        double nextScan,nextReport,nextHooks,nextLog;\n        readonly CaptureCadence capture=new CaptureCadence();')
    s=one(s,'            double now=elapsed.Elapsed.TotalSeconds;\n            try',
        '            double now=elapsed.Elapsed.TotalSeconds;\n            if(!capture.Begin(now))return;\n            var frame=Stopwatch.StartNew();\n            try')
    s=one(s,'nextHooks=now+2','nextHooks=now+5')
    # Alternate preferred paths so heavy write traffic cannot indefinitely
    # starve completion of already queued translations in the periodic batch.
    s=one(s,'scanner.ProcessChanges(presentation);',
        'if(capture.PreferNotifications)scanner.ProcessChanges(presentation,frame);')
    s=one(s,'if(cursor>=batch.Count&&now>=nextScan)',
        'if(cursor>=batch.Count&&now>=nextScan&&frame.Elapsed.TotalMilliseconds<2)')
    s=one(s,'var frame=Stopwatch.StartNew();int count=0;','int count=0;')
    s=one(s,'stats.RenderChecks=RevealLease.RenderChecks;',
        'stats.RenderChecks=RevealLease.RenderChecks;stats.CapturePasses=capture.Passes;stats.CaptureMaxUS=capture.MaxMicroseconds;')
    s=one(s,'                if(now>=nextReport)',
        '                capture.Record(frame.Elapsed.TotalMilliseconds);\n                if(now>=nextReport)')
    return one(s,'bridge.Report(stats);log(presentation.Summary()+" | scanned="+stats.Scanned+" | capture_errors="+stats.CaptureErrors);nextReport=now+1;',
        'bridge.Report(stats);if(now>=nextLog){log(presentation.Summary()+" | scanned="+stats.Scanned+" | capture_errors="+stats.CaptureErrors);nextLog=now+5;}nextReport=now+1;')

def presentation(s):
    return one(s,'[DataMember(Name="render_checks")] public int RenderChecks;',
        '[DataMember(Name="render_checks")] public int RenderChecks;\n        [DataMember(Name="capture_passes")] public int CapturePasses;\n        [DataMember(Name="capture_max_us")] public int CaptureMaxUS;')

def worker(s):
    return one(s,'"hook_events","font_fallbacks","render_checks"}',
        '"hook_events","font_fallbacks","render_checks","capture_passes","capture_max_us"}')

def preparation(s):
    s=one(s,'   RenderChecks int `json:"render_checks"`',
        '   RenderChecks int `json:"render_checks"`\n   CapturePasses int `json:"capture_passes"`\n   CaptureMaxUS int `json:"capture_max_us"`')
    s=one(s,'n.FontFallbacks,n.RenderChecks}',
        'n.FontFallbacks,n.RenderChecks,n.CapturePasses,n.CaptureMaxUS}')
    return one(s,' }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}',
        '  out+=fmt.Sprintf("\\r\\n[UNITY_RA_PERFORMANCE_LAST_REPORT] pasadas de captura: %d | maximo observado us: %d",n.CapturePasses,n.CaptureMaxUS)\n }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}')

RESOURCES='''public static class Resources{
        public static readonly Dictionary<string,Object> TestResources=new Dictionary<string,Object>();
        public static Object Load(string path,Type type){Object value;return TestResources.TryGetValue(path,out value)&&type.IsInstanceOfType(value)?value:null;}
        public static Object[] FindObjectsOfTypeAll(Type t){return Object.FindObjectsOfType(t);}
    }'''
FONT='''public class TMP_FontAsset:UnityEngine.Object{
        public bool Allow=true,AsciiOnly;public string Extra="";
        public List<TMP_FontAsset> fallbackFontAssetTable{get;set;}
        public bool HasCharacter(int c){return (Allow&&(!AsciiOnly||c<128))||Extra.IndexOf((char)c)>=0;}
        public bool HasCharacter(char c,bool searchFallbacks,bool tryAddCharacter){
            if(HasCharacter((int)c))return true;
            if(searchFallbacks&&fallbackFontAssetTable!=null)foreach(var f in fallbackFontAssetTable)if(f.HasCharacter((int)c))return true;
            return false;
        }
    }'''
def shims(s):
    s=one(s,'public static class Resources{public static Object[] FindObjectsOfTypeAll(Type t){return Object.FindObjectsOfType(t);}}',RESOURCES)
    s=one(s,'public class TMP_FontAsset:UnityEngine.Object{public bool Allow=true;public bool HasCharacter(int c){return Allow;}}',FONT)
    s=one(s,'    public class TMP_InputField:',
        '    public class TextMeshProUGUI:TMP_Text{public void GenerateTextMesh(){}}\n    public class TextMeshPro:TMP_Text{public void GenerateTextMesh(){}}\n    public class TMP_InputField:')
    return s

def native_tests(s):
    return one(s,'finally{NativeFontFallback.Release();UnityEngine.Resources.TestResources.Clear();}',
        'finally{NativeFontFallback.Release();UnityEngine.Resources.TestResources.Clear();UnityEngine.Object.All.Remove(primary);UnityEngine.Object.All.Remove(fallback);}')
def project(s):return one(s,'<Compile Include="Fix6Contracts.cs"/>','<Compile Include="Fix6Contracts.cs"/><Compile Include="Fix7Contracts.cs"/>')
def native_project(s):return one(project(s),'<Compile Include="HookApiShims.cs"/>','<Compile Include="HookApiShims.cs"/><Compile Include="NativeFix7Tests.cs"/>')
def program(s):return one(s,'static void Main(){','static void Main(){Fix7Contracts.Run();')
def mono(s):return one(s,'"0.8.6"','"0.8.7"')

EXTRA={
 'unity_ra/experimental.go':experimental,
 'unity_ra/experimental_test.go':experimental_tests,
 'unity_ra/unity6_report_test.go':unity6_tests,
 'unity_ra/bundle.go':bundle,
 'unity_ra/bundle_unity6_test.go':bundle_tests,
 'unity_ra/rejection_details.go':rejection,
 'unity_ra/preparation.go':preparation,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/CaptureCadence.cs':cadence,
 'unity_ra_native/unity/NativeFontFallback.cs':fonts,
 'unity_ra_native/unity/NativeWriteHooks.cs':hooks,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'unity_ra_native/tests/UnityApiShims.cs':shims,
 'unity_ra_native/tests/NativeFix7Tests.cs':native_tests,
 'unity_ra_native/tests/Fix7Contracts.cs':cadence_tests,
 'unity_ra_native/tests/Contracts.csproj':project,
 'unity_ra_native/tests/NativeShims.csproj':native_project,
 'unity_ra_native/tests/Program.cs':program,
}

def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old_stamp=base.STAMP
    base.STAMP='.ra08-fix7-source-state.json'
    try:
        for changes in (previous.previous.prior.EXTRA,previous.previous.EXTRA,previous.EXTRA,EXTRA):
            for path,after in changes.items():
                before=base.TRANSFORMS.get(path,lambda s:s)
                base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        base.apply(root)
    finally:
        base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old_stamp
if __name__=='__main__':apply()
