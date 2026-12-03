#!/usr/bin/env python3
"""Compose the reviewed Unity Fix3/4 baseline with explicit Fix5 changes.
No game archives, logs, model weights or other engine sources are included.
"""
import apply_ra08_live_fix4 as prior
base=prior.base

def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX5_ANCHOR:'+a[:90].replace('\n',' '))
    return s.replace(a,b,1)

def presentation(s):
    s=one(s,'            public RevealLease Reveal;','            public RevealLease Reveal;\n            public double FontRetry;\n            public bool FontReported;')
    s=one(s,'if(!s.CanRender(reply.Text)){FontRejected++;entry.Terminal=true;return;}',
        'if(now<entry.FontRetry)return;\n                if(!s.CanRender(reply.Text)){if(!entry.FontReported){FontRejected++;entry.FontReported=true;}entry.FontRetry=now+2;return;}')
    # TextMeshPro can update its dynamic atlas after the initial encounter.
    # Retain the original and retry without another inference or a blank caption.
    return s

MAKE_SURFACE=r'''        public static ISurface MakeSurface(Component component,FieldProtection protection)
        {
            var c=component as Behaviour;
            if(c==null||!c.isActiveAndEnabled)return null;
            string key=InFamily(c,"tmp")?"tmp":InFamily(c,"ugui")?"ugui":null;
            if(key==null||blocked.Contains(key))return null;
            var t=Find(key=="tmp"?"TMPro.TMP_Text":"UnityEngine.UI.Text");
            if(t==null)return null;
            var text=t.GetProperty("text",BindingFlags.Instance|BindingFlags.Public);
            var font=t.GetProperty("font",BindingFlags.Instance|BindingFlags.Public);
            if(text==null||text.PropertyType!=typeof(string)||!text.CanRead||text.GetSetMethod()==null||font==null||!font.CanRead)return null;
            return new ComponentSurface(c,key,()=>c.isActiveAndEnabled,()=>(string)text.GetValue(c,null),v=>text.SetValue(c,v,null),ch=>Glyph(font.GetValue(c,null),ch),()=>protection.Protected(c),()=>Ordinal(c,t));
        }
'''

def hooks(s):
    return one(s,'        public static int Methods{get{return patched.Count;}}',
        '        public static int Methods{get{return patched.Count;}}\n        public static bool HasPending{get{return pending.Count!=0;}}')

def hook_tests(s):
    s=one(s,'Notify(text);Notify(text);int count=0;',
        'Check(!NativeWriteHooks.HasPending,"empty_queue");Notify(text);Notify(text);Check(NativeWriteHooks.HasPending,"pending_queue");int count=0;')
    return one(s,'Check(count==1,"dedup");','Check(count==1,"dedup");Check(!NativeWriteHooks.HasPending,"drained_queue");')

def reflection(s):
    return one(s,'        static int Ordinal(Component c,Type t)',MAKE_SURFACE+'        static int Ordinal(Component c,Type t)')

CHANGES=r'''#if RA_NATIVE_HOOKS && RA_REFLECT_UI && !RA_IL2CPP
        public void ProcessChanges(Presentation presentation)
        {
            // Do not enumerate input assets every frame when nothing changed.
            if(!NativeWriteHooks.HasPending)return;
            // Refresh input references before processing pending notifications.
            // Unknown inputs remain fail-closed, even between full scans.
            if(!protection.Refresh()){Errors++;return;}
            NativeWriteHooks.Drain(c=>{
                var surface=ReflectionUI.MakeSurface(c,protection);
                if(surface!=null){Scanned=(int)Math.Min(int.MaxValue,(long)Scanned+1);presentation.Observe(surface);}
            });
        }
#endif
'''

def surfaces(s):
    s=one(s,'        public List<ISurface> Scan()',CHANGES+'        public List<ISurface> Scan()')
    s=one(s,'        double nextScan,nextReport;','        double nextScan,nextReport,nextHooks;')
    s=one(s,'                if(cursor>=batch.Count&&now>=nextScan)',
'''#if RA_NATIVE_HOOKS && RA_REFLECT_UI && !RA_IL2CPP
                if(now>=nextHooks){NativeWriteHooks.Install();nextHooks=now+2;}
                scanner.ProcessChanges(presentation);
#endif
                if(cursor>=batch.Count&&now>=nextScan)''')
    s=one(s,'stats.CaptureErrors=scanner.Errors+tickErrors;',
'''stats.CaptureErrors=scanner.Errors+tickErrors;
#if RA_NATIVE_HOOKS && !RA_IL2CPP
                    stats.CaptureErrors+=NativeWriteHooks.Errors;
#endif''')
    s=one(s,'RevealAdjustments=RevealLease.Adjustments,Worker=bridge.Snapshot,',
'''RevealAdjustments=RevealLease.Adjustments,
#if RA_NATIVE_HOOKS && !RA_IL2CPP
                HookMethods=NativeWriteHooks.Methods,HookEvents=NativeWriteHooks.Events,HookErrors=NativeWriteHooks.Errors,
#endif
                Worker=bridge.Snapshot,''')
    return one(s,'public void Dispose(){if(disposed)return;disposed=true;presentation.RestoreAll();bridge.Dispose();}',
'''public void Dispose(){if(disposed)return;disposed=true;presentation.RestoreAll();
#if RA_NATIVE_HOOKS && !RA_IL2CPP
            NativeWriteHooks.Stop();
#endif
            bridge.Dispose();}''')

def props(s):
    return one(s,'  <ItemGroup>', '''  <PropertyGroup Condition="'$(EnableNativeHooks)'=='true'"><DefineConstants>$(DefineConstants);RA_NATIVE_HOOKS</DefineConstants></PropertyGroup>
  <ItemGroup>
    <Reference Include="0Harmony" Condition="'$(EnableNativeHooks)'=='true'"><HintPath>$(LoaderReferences)/0Harmony.dll</HintPath><Private>false</Private></Reference>''')

def build(s):
    return one(s,'"-p:EnableReflectionUI=true",','"-p:EnableReflectionUI=true","-p:EnableNativeHooks=true",')

def mono(s):return one(s,'"0.8.3"','"0.8.5"')
def language(s):return one(s,'|next|previous","|")','|next|previous|right|sure|wait|sorry|goodbye","|")')
def native_language(s):return one(s,'"next","previous"','"next","previous","right","sure","wait","sorry","goodbye"')

def bridge(s):
    s=one(s,'        [DataMember(Name="initial_pending")] public int InitialPending;',
        '        [DataMember(Name="initial_pending")] public int InitialPending;\n        [DataMember(Name="rejection_reasons")] public Dictionary<string,int> RejectionReasons;')
    s=one(s,'InitialPending=status.InitialPending};statusAt=',
        'InitialPending=status.InitialPending,RejectionSummary=RejectionSummary.Format(status.RejectionReasons)};statusAt=')
    # A rejected input is a terminal answer for that unit, not a broken
    # local server. Do not terminate the bridge after unrelated HTTP 400s.
    return one(s,'if(response.StatusCode!=HttpStatusCode.OK)throw new IOException("local response");',
'''if(response.StatusCode==HttpStatusCode.BadRequest&&route=="/request")
                        return Wire.Encode(new Reply{State="rejected",Text="",Origin="invalid-request"});
                    if(response.StatusCode!=HttpStatusCode.OK)throw new IOException("local response");''')

def state(s):
    s=one(s,'        public double AgeSeconds;','        public double AgeSeconds;\n        public string RejectionSummary="";')
    s=one(s,'        public int PreparedInClient,RevealAdjustments;','        public int PreparedInClient,RevealAdjustments;\n        public int HookMethods,HookEvents,HookErrors;')
    s=one(s,'"\\nIdioma: "+Locale',
        '"\\nCaptura directa: "+HookEvents+" | Metodos: "+HookMethods+" | Fallos: "+HookErrors+\n                "\\nMotivos de rechazo: "+(string.IsNullOrEmpty(w.RejectionSummary)?"sin detalle":w.RejectionSummary)+\n                "\\nIdioma: "+Locale')
    return s

def hud(s):
    s=one(s,'new Rect(x,y,width,310)','new Rect(x,y,width,360)')
    s=one(s,'new Rect(x+12,y+10,width-24,205)','new Rect(x+12,y+10,width-24,255)')
    return s.replace('y+217','y+267').replace('y+245','y+295').replace('y+277','y+327')

NOTE='''    def note_rejection(self,code):
        # Only fixed categories, never source text, file paths or exception messages.
        allowed={"source_structure","model_error","model_shape","quality","output_structure","incomplete","surface","initialization"}
        if code not in allowed:code="output_structure"
        with self.cv:
            self.rejection_reasons[code]=min(2147483647,self.rejection_reasons.get(code,0)+1)

'''

def worker(s):
    s=one(s,'def translate_batch(units, neural, quality):','def translate_batch(units, neural, quality, diagnostic=None):')
    s=one(s,'    prepared, work, answers = {}, {"en": {}, "ja": {}}, {}',
        '    def note(code):\n        if diagnostic is not None:diagnostic(code)\n    prepared, work, answers = {}, {"en": {}, "ja": {}}, {}')
    s=one(s,'        except ValueError:\n            continue\n        prepared[j]=parts,segments',
        '        except ValueError:\n            note("source_structure");continue\n        prepared[j]=parts,segments')
    s=one(s,'                if not isinstance(result,(tuple,list)) or len(result)!=len(group):\n                    continue',
        '                if not isinstance(result,(tuple,list)) or len(result)!=len(group):\n                    note("model_shape");continue')
    s=one(s,'            except (ValueError,RuntimeError,TypeError):\n                continue',
        '            except (ValueError,RuntimeError,TypeError):\n                note("model_error");continue')
    s=one(s,'                    if safe_text(target) and not any(c for c,_ in protected_parts(target)) and quality(lang,source,target) is None:\n                        items[source]=target\n                except (ValueError,TypeError):\n                    pass',
'''                    if not safe_text(target) or any(c for c,_ in protected_parts(target)):
                        note("output_structure")
                    elif quality(lang,source,target) is not None:
                        note("quality")
                    else:items[source]=target
                except (ValueError,TypeError):
                    note("output_structure")''')
    s=one(s,'            if target is None:\n                complete=False', '            if target is None:\n                note("incomplete")\n                complete=False')
    s=one(s,'            if surface_valid(u,out,quality):\n                answers[j]=out',
        '            if surface_valid(u,out,quality):\n                answers[j]=out\n            else:note("surface")')
    s=one(s,'        self.status_write_errors=0','        self.status_write_errors=0\n        self.rejection_reasons={}')
    s=one(s,'    def record_presentation(self, data):',NOTE+'    def record_presentation(self, data):')
    s=one(s,'            out["status_write_errors"]=self.status_write_errors',
        '            out["status_write_errors"]=self.status_write_errors\n            out["rejection_reasons"]=dict(self.rejection_reasons)')
    s=one(s,'translate_batch([u for _,u in missing],self.neural,self.quality)',
        'translate_batch([u for _,u in missing],self.neural,self.quality,self.note_rejection)')
    s=one(s,'                if self.neural is None:\n                    with self.cv:',
        '                if self.neural is None:\n                    self.note_rejection("initialization")\n                    with self.cv:')
    return s

def tests_project(s):return one(s,'<Compile Include="Fix4Contracts.cs"/>','<Compile Include="Fix4Contracts.cs"/><Compile Include="Fix5Contracts.cs"/>')
def shim_project(s):
    s=tests_project(s)
    return one(s,'  <ItemGroup>', '''  <PropertyGroup Condition="'$(Backend)'=='MonoReflect'"><DefineConstants>$(DefineConstants);RA_NATIVE_HOOKS</DefineConstants></PropertyGroup>
  <ItemGroup>
    <Compile Include="HookApiShims.cs"/><Compile Include="WriteHookTests.cs"/>''')
def program(s):
    return one(s,'static void Main(){', '''static void Main(){Fix5Contracts.Run();
#if RA_NATIVE_HOOKS && RA_SHIM && !RA_IL2CPP
        WriteHookTests.Run();
#endif
''')

EXTRA={
 'unity_ra_native/unity/NativeWriteHooks.cs':hooks,
 'unity_ra_native/tests/WriteHookTests.cs':hook_tests,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/unity/ReflectionUI.cs':reflection,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/NativeProfile.props':props,
 'tools/build_unity_ra08.py':build,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'unity_ra/live_language.go':language,
 'unity_ra_native/common/SourceLanguage.cs':native_language,
 'unity_ra_native/common/LocalBridge.cs':bridge,
 'unity_ra_native/common/LiveState.cs':state,
 'unity_ra_native/unity/LiveHud.cs':hud,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/tests/Program.cs':program,
 'unity_ra_native/tests/Contracts.csproj':tests_project,
 'unity_ra_native/tests/NativeShims.csproj':shim_project,
}

def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old_stamp=base.STAMP
    base.STAMP='.ra08-fix5-source-state.json'
    try:
        for changes in (prior.EXTRA,EXTRA):
            for path,after in changes.items():
                before=base.TRANSFORMS.get(path,lambda s:s)
                base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        base.apply(root)
    finally:
        base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old_stamp
if __name__=='__main__':apply()
