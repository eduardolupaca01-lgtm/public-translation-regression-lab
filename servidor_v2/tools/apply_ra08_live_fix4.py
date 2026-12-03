#!/usr/bin/env python3
"""Compose Fix3/Fix4 from the reviewed baseline and verify generated SHA receipts."""
import apply_ra08_live_fix3 as base


def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('RA08_FIX4_ANCHOR:'+a[:90].replace('\n',' '))
    return s.replace(a,b,1)


def preparation(s):
    return one(s,'len(s)>7200||utf8.RuneCountInString(s)>1800','len(s)>19200||utf8.RuneCountInString(s)>4800')


PREPARED_PAGE='''    def prepared_page(self,data):
        if not isinstance(data,dict) or set(data)!={"cursor"} or type(data["cursor"]) is not int:
            fail("PREPARED_REQUEST")
        with self.cv:
            cursor=data["cursor"]
            if not 0<=cursor<=len(self.prepared_events):fail("PREPARED_CURSOR")
            total=len(self.prepared_events)
            packet={"schema":"unity-ra-prepared-v1","game_sha256":self.game,"plan_sha256":self.plan_sha,"next":cursor,"total":total,"items":[]}
            for index in range(cursor,min(total,cursor+24)):
                u=self.prepared_events[index]
                row=self.memory.get(u)
                packet["next"]=index+1
                if not row:continue
                item={"unit":{"resource":u.resource,"context":u.context,"locale":u.locale,"text":u.text,"resource_sha256":u.resource_sha256},"reply":{"state":"ready","text":row[0],"origin":row[1]}}
                packet["items"].append(item)
                if len(canonical(packet))>30000:
                    packet["items"].pop()
                    # Oversized rows remain available through normal requests.
                    if packet["items"]:packet["next"]=index;break
            return packet
'''


def worker(s):
    s=one(s,'from pathlib import Path','from pathlib import Path\nfrom unity_ra_chunks import split_plain')
    s=one(s,'POLICY = "unity-ra04-context-1"','POLICY = "unity-ra08-complete-context-4"')
    s=one(s,'MAX_TEXT = 1800','MAX_TEXT = 4800')
    s=one(s,'MAX_SEGMENTS = 24','MAX_SEGMENTS = 64')
    s=one(s,'    parts = protected_parts(u.text)\n    segments = []','    parts = []\n    for control,text in protected_parts(u.text):\n        parts.extend([(True,text)] if control else [(False,p) for p in split_plain(text)])\n    segments = []')
    s=one(s,'        self.initial={u.key(identity,game) for u in units}','        self.initial={u.key(identity,game) for u in units}\n        self.prepared_events=[]')
    s=one(s,'    def lookup(self,u,request=False):',PREPARED_PAGE+'\n    def lookup(self,u,request=False):')
    s=one(s,'            for k,_ in batch:\n                self.active.discard(k)','            for k,u in batch:\n                if k in self.initial and outcomes[k][0] in ("hit","opus","authored"):\n                    self.prepared_events.append(u)\n                self.active.discard(k)')
    s=one(s,'("/lookup","/request","/presentation")','("/lookup","/request","/presentation","/prepared")')
    s=one(s,'                if self.path=="/presentation":\n                    answer=service.record_presentation(data)','                if self.path=="/prepared":\n                    answer=service.prepared_page(data)\n                elif self.path=="/presentation":\n                    answer=service.record_presentation(data)')
    return s


def bridge(s):
    s=one(s,'public sealed class LocalBridge : ITranslationBridge','public sealed class LocalBridge : ITranslationBridge, IPreparedBridge')
    s=one(s,'        PlanIndex plan=new PlanIndex(null);','        PlanIndex plan=new PlanIndex(null);\n        PreparedCache prepared;\n        public int PreparedCount{get{lock(sync)return prepared==null?0:prepared.Count;}}\n        public Unit ResolvePrepared(string locale,string text){lock(sync)return prepared==null?null:prepared.Resolve(locale,text);}')
    s=one(s,'                if(jobs.ContainsKey(key))return true;','                if(prepared!=null&&prepared.Read(unit)!=null)return true;\n                if(jobs.ContainsKey(key))return true;')
    s=one(s,'lock(sync){Job job;return jobs.TryGetValue(unit.Key,out job)?job.Reply:null;}','lock(sync){var cached=prepared==null?null:prepared.Read(unit);if(cached!=null)return cached;Job job;return jobs.TryGetValue(unit.Key,out job)?job.Reply:null;}')
    s=one(s,'plan=new PlanIndex(p.Units);revision=checkedRevision;','plan=new PlanIndex(p.Units);prepared=new PreparedCache(p.Units,plan);revision=checkedRevision;')
    s=one(s,'                    var nextStatus=DateTime.MinValue;','                    var nextStatus=DateTime.MinValue;\n                    var nextPrepared=DateTime.MinValue;int preparedCursor=0;')
    s=one(s,'                            Job job=null;string key=null;','''                            if(DateTime.UtcNow>=nextPrepared)
                            {
                                var page=Wire.Decode<PreparedPacket>(Response(http,d,"/prepared",Wire.Encode(new PreparedRequest{Cursor=preparedCursor})));
                                int old=preparedCursor;
                                lock(sync)preparedCursor=prepared.Accept(page,gameHash,owner.Plan,preparedCursor);
                                nextPrepared=DateTime.UtcNow.AddMilliseconds(preparedCursor>old?100:300);
                            }
                            Job job=null;string key=null;''')
    return one(s,'job.Retry=DateTime.UtcNow.AddMilliseconds(350)','job.Retry=DateTime.UtcNow.AddMilliseconds(120)')


def presentation(s):
    s=one(s,'s.Length>1800','s.Length>4800')
    s=one(s,'            public bool Terminal;','            public bool Terminal;\n            public RevealLease Reveal;')
    s=one(s,'if(entry.Applied!=null&&current==entry.Applied)return;','if(entry.Applied!=null&&current==entry.Applied){if(entry.Reveal!=null)entry.Reveal.Maintain();return;}')
    s=one(s,'if(current!=entry.Original){states.Remove(id);entry=null;}','if(current!=entry.Original){if(entry.Reveal!=null)entry.Reveal.Release();states.Remove(id);entry=null;}')
    s=one(s,'                    var unit=exact??new Unit','                    if(exact==null&&bridge is IPreparedBridge preloaded)exact=preloaded.ResolvePrepared(locale,current);\n                    var unit=exact??new Unit')
    s=one(s,'                s.Set(reply.Text);','                if(s is INativeTextSurface native)entry.Reveal=native.ApplyTranslation(entry.Original,reply.Text);\n                else s.Set(reply.Text);')
    s=one(s,'                // Never write into a field that is now sensitive/editable.','                if(e.Reveal!=null&&!e.Surface.EditableOrSensitive)e.Reveal.Release();\n                // Never write into a field that is now sensitive/editable.')
    return one(s,'                        s.Set(entry.Original);current=s.Read();','                        if(entry.Reveal!=null)entry.Reveal.Release();\n                        s.Set(entry.Original);current=s.Read();')


def surfaces(s):
    s=one(s,'internal sealed class ComponentSurface : ISurface','internal sealed class ComponentSurface : ISurface, INativeTextSurface')
    s=one(s,'        public void Set(string value){write(value);}','        public void Set(string value){write(value);}\n        public RevealLease ApplyTranslation(string original,string translated){return RevealLease.Apply(component,read,write,original,translated);}')
    s=one(s,'nextScan=now+1;presentation.Prune(now);','nextScan=now+(now<25?.25:.5);presentation.Prune(now);')
    s=one(s,'                var frame=Stopwatch.StartNew();int count=0;','                if(cursor>=batch.Count)cursor=0;\n                var frame=Stopwatch.StartNew();int count=0;')
    return one(s,'hud.Draw(new HudView{Worker=bridge.Snapshot,','hud.Draw(new HudView{PreparedInClient=bridge.PreparedCount,RevealAdjustments=RevealLease.Adjustments,Worker=bridge.Snapshot,')


def reflection(s):
    a=s.index('                var t=font.GetType();',s.index('static bool Glyph('))
    b=s.index('            }catch(Exception){errors++;return false;}',a)
    s=s[:a]+'                return FontProbe.HasCharacter(font,ch);\n'+s[b:]
    s=one(s,'        static int errors;','        static int errors;\n        static readonly Dictionary<string,Type> known=new Dictionary<string,Type>();\n        static Assembly[] assemblies=new Assembly[0];')
    s=one(s,'            Type found=null;\n            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())','            Type cached;if(known.TryGetValue(name,out cached))return cached;\n            Type found=null;\n            foreach(var a in assemblies)')
    s=one(s,'            return found;','            known[name]=found;return found;')
    return one(s,'            blocked.Clear();bool safe=true;','            known.Clear();assemblies=AppDomain.CurrentDomain.GetAssemblies();\n            blocked.Clear();bool safe=true;')


def language(s):
    s=one(s,'|has|are)\\b','|has|are|not|really|here|there|did|does|will|can|was|were|and|but|from|for|into|about|now|again|enough|something|anything|nothing|everything|why|how|who|just|want|need|know|think|look|come|let|got|i|it|he|she|my|his|her)\\b')
    s=one(s,'|welcome|hello","|")','|welcome|hello|not really|not yet|of course|all right|alright|okay|ok|i see|maybe|never mind|mysterious voice|voice|return|quick save|quick load|q.save|q.load|history|title|auto|hide|preferences|backlog|delete|next|previous","|")')
    s=one(s,'clean:=raLanguageMarkup.ReplaceAllString(u.Text," ")','clean:=strings.ReplaceAll(raLanguageMarkup.ReplaceAllString(u.Text," "),"’","\'")')
    return one(s,'" .!:?")','" .!:?…")')


def hud(s):
    s=one(s,'bool preparing=!skip&&!v.StartupReleased&&v.SecondsRemaining>0;','bool preparing=!skip&&v.SecondsRemaining>0;')
    s=one(s,'"Preparacion inicial: "+v.SecondsRemaining+" s\\nListos: "+(w.Prepared+w.CacheHits)+" | Pendientes: "+w.Pending','"Preparacion inicial: "+v.SecondsRemaining+" s\\nPrecargados: "+v.PreparedInClient+" | En cola: "+w.Pending')
    s=one(s,'new Rect(x,y,width,285)','new Rect(x,y,width,310)')
    s=one(s,'new Rect(x+12,y+10,width-24,180)','new Rect(x+12,y+10,width-24,205)')
    return s.replace('y+192','y+217').replace('y+220','y+245').replace('y+252','y+277')


def live_state(s):
    s=one(s,'        public double Elapsed;','        public double Elapsed;\n        public int PreparedInClient,RevealAdjustments;')
    return one(s,'"\\nIdioma: "+Locale','"\\nPrecargados en juego: "+PreparedInClient+" | Ajustes de revelado: "+RevealAdjustments+\n                "\\nIdioma: "+Locale')


def tests_program(s):return one(s,'static void Main(){','static void Main(){Fix4Contracts.Run();')
def tests_project(s):return one(s,'<Compile Include="Fix3Contracts.cs"/>','<Compile Include="Fix3Contracts.cs"/><Compile Include="Fix4Contracts.cs"/>')
def long_test(s):return one(s,'strings.Repeat("a",1801)','strings.Repeat("a",4801)')

EXTRA={
 'unity_ra/preparation.go':preparation,
 'worker/unity_ra_runtime.py':worker,
 'unity_ra_native/common/Presentation.cs':presentation,
 'unity_ra_native/common/LocalBridge.cs':bridge,
 'unity_ra_native/unity/UnitySurfaces.cs':surfaces,
 'unity_ra_native/unity/ReflectionUI.cs':reflection,
 'unity_ra/live_language.go':language,
 'unity_ra_native/unity/LiveHud.cs':hud,
 'unity_ra_native/common/LiveState.cs':live_state,
 'unity_ra_native/tests/Program.cs':tests_program,
 'unity_ra_native/tests/Contracts.csproj':tests_project,
 'unity_ra_native/tests/NativeShims.csproj':tests_project,
 'unity_ra/preparation_test.go':long_test,
}

def apply(root=base.ROOT):
    original=dict(base.TRANSFORMS);old_stamp=base.STAMP
    base.STAMP='.ra08-fix4-source-state.json'
    try:
        for path,after in EXTRA.items():
            before=original.get(path,lambda s:s)
            base.TRANSFORMS[path]=lambda s,before=before,after=after:after(before(s))
        base.apply(root)
    finally:
        base.TRANSFORMS.clear();base.TRANSFORMS.update(original);base.STAMP=old_stamp
if __name__=='__main__':apply()
