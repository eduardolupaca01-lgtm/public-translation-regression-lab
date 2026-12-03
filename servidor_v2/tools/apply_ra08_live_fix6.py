#!/usr/bin/env python3
"""Verified Unity-only Fix6: typed dialogue, warm preparation and render guards."""
import apply_ra08_live_fix5 as previous
base=previous.base

def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX6_ANCHOR:'+a[:100].replace('\n',' '))
    return s.replace(a,b,1)

def structured(s):
    return one(s,' switch strings.ToLower(path.Ext(name)){', ''' ext:=strings.ToLower(path.Ext(name))
 if ext==".txt"||ext==".tsv"{
  handled,err:=readTypedDialogue(s,add)
  if handled{if err!=nil{return nil,err};return units,nil}
 }
 switch ext{''')

def language(s):
    s=one(s,'func preparationLocale(u Unit)string{','func preparationLocale(u Unit)string{\n if !naturalDialogue(u.Text){return ""}')
    return one(s,'if raEnglishMenus[label]||raEnglishWords.MatchString(clean)',
        'if raEnglishMenus[label]||raEnglishWords.MatchString(clean)||englishShort.MatchString(label)')

def preparation(s):
    s=one(s,'||!usable(s){return false}','||!usable(s)||!naturalDialogue(s){return false}')
    s=one(s,'  StatusErrors int `json:"status_write_errors"`','  StatusErrors int `json:"status_write_errors"`\n  RejectionReasons map[string]int `json:"rejection_reasons"`')
    s=one(s,' if s.CacheState!=""||s.BackupState!=""{',' out+=rejectionDetails(s.RejectionReasons)\n if s.CacheState!=""||s.BackupState!=""{')
    s=one(s,'   ElapsedMS int `json:"elapsed_ms"`','   ElapsedMS int `json:"elapsed_ms"`\n   HookMethods int `json:"hook_methods"`\n   HookEvents int `json:"hook_events"`\n   FontFallbacks int `json:"font_fallbacks"`\n   RenderChecks int `json:"render_checks"`')
    s=one(s,'n.SensitiveExcluded,n.ElapsedMS}', 'n.SensitiveExcluded,n.ElapsedMS,n.HookMethods,n.HookEvents,n.FontFallbacks,n.RenderChecks}')
    return one(s,' }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}',
        '  out+=fmt.Sprintf("\\r\\n[UNITY_RA_RENDER_LAST_REPORT] metodos: %d | escrituras: %d | fuentes auxiliares: %d | verificaciones de revelado: %d",n.HookMethods,n.HookEvents,n.FontFallbacks,n.RenderChecks)\n }else{out+="\\r\\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}')

def worker(s):
    s=one(s,'from unity_ra_chunks import split_plain','from unity_ra_sentences import split_sentences as split_plain')
    s=one(s,'POLICY = "unity-ra08-complete-context-4"','POLICY = "unity-ra08-sentences-context-6"')
    s=one(s,'            for u in units:\n                self._enqueue(u)', '''            for u in units:
                # Validate warm memory before publishing the first status.
                # Missing/changed entries alone enter inference preparation.
                if self.memory.get(u):
                    self.hits+=1
                    self.finished.add(u.key(identity,game))
                    self.prepared_events.append(u)
                else:self._enqueue(u)''')
    s=one(s,'any(data[f]<self.presentation.get(f,0) for f in fields)',
        'any(data[f]<self.presentation.get(f,0) for f in fields if f not in ("hook_methods","font_fallbacks"))')
    return one(s,'optional={"scanned","capture_errors","language_excluded","sensitive_excluded","elapsed_ms"}',
        'optional={"scanned","capture_errors","language_excluded","sensitive_excluded","elapsed_ms","hook_methods","hook_events","font_fallbacks","render_checks"}')

EXCLUSION=r'''        readonly HashSet<string> exclusionKeys=new HashSet<string>(StringComparer.Ordinal);
        readonly Queue<string> exclusionOrder=new Queue<string>();
        bool FirstExclusion(string key)
        {
            if(!exclusionKeys.Add(key))return false;
            exclusionOrder.Enqueue(key);
            if(exclusionOrder.Count>8192)exclusionKeys.Remove(exclusionOrder.Dequeue());
            return true;
        }
'''

def presentation(s):
    s=one(s,'        readonly Dictionary<string,Unit> exact=',
        '        LanguageEvidence evidence=new LanguageEvidence(null);\n        readonly Dictionary<string,Unit> exact=')
    s=one(s,'            foreach(var row in rows)',
        '            var materialized=rows.ToArray();evidence=new LanguageEvidence(materialized);\n            foreach(var row in materialized)')
    s=one(s,'            return SourceLanguage.Infer(original);','            return SourceLanguage.Infer(original)??evidence.Infer(original);')
    s=one(s,'        [DataMember(Name="elapsed_ms")] public int ElapsedMS;',
        '        [DataMember(Name="elapsed_ms")] public int ElapsedMS;\n        [DataMember(Name="hook_methods")] public int HookMethods;\n        [DataMember(Name="hook_events")] public int HookEvents;\n        [DataMember(Name="font_fallbacks")] public int FontFallbacks;\n        [DataMember(Name="render_checks")] public int RenderChecks;')
    s=one(s,'        public void Observe(ISurface s)',EXCLUSION+'        public void Observe(ISurface s)')
    s=one(s,'states.Remove(id);Excluded++;SensitiveExcluded++;return;',
        'states.Remove(id);if(FirstExclusion("private:"+id)){Excluded++;SensitiveExcluded++;}return;')
    s=one(s,'if(locale==null){Excluded++;LanguageExcluded++;return;}',
        'if(locale==null){if(FirstExclusion("language:"+Identity.Hash(id,current,declaredLocale))){Excluded++;LanguageExcluded++;}return;}')
    return one(s,'if(!Identity.ValidSource(current)||!Identity.IsSha(revision)',
        'if(!LanguageEvidence.Natural(current)||!Identity.IsSha(revision)')

def native_language(s):
    return one(s,'return Menus.Contains(label)||English.IsMatch(clean)?"en":null;',
        'return Menus.Contains(label)||English.IsMatch(clean)?"en":LanguageEvidence.InferShort(clean);')

# Check again immediately before TMP geometry generation, after game scripts.
def reveal(s):
    s=one(s,'        public static int SetterAdjustments {get;private set;}',
        '        public static int SetterAdjustments {get;private set;}\n        public static int RenderChecks {get;private set;}')
    return one(s,'        public void Maintain()', '''        public static void BeforeRender(object instance)
        {
            if(IsWriting||instance==null)return;
            RevealLease lease;
            if(!active.TryGetValue(instance,out lease)||lease.released)return;
            try{RenderChecks=(int)Math.Min(int.MaxValue,(long)RenderChecks+1);lease.Maintain();}catch(Exception){}
        }
        public void Maintain()''')

def hooks(s):
    s=one(s,'var candidates=new Dictionary<MethodBase,bool>();','var candidates=new Dictionary<MethodBase,int>();')
    s=one(s,'"TMPro.TMP_Text","UnityEngine.TextMesh"','"TMPro.TMP_Text","UnityEngine.TextMesh","TMPro.TextMeshProUGUI","TMPro.TextMeshPro"')
    s=s.replace('candidates[method]=false','candidates[method]=0').replace('candidates[method]=true','candidates[method]=1')
    s=one(s,'if(pair.Value)harmony.Patch(pair.Key,prefix:new HarmonyMethod(Hook("VisiblePrefix")));',
        'if(pair.Value==2)harmony.Patch(pair.Key,prefix:new HarmonyMethod(Hook("RenderPrefix")));\n                    else if(pair.Value==1)harmony.Patch(pair.Key,prefix:new HarmonyMethod(Hook("VisiblePrefix")));')
    s=one(s,'                    foreach(var method in t.GetMethods(BindingFlags.Public|BindingFlags.Instance))', '''                    foreach(var render in t.GetMethods(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance))
                        if(render.Name=="GenerateTextMesh"&&render.ReturnType==typeof(void)&&render.GetParameters().Length==0&&!render.ContainsGenericParameters&&render.GetMethodBody()!=null)candidates[render]=2;
                    foreach(var method in t.GetMethods(BindingFlags.Public|BindingFlags.Instance))''')
    s=one(s,'args[0].ParameterType==typeof(string)||args[0].ParameterType==typeof(char[])',
        'args[0].ParameterType==typeof(string)||args[0].ParameterType==typeof(char[])||args[0].ParameterType==typeof(System.Text.StringBuilder)')
    return one(s,'        static void VisiblePrefix(object __instance,ref int __0)', '''        static void RenderPrefix(object __instance)
        {
            if(Thread.CurrentThread.ManagedThreadId==mainThread)RevealLease.BeforeRender(__instance);
        }
        static void VisiblePrefix(object __instance,ref int __0)''')

def reflection(s):
    return one(s,'return FontProbe.HasCharacter(font,ch);',
        'return FontProbe.HasCharacter(font,ch)||NativeFontFallback.Ensure(font,ch);')

def surfaces(s):
    s=one(s,'stats.CaptureErrors+=NativeWriteHooks.Errors;',
        'stats.CaptureErrors+=NativeWriteHooks.Errors;stats.HookMethods=NativeWriteHooks.Methods;stats.HookEvents=NativeWriteHooks.Events;')
    s=one(s,'stats.ElapsedMS=(int)Math.Min(int.MaxValue,Math.Max(0,now*1000));',
'''stats.ElapsedMS=(int)Math.Min(int.MaxValue,Math.Max(0,now*1000));
                    stats.RenderChecks=RevealLease.RenderChecks;
#if RA_REFLECT_UI && !RA_IL2CPP
                    stats.FontFallbacks=NativeFontFallback.Count;
#endif''')
    return one(s,'            NativeWriteHooks.Stop();','            NativeWriteHooks.Stop();\n#if RA_REFLECT_UI\n            NativeFontFallback.Release();\n#endif')

def hud(s):
    s=one(s,'        bool expanded,skip;','        bool expanded,skip;\n        readonly UsefulPreparation preparation=new UsefulPreparation();')
    s=one(s,'bool preparing=!skip&&v.SecondsRemaining>0;','bool preparing=!skip&&preparation.Visible(v);')
    return one(s,'"Preparacion inicial: "+v.SecondsRemaining+" s',
        '"Preparacion inicial: "+preparation.Remaining(v.Elapsed)+" s')

def hud_tests(s):
    s=one(s,'var view=new HudView{Elapsed=1,Worker=new WorkerView{State="validando"}};',
        'var view=new HudView{Elapsed=0,Worker=new WorkerView{State="preparing",Connected=true,InitialPending=5,Pending=5}};')
    return one(s,'        Need(GUI.Texts.Any(s=>s.Contains("24 s")),"countdown");',
        '        view.Elapsed=1;hud.Draw(view,v=>locale=v);\n        Need(GUI.Texts.Any(s=>s.Contains("24 s")),"countdown");')

def mono(s):return one(s,'"0.8.5"','"0.8.6"')
def program(s):return one(s,'static void Main(){','static void Main(){Fix6Contracts.Run();')
def project(s):return one(s,'<Compile Include="Fix5Contracts.cs"/>','<Compile Include="Fix5Contracts.cs"/><Compile Include="Fix6Contracts.cs"/>')

EXTRA={
 'unity_ra/structured.go':structured,
 'unity_ra/live_language.go':language,
 'unity_ra/preparation.go':preparation,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/SourceLanguage.cs':native_language,
 'unity_ra_native/common/RevealLease.cs':reveal,
 'unity_ra_native/unity/NativeWriteHooks.cs':hooks,
 'unity_ra_native/unity/ReflectionUI.cs':reflection,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/unity/LiveHud.cs':hud,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'unity_ra_native/tests/LiveHudTests.cs':hud_tests,
 'unity_ra_native/tests/Program.cs':program,
 'unity_ra_native/tests/Contracts.csproj':project,
 'unity_ra_native/tests/NativeShims.csproj':project,
}

def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old_stamp=base.STAMP
    base.STAMP='.ra08-fix6-source-state.json'
    try:
        for changes in (previous.prior.EXTRA,previous.EXTRA,EXTRA):
            for path,after in changes.items():
                before=base.TRANSFORMS.get(path,lambda s:s)
                base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        base.apply(root)
    finally:
        base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old_stamp
if __name__=='__main__':apply()
