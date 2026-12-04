#!/usr/bin/env python3
"""Fix8: incremental discovery, retained replies and useful runtime preparation."""
import apply_ra08_live_fix7 as prior
base=prior.base

def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX8_ANCHOR:'+a[:110].replace('\n',' '))
    return s.replace(a,b,1)

def reflection(s):
    start=s.index('        static Type Find(string name)')
    end=s.index('        public static bool ProtectInputs',start)
    s=s[:start]+'''        static Type Find(string name)
        {
            var t=RuntimeObjectIndex.Known(name);
            if(t!=null&&!typeof(Component).IsAssignableFrom(t))throw new InvalidOperationException("TEXT_API_NOT_COMPONENT");
            return t;
        }
'''+s[end:]
    s=one(s,'            known.Clear();assemblies=AppDomain.CurrentDomain.GetAssemblies();','            if(!RuntimeObjectIndex.Ready)return false;')
    s=one(s,'var items=Resources.FindObjectsOfTypeAll(t);','var items=RuntimeObjectIndex.Inputs(t);')
    return one(s,'var all=UnityEngine.Object.FindObjectsOfType(t);','var all=RuntimeObjectIndex.Texts(t);')

def hooks(s):
    s=one(s,'        static int mainThread;','''        static int mainThread;
        static volatile bool installDirty=true;
        static bool listening;
        static void AssemblyLoaded(object sender,AssemblyLoadEventArgs args){installDirty=true;}
''')
    s=one(s,'            if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;\n            try','''            if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;
            if(!listening){AppDomain.CurrentDomain.AssemblyLoad+=AssemblyLoaded;listening=true;}
            if(!installDirty)return;
            installDirty=false;
            try''')
    s=one(s,'"TMPro.TextMeshProUGUI","TMPro.TextMeshPro"}','"TMPro.TextMeshProUGUI","TMPro.TextMeshPro","UnityEngine.UI.InputField","TMPro.TMP_InputField"}')
    s=one(s,'                    foreach(var p in t.GetProperties','''                    bool inputType=name.EndsWith("InputField",StringComparison.Ordinal);
                    foreach(var lifecycle in t.GetMethods(BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.DeclaredOnly))
                        if((lifecycle.Name=="OnEnable"||lifecycle.Name=="Awake")&&lifecycle.ReturnType==typeof(void)&&lifecycle.GetParameters().Length==0&&!lifecycle.ContainsGenericParameters&&lifecycle.GetMethodBody()!=null)candidates[lifecycle]=3;
                    foreach(var p in t.GetProperties''')
    s=one(s,'                        if(p.Name=="text"&&p.PropertyType==typeof(string))','''                        if(inputType)
                        {
                            if((p.Name=="textComponent"||p.Name=="placeholder")&&typeof(Component).IsAssignableFrom(p.PropertyType))candidates[method]=3;
                            continue;
                        }
                        if(p.Name=="text"&&p.PropertyType==typeof(string))''')
    s=one(s,'                    foreach(var render in t.GetMethods','                    if(inputType)continue;\n                    foreach(var render in t.GetMethods')
    s=one(s,'                    if(pair.Value==2)harmony.Patch','                    if(pair.Value==3)harmony.Patch(pair.Key,postfix:new HarmonyMethod(Hook("LifecyclePostfix")));\n                    else if(pair.Value==2)harmony.Patch')
    s=one(s,'                Errors++;\n                try{harmony.UnpatchSelf();patched.Clear();}','                installDirty=true;Errors++;\n                try{harmony.UnpatchSelf();patched.Clear();}')
    s=one(s,'        static void RenderPrefix(object __instance)','''        static void LifecyclePostfix(object __instance)
        {
#if RA_REFLECT_UI
            if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;
            try
            {
                var c=__instance as Component;if(c==null)return;
                RuntimeObjectIndex.Track(c);
                if(RuntimeObjectIndex.IsText(c))TextPostfix(c);
            }catch(Exception){Errors++;}
#endif
        }
        static void RenderPrefix(object __instance)''')
    s=one(s,'                Events++;','''#if RA_REFLECT_UI
                RuntimeObjectIndex.Track(c);
#endif
                Events++;''')
    return one(s,'            patched.Clear();pending.Clear();queued.Clear();','''            patched.Clear();pending.Clear();queued.Clear();
            if(listening){AppDomain.CurrentDomain.AssemblyLoad-=AssemblyLoaded;listening=false;}
            installDirty=true;
#if RA_REFLECT_UI
            RuntimeObjectIndex.Reset();
#endif''')

def surfaces(s):
    s=one(s,'var a=UnityEngine.Object.FindObjectsOfType<TextMesh>();int start=Begin("textmesh",a.Length);','''#if RA_REFLECT_UI && !RA_IL2CPP
                var a=RuntimeObjectIndex.Texts<TextMesh>();
#else
                var a=UnityEngine.Object.FindObjectsOfType<TextMesh>();
#endif
                int start=Begin("textmesh",a.Length);''')
    s=one(s,'            var result=new List<ISurface>();','''            var result=new List<ISurface>();
#if RA_REFLECT_UI && !RA_IL2CPP
            if(!RuntimeObjectIndex.Ready)return result;
#endif''')
    s=one(s,'if(!NativeWriteHooks.HasPending||frame.Elapsed.TotalMilliseconds>=1)return;','if(!NativeWriteHooks.HasPending||!RuntimeObjectIndex.Ready||frame.Elapsed.TotalMilliseconds>=1)return;')
    s=one(s,'        readonly CaptureCadence capture=new CaptureCadence();','''        readonly CaptureCadence capture=new CaptureCadence();
        int steadyMaxUS,overBudgetPasses,hooksMaxUS;
''')
    s=one(s,'            if(!capture.Begin(now))return;','''#if RA_REFLECT_UI && !RA_IL2CPP
            RuntimeObjectIndex.Step();
#endif
            if(!capture.Begin(now))return;''')
    s=one(s,'if(now>=nextHooks){NativeWriteHooks.Install();nextHooks=now+5;}','''if(now>=nextHooks)
                {
                    var hookWatch=Stopwatch.StartNew();NativeWriteHooks.Install();
                    hooksMaxUS=Math.Max(hooksMaxUS,(int)Math.Min(int.MaxValue,hookWatch.Elapsed.TotalMilliseconds*1000));
                    nextHooks=now+5;
                    frame.Restart();
                }''')
    s=one(s,'                if(cursor>=batch.Count&&now>=nextScan&&frame.Elapsed.TotalMilliseconds<2)','''                scanner.PumpPending(presentation,()=>frame.Elapsed.TotalMilliseconds<2);
                if(cursor>=batch.Count&&now>=nextScan&&frame.Elapsed.TotalMilliseconds<2)''')
    s=one(s,'                capture.Record(frame.Elapsed.TotalMilliseconds);','''                capture.Record(frame.Elapsed.TotalMilliseconds);
                var measuredUS=(int)Math.Min(int.MaxValue,frame.Elapsed.TotalMilliseconds*1000);
                steadyMaxUS=Math.Max(steadyMaxUS,measuredUS);
                if(measuredUS>4000&&overBudgetPasses<int.MaxValue)overBudgetPasses++;''')
    s=one(s,'stats.CapturePasses=capture.Passes;stats.CaptureMaxUS=capture.MaxMicroseconds;','''stats.CapturePasses=capture.Passes;stats.CaptureMaxUS=capture.MaxMicroseconds;
                    stats.CaptureOverBudget=overBudgetPasses;stats.CaptureSteadyMaxUS=steadyMaxUS;stats.HookInstallMaxUS=hooksMaxUS;
#if RA_REFLECT_UI && !RA_IL2CPP
                    stats.DiscoveryVisits=RuntimeObjectIndex.Visits;stats.DiscoveryGlobalQueries=RuntimeObjectIndex.GlobalQueries;
                    stats.DiscoveryMaxUS=RuntimeObjectIndex.DiscoveryMaxUS;
#endif''')
    return one(s,'        public List<ISurface> Scan()', '''        public void PumpPending(Presentation presentation,Func<bool> withinBudget)
        {
            if(!presentation.HasPendingPresentation)return;
#if RA_REFLECT_UI && !RA_IL2CPP
            if(!RuntimeObjectIndex.Ready)return;
#endif
            if(!protection.Refresh()){Errors++;return;}
            presentation.PumpPending(withinBudget);
        }
        public List<ISurface> Scan()''')

PENDING=r'''        readonly Queue<string> pendingPresentation=new Queue<string>();
        readonly HashSet<string> pendingPresentationKeys=new HashSet<string>(StringComparer.Ordinal);
        public bool HasPendingPresentation{get{return pendingPresentation.Count!=0;}}
        void KeepPending(string id)
        {
            if(pendingPresentation.Count<MaxTracked&&pendingPresentationKeys.Add(id))pendingPresentation.Enqueue(id);
        }
        // Retained components are revisited without a scene scan or new inference.
        public void PumpPending(Func<bool> withinBudget)
        {
            int count=Math.Min(16,pendingPresentation.Count);
            while(count-->0&&(withinBudget==null||withinBudget()))
            {
                var id=pendingPresentation.Dequeue();pendingPresentationKeys.Remove(id);
                Entry e;if(!states.TryGetValue(id,out e)||e.Terminal||e.Applied!=null)continue;
                if(!e.Surface.Alive){RestoreEntry(e);states.Remove(id);continue;}
                Observe(e.Surface);
                Entry current;
                if(states.TryGetValue(id,out current)&&!current.Terminal&&current.Applied==null)KeepPending(id);
            }
        }

'''
def presentation(s):
    s=one(s,'        public void Observe(ISurface s)',PENDING+'        public void Observe(ISurface s)')
    s=one(s,'states[id]=entry;Observed++;','states[id]=entry;Observed++;KeepPending(id);')
    s=one(s,'            states.Clear();','            states.Clear();pendingPresentation.Clear();pendingPresentationKeys.Clear();')
    return one(s,'[DataMember(Name="capture_max_us")] public int CaptureMaxUS;','''[DataMember(Name="capture_max_us")] public int CaptureMaxUS;
        [DataMember(Name="capture_steady_max_us")] public int CaptureSteadyMaxUS;
        [DataMember(Name="capture_over_budget")] public int CaptureOverBudget;
        [DataMember(Name="hook_install_max_us")] public int HookInstallMaxUS;
        [DataMember(Name="discovery_visits")] public int DiscoveryVisits;
        [DataMember(Name="discovery_global_queries")] public int DiscoveryGlobalQueries;
        [DataMember(Name="discovery_max_us")] public int DiscoveryMaxUS;''')

def worker(s):
    return one(s,'"capture_passes","capture_max_us"}','"capture_passes","capture_max_us","capture_steady_max_us","capture_over_budget","hook_install_max_us","discovery_visits","discovery_global_queries","discovery_max_us"}')

def preparation(s):
    s=one(s,'   CaptureMaxUS int `json:"capture_max_us"`','''   CaptureMaxUS int `json:"capture_max_us"`
   CaptureSteadyMaxUS int `json:"capture_steady_max_us"`
   CaptureOverBudget int `json:"capture_over_budget"`
   HookInstallMaxUS int `json:"hook_install_max_us"`
   DiscoveryVisits int `json:"discovery_visits"`
   DiscoveryGlobalQueries int `json:"discovery_global_queries"`
   DiscoveryMaxUS int `json:"discovery_max_us"`''')
    s=one(s,'n.CapturePasses,n.CaptureMaxUS}','n.CapturePasses,n.CaptureMaxUS,n.CaptureSteadyMaxUS,n.CaptureOverBudget,n.HookInstallMaxUS,n.DiscoveryVisits,n.DiscoveryGlobalQueries,n.DiscoveryMaxUS}')
    return one(s,' }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}',
        '  out+=fmt.Sprintf("\\r\\n[UNITY_RA_CAPTURE_STAGES] captura us: %d | pasadas mayores a 4 ms: %d | hooks us: %d | descubrimiento us: %d | objetos recorridos: %d | consultas globales: %d",n.CaptureSteadyMaxUS,n.CaptureOverBudget,n.HookInstallMaxUS,n.DiscoveryMaxUS,n.DiscoveryVisits,n.DiscoveryGlobalQueries)\n }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}')

def useful(s):
    return one(s,'            if(w.State=="failed"||w.State=="stopped"||w.InitialPending<=0){complete=true;return false;}','''            if(w.State=="failed"||w.State=="stopped"){complete=true;return false;}
            // An empty plan can gain useful work after entering a scene.
            // An idle status before that must not permanently close the window.
            int pending=w.InitialTotal>0?w.InitialPending:w.Pending;
            if(pending<=0)
            {
                if(started>=0||w.InitialTotal>0)complete=true;
                return false;
            }''')

def native_tests(s):
    s=one(s,'        var scanner=new SurfaceScanner();','''#if RA_REFLECT_UI && !RA_IL2CPP
        RuntimeObjectIndex.DiscoverFixture();
#endif
        var scanner=new SurfaceScanner();''')
    return one(s,'blocked.font.Allow=false;','''blocked.font.Allow=false;
#if RA_REFLECT_UI && !RA_IL2CPP
        RuntimeObjectIndex.Track(blocked);
#endif''')

def hook_tests(s):
    return one(s,'Notify(privateText);Notify(text);scanner.ProcessChanges','''#if RA_REFLECT_UI
        RuntimeObjectIndex.DiscoverFixture();
#endif
        Notify(privateText);Notify(text);scanner.ProcessChanges''')

def prep_tests(s):
    return one(s,'Connected=true,AgeSeconds=0,InitialPending=0,Pending=0,State="idle"','Connected=true,AgeSeconds=0,InitialTotal=12,InitialPending=0,Pending=0,State="idle"')
def project(s):return one(s,'<Compile Include="Fix7Contracts.cs"/>','<Compile Include="Fix7Contracts.cs"/><Compile Include="Fix8Contracts.cs"/>')
def native_project(s):return one(project(s),'<Compile Include="NativeFix7Tests.cs"/>','<Compile Include="NativeFix7Tests.cs"/><Compile Include="NativeFix8Tests.cs"/>')
def program(s):return one(s,'static void Main(){','''static void Main(){Fix8Contracts.Run();
#if RA_SHIM && RA_REFLECT_UI && !RA_IL2CPP
        NativeFix8Tests.Run();
#endif
''')
def mono(s):return one(s,'"0.8.7"','"0.8.8"')

EXTRA={
 'unity_ra_native/unity/ReflectionUI.cs':reflection,
 'unity_ra_native/unity/NativeWriteHooks.cs':hooks,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/UsefulPreparation.cs':useful,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'unity_ra_native/tests/NativeSurfaceTests.cs':native_tests,
 'unity_ra_native/tests/Fix6Contracts.cs':prep_tests,
 'unity_ra_native/tests/WriteHookTests.cs':hook_tests,
 'unity_ra_native/tests/Contracts.csproj':project,
 'unity_ra_native/tests/NativeShims.csproj':native_project,
 'unity_ra_native/tests/Program.cs':program,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra/preparation.go':preparation,
}
def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old_stamp=base.STAMP
    base.STAMP='.ra08-fix8-source-state.json'
    try:
        for changes in (prior.previous.previous.prior.EXTRA,prior.previous.previous.EXTRA,prior.previous.EXTRA,prior.EXTRA,EXTRA):
            for path,after in changes.items():
                before=base.TRANSFORMS.get(path,lambda s:s)
                base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        base.apply(root)
    finally:
        base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old_stamp
if __name__=='__main__':apply()
