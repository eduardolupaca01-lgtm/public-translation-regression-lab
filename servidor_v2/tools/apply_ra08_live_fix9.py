#!/usr/bin/env python3
"""Compose shared Unity Fix3-9. No game files, model weights or font files."""
import re
import apply_ra08_live_fix4 as f4
import apply_ra08_live_fix5 as f5
import apply_ra08_live_fix6 as f6
import apply_ra08_live_fix7 as f7
import apply_ra08_live_fix8 as f8
base=f8.base

def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX9_ANCHOR:'+a[:100].replace('\n',' '))
    return s.replace(a,b,1)

def bridge(s):
    a=s.index('    public static class Wire\n');b=s.index('    public sealed class LocalBridge',a)
    s=s[:a]+'''    public static class Wire
    {
        public static byte[] Encode<T>(T value){return WireJson.Encode(value);}
        public static T Decode<T>(byte[] value){return WireJson.Decode<T>(value);}
    }
'''+s[b:]
    a=s.index('        static byte[] Response(');b=s.index('        void Run()',a)
    s=s[:a]+'''        static byte[] Response(MonoTransport.Session session,Descriptor d,string route,byte[] body)
        {return MonoTransport.Request(d.Port,d.Token,route,body);}
'''+s[b:]
    s=one(s,'using(var http=new HttpClient(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false,UseCookies=false}))','using(var http=new MonoTransport.Session())')
    s=one(s,'                    http.Timeout=TimeSpan.FromSeconds(2);\n                    http.MaxResponseContentBufferSize=32768;','')
    s=one(s,'            finally{connected=false;finished=true;}','            catch(Exception error){Stage("Error de arranque del puente");log(BootDiagnosis.Category(error));}\n            finally{connected=false;finished=true;}')
    return s.replace('using System.Net.Http;\n','')

def dto(s):
    return s.replace('using System.Runtime.Serialization;\n','').replace('using System.Runtime.Serialization.Json;\n','').replace('[DataContract]','[WireObject]').replace('[DataMember(', '[WireField(')

def surfaces(s):
    s=one(s,'internal sealed class ComponentSurface : ISurface, INativeTextSurface','internal sealed class ComponentSurface : ISurface, INativeTextSurface, IRevealReadiness')
    s=one(s,'public string Read(){return read();}','public string Read(){return AnimatedCaption.Source(read());}\n        public bool CanApplyNow{get{return !AnimatedCaption.Revealing(read());}}')
    s=one(s,'return RevealLease.Apply(component,read,write,original,translated);','return CanApplyNow?RevealLease.Apply(component,Read,write,original,translated):null;')
    a=s.index('            bool inTag=false;');b=s.index('            return !inTag;',a)+len('            return !inTag;')
    s=s[:a]+'''            var visible=RichTextLexicon.Visible(text);
            foreach(char c in visible){if(char.IsWhiteSpace(c))continue;if(char.IsSurrogate(c)||!glyph(c))return false;}
            return true;'''+s[b:]
    s=one(s,'hud.Draw(new HudView{PreparedInClient=', '''hud.Draw(new HudView{
#if RA_REFLECT_UI && !RA_IL2CPP
                Discovering=!RuntimeObjectIndex.Complete,
#endif
                PreparedInClient=''')
    return one(s,'stats.DiscoveryMaxUS=RuntimeObjectIndex.DiscoveryMaxUS;','stats.DiscoveryMaxUS=RuntimeObjectIndex.DiscoveryMaxUS;stats.CaptureErrors+=RuntimeObjectIndex.Failures;')

def presentation(s):
    return one(s,'                if(now<entry.FontRetry)return;','                if(s is IRevealReadiness readiness&&!readiness.CanApplyNow)return;\n                if(now<entry.FontRetry)return;')

def language(s):
    a=s.index('            var clean=Regex.Replace(text,');b=s.index(".Replace('\\u2019'",a)
    return s[:a]+'            var clean=RichTextLexicon.LanguageText(text)'+s[b:]

def evidence(s):
    pattern='Regex.Replace(text,@"<[^<>]*>|\\{[^{}]*\\}|\\[[^\\[\\]]*\\]"," ")'
    if s.count(pattern)!=2:raise RuntimeError('RA08_FIX9_EVIDENCE')
    return s.replace(pattern,'RichTextLexicon.LanguageText(text)')

def reveal(s):
    a=s.index('            var raw=Regex.Replace(text,');b=s.index('\n',a)
    return s[:a]+'''            var raw=Regex.Replace(RichTextLexicon.Visible(text),@"&(?:[A-Za-z]+|#\\d+|#x[0-9a-fA-F]+);","_");'''+s[b:]

def worker(s):
    s=one(s,'from pathlib import Path','from pathlib import Path\nfrom unity_ra_literal import literal_close')
    s=one(s,'    result, plain = [], []','    result, plain = [], []\n    literal_ends=set()')
    return one(s,'        elif ch in "{<\\\\[":', '''        elif ch == "<" and literal_close(text,i)>=0:
            literal_ends.add(literal_close(text,i))
            end=i+1
        elif ch == ">" and i in literal_ends:
            end=i+1
        elif ch in "{<\\\\[":''')

def hooks(s):
    return one(s,'if(Thread.CurrentThread.ManagedThreadId==mainThread)RevealLease.BeforeRender(__instance);','''if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;
#if RA_REFLECT_UI
            var c=__instance as Component;if(c!=null)RuntimeObjectIndex.Track(c);
#endif
            RevealLease.BeforeRender(__instance);''')

def registry(s):
    s=one(s,'        static volatile bool typesDirty;','        static volatile bool typesDirty;\n        static long retryAt;\n        static int recoveryAttempts;')
    s=one(s,'            privacyReady=false;\n            if(discovery!=null)','            privacyReady=false;invalid=false;recoveryAttempts=0;retryAt=0;\n            if(discovery!=null)')
    s=one(s,'            Begin();if(discovery==null)return;var watch=Stopwatch.StartNew();','''            Begin();
            if(invalid&&retryAt!=0&&Stopwatch.GetTimestamp()>=retryAt)
            {
                retryAt=0;invalid=false;privacyReady=false;discovery=Enumerate().GetEnumerator();
            }
            if(discovery==null)return;var watch=Stopwatch.StartNew();''')
    s=one(s,'catch(Exception){invalid=true;Failures++;if(discovery!=null)discovery.Dispose();discovery=null;}','''catch(Exception error)
            {
                invalid=true;privacyReady=false;Failures++;if(discovery!=null)discovery.Dispose();discovery=null;
                // Retry transient invalidation, never ignore capacity or API failures.
                var category=error.GetType().Name;
                if((category=="MissingReferenceException"||category=="NullReferenceException"||category=="ArgumentOutOfRangeException")&&recoveryAttempts++<3)
                    retryAt=Stopwatch.GetTimestamp()+2*Stopwatch.Frequency;
            }''')
    return one(s,'Visits=GlobalQueries=Failures=DiscoveryMaxUS=0;','Visits=GlobalQueries=Failures=DiscoveryMaxUS=0;retryAt=0;recoveryAttempts=0;')

def mono(s):
    s=one(s,'"0.8.8"','"0.8.9"')
    return one(s,'}catch(Exception){Logger.LogWarning("RA05_STARTUP_UNAVAILABLE");}','}catch(Exception error){Logger.LogWarning(BootDiagnosis.Category(error));Logger.LogWarning("RA05_STARTUP_UNAVAILABLE");}')

def state(s):return one(s,'        public double Elapsed;','        public double Elapsed;\n        public bool Discovering;')
def useful(s):return USEFUL

def prep_tests(s):
    s=one(s,'view.Worker.Pending=0;Need(!gate.Visible(view),"drained_runtime_window");','view.Worker.Pending=0;Need(gate.Visible(view),"quiet_window_not_flash_closed");\n        view.Elapsed=16;Need(!gate.Visible(view),"drained_runtime_window");')
    return one(s,'view.Elapsed=15;view.Worker.Pending=4;','view.Elapsed=17;view.Worker.Pending=4;')
def project(s):return one(s,'<Compile Include="Fix8Contracts.cs"/>','<Compile Include="Fix8Contracts.cs"/><Compile Include="Fix9Contracts.cs"/>')
def program(s):return one(s,'static void Main(){','static void Main(){Fix9Contracts.Run();')

EXTRA={
 'unity_ra_native/common/LocalBridge.cs':bridge,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/SourceLanguage.cs':language,
 'unity_ra_native/common/LanguageEvidence.cs':evidence,
 'unity_ra_native/common/RevealLease.cs':reveal,
 'unity_ra_native/common/LiveState.cs':state,
 'unity_ra_native/common/UsefulPreparation.cs':useful,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/unity/NativeWriteHooks.cs':hooks,
 'unity_ra_native/unity/RuntimeObjectIndex.cs':registry,
 'unity_ra_native/mono/MonoPlugin.cs':mono,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/tests/Fix8Contracts.cs':prep_tests,
 'unity_ra_native/tests/Contracts.csproj':project,
 'unity_ra_native/tests/NativeShims.csproj':project,
 'unity_ra_native/tests/Program.cs':program,
}
def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old=base.STAMP;base.STAMP='.ra08-fix9-source-state.json'
    try:
        for changes in (f4.EXTRA,f5.EXTRA,f6.EXTRA,f7.EXTRA,f8.EXTRA,EXTRA):
            for path,after in changes.items():
                before=base.TRANSFORMS.get(path,lambda s:s)
                base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        for path in ('unity_ra_native/common/LocalBridge.cs','unity_ra_native/common/Presentation.cs','unity_ra_native/common/PreparedCache.cs'):
            before=base.TRANSFORMS.get(path,lambda s:s)
            base.TRANSFORMS[path]=lambda s,before=before:dto(before(s))
        base.apply(root)
    finally:base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old

USEFUL='''using System;
namespace UnityRA.Native
{
    public sealed class UsefulPreparation
    {
        double started=-1,quietSince=-1;
        bool complete;
        public int Remaining(double elapsed){return started<0?25:Math.Max(0,(int)Math.Ceiling(25-(elapsed-started)));}
        public bool Visible(HudView view)
        {
            if(complete||view==null)return false;
            var w=view.Worker;
            if(w==null||!w.Connected||w.AgeSeconds<0||w.AgeSeconds>5)return false;
            if(w.State=="failed"||w.State=="stopped"){complete=true;return false;}
            if(w.InitialTotal>0)
            {
                if(w.InitialPending<=0){complete=true;return false;}
            }
            else if(w.Pending<=0&&!view.Discovering)
            {
                if(started<0)return false;
                if(quietSince<0)quietSince=view.Elapsed;
                if(view.Elapsed-quietSince>=2||Remaining(view.Elapsed)==0){complete=true;return false;}
            }
            else quietSince=-1;
            if(started<0)started=view.Elapsed;
            if(Remaining(view.Elapsed)==0){complete=true;return false;}
            return true;
        }
    }
}
'''
if __name__=='__main__':apply()
