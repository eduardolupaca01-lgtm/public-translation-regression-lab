"""Runtime-only RA15 corrections; composed after the version-specific RA14 source."""
from pathlib import Path

def edit(p,a,b):
    s=p.read_text("utf8")
    if s.count(a)!=1:raise RuntimeError("RA15_ANCHOR "+p.name+" "+a[:100])
    p.write_text(s.replace(a,b,1),encoding="utf8")

def repair(src,legacy):
    p=src/"unity/UnitySurfaces.cs"
    # The optional script prefetch JIT can resolve stripped methods even
    # without queued objects. Never run it ahead of live capture on stripped Mono.
    key="                ScriptDialoguePreparation.Pump(bridge,presentation.SourceLocale,()=>frame.Elapsed.TotalMilliseconds<1);"
    edit(p,key,("                if(ScriptDialoguePreparation.Busy)try{ScriptDialoguePreparation.Pump(bridge,presentation.SourceLocale,()=>frame.Elapsed.TotalMilliseconds<1);}catch(Exception error){CaptureFault(\"optional-preparation\",error);}" if legacy else "                // RA15: stripped Mono uses live UI discovery; optional script ABI is unverified."))
    edit(p,"        bool disposed;","""        bool disposed;
        readonly HashSet<string> captureFaults=new HashSet<string>();
        void CaptureFault(string stage,Exception error)
        {
            var detail=error.GetType().Name;
            if(error is MissingMethodException||error is MissingFieldException||error is TypeLoadException)
                detail+=": "+error.Message;
            if(detail.Length>300)detail=detail.Substring(0,300);
            if(captureFaults.Count<32&&captureFaults.Add(stage+"|"+detail))
                log("RA15_CAPTURE_STAGE "+stage+" "+detail);
        }""")
    edit(p,"            var frame=Stopwatch.StartNew();\n            try","            var frame=Stopwatch.StartNew();string stage=\"pending\";\n            try")
    edit(p,"                if(cursor>=batch.Count&&now>=nextScan&&frame.Elapsed.TotalMilliseconds<2)","                stage=\"scan\";\n                if(cursor>=batch.Count&&now>=nextScan&&frame.Elapsed.TotalMilliseconds<2)")
    edit(p,"                int count=0;\n                while(cursor<batch.Count","                stage=\"observe\";\n                int count=0;\n                while(cursor<batch.Count")
    edit(p,"            catch(Exception){tickErrors++;}","            catch(Exception error){tickErrors++;CaptureFault(stage,error);}")
    edit(p,'log(presentation.Summary()+" | scanned="+stats.Scanned+" | capture_errors="+stats.CaptureErrors)',
         'log(presentation.Summary()+" | scanned="+stats.Scanned+" | capture_errors="+stats.CaptureErrors+" | stable_verified="+presentation.Verified+" | game_rewrites="+presentation.Rewrites+" | incomplete_deferred="+presentation.Deferred+" | registered_texts="+RuntimeObjectIndex.TextCount+" | input_guard="+ReflectionUI.LastFailure)')
    # Run capture after Update, and revisit already applied strings each late
    # frame without redetecting or translating an intermediate typewriter prefix.
    edit(p,"        void SelectLocale(string value)","""        public void LatePresent()
        {
            if(disposed||!RuntimeObjectIndex.Ready)return;
            var watch=Stopwatch.StartNew();
            try{scanner.MaintainApplied(presentation,()=>watch.Elapsed.TotalMilliseconds<1.5);}
            catch(Exception error){CaptureFault("late-present",error);}
        }
        public void EndGame()
        {
            if(disposed)return;disposed=true;
            // The scene is being destroyed: never restore labels or fonts
            // against Unity objects after native shutdown begins.
            presentation.AbandonForQuit();
            RuntimeObjectIndex.Reset();
            bridge.Dispose();
        }
        void SelectLocale(string value)""")
    edit(p,"        public void PumpPending(Presentation presentation,Func<bool> withinBudget)","""        public void MaintainApplied(Presentation presentation,Func<bool> withinBudget)
        {
            if(!presentation.HasApplied||!protection.Refresh())return;
            presentation.MaintainApplied(withinBudget);
        }
        public void PumpPending(Presentation presentation,Func<bool> withinBudget)""")
    if not legacy:
        # Context already uses a unique live instance ID: do not JIT the
        # possibly stripped GetComponents(Type) overload to compute an ordinal.
        edit(p,"NativeIdentity.Context(component,ordinal())","NativeIdentity.Context(component,0)")
    p=src/"unity/ReflectionUI.cs"
    edit(p,"        static int errors;","        static int errors;\n        public static string LastFailure{get;private set;}\n        static readonly HashSet<int> inputTransforms=new HashSet<int>();")
    edit(p,"            blocked.Clear();bool safe=true;","            blocked.Clear();inputTransforms.Clear();LastFailure=\"none\";")
    start=p.read_text("utf8")
    a=start.index("                    foreach(var key in new[]{\"textComponent\",\"placeholder\"})")
    b=start.index("        static bool InFamily",a)
    # Retain detached label + placeholder protection, using exact serialized field
    # fallback where Unity linker removed property accessors. A failed binding
    # blocks that entire family, not every other independent family.
    start=start[:a]+"""                    foreach(var item in items)
                    {
                        var input=item as Component;if(input==null)continue;
                        inputTransforms.Add(input.transform.GetInstanceID());
                        foreach(var key in new[]{"placeholder","textComponent"})
                        {
                            var prop=t.GetProperty(key,BindingFlags.Instance|BindingFlags.Public);
                            if(prop!=null&&prop.CanRead&&typeof(Component).IsAssignableFrom(prop.PropertyType))
                            {try{protect(prop.GetValue(input,null) as Component);continue;}catch(Exception){/* exact serialized backing field fallback */}}
                            string field=key=="textComponent"?"m_TextComponent":"m_Placeholder";
                            FieldInfo f=null;
                            for(var q=t;q!=null&&f==null;q=q.BaseType)
                                f=q.GetField(field,BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly);
                            if(f==null||!typeof(Component).IsAssignableFrom(f.FieldType)){if(key=="placeholder"){blocked.Add("ugui");blocked.Add("tmp");}throw new InvalidOperationException("INPUT_BINDING_"+key);}
                            try{protect(f.GetValue(input) as Component);}catch(Exception){if(key=="placeholder"){blocked.Add("ugui");blocked.Add("tmp");}throw;}
                        }
                    }
                }
                catch(Exception error){blocked.Add(family);errors++;LastFailure=family+":"+error.GetType().Name;}
            }
            return true;
        }
"""+start[b:]
    a=start.index("                foreach(var n in InputNames)",start.index("public static bool IsInput"))
    b=start.index("                return false;",a)
    start=start[:a]+"""                int depth=0;
                for(var node=c.transform;node!=null;node=node.parent)
                    if(++depth>64||inputTransforms.Contains(node.GetInstanceID()))return true;
"""+start[b:]
    start=start.replace("catch(Exception){errors++;return true;}","catch(Exception error){errors++;LastFailure=\"input-identity:\"+error.GetType().Name;return true;}")
    start=start.replace("catch(Exception){errors++;}\n            }\n        }\n        static void CollectOne","catch(Exception error){errors++;LastFailure=family+\":collect:\"+error.GetType().Name;}\n            }\n        }\n        static void CollectOne")
    if not legacy:
        start=start.replace("{var a=c.GetComponents(t);for(int i=0;i<a.Length;i++)if(a[i]==c)return i;return -1;}","{return c==null?-1:0;}")
    p.write_text(start,encoding="utf8")
    p=src/"common/Presentation.cs"
    edit(p,"        readonly Dictionary<string,Entry> states=","""        sealed class Candidate{public string Text,Context;public double Since,Seen;}
        readonly Dictionary<string,Candidate> candidates=new Dictionary<string,Candidate>(StringComparer.Ordinal);
        readonly List<string> appliedSlots=new List<string>();
        readonly HashSet<string> appliedSet=new HashSet<string>(StringComparer.Ordinal);
        int lateCursor;
        public int Deferred{get;private set;}
        public int Verified{get;private set;}
        public int Rewrites{get;private set;}
        public bool HasApplied{get{return appliedSlots.Count!=0;}}
        bool Stable(string id,string context,string text,double now)
        {
            Candidate c;
            if(!candidates.TryGetValue(id,out c)||c.Context!=context||c.Text!=text)
            {
                if(candidates.Count>=MaxTracked&&!candidates.ContainsKey(id))return false;
                candidates[id]=new Candidate{Text=text,Context=context,Since=now,Seen=now};
                Deferred++;return false;
            }
            c.Seen=now;
            // A long dialogue growing one character at a time is NOT a
            // translation request. Static buttons also pass after this hold.
            return now-c.Since>=.40;
        }
        void TrackApplied(string id)
        {
            if(appliedSet.Add(id))appliedSlots.Add(id);
        }
        public void MaintainApplied(Func<bool> budget)
        {
            int count=Math.Min(24,appliedSlots.Count);
            while(count-->0&&appliedSlots.Count>0&&(budget==null||budget()))
            {
                if(lateCursor>=appliedSlots.Count)lateCursor=0;
                string id=appliedSlots[lateCursor];Entry e;
                if(!states.TryGetValue(id,out e)||e.Applied==null||!e.Surface.Alive)
                {appliedSlots.RemoveAt(lateCursor);appliedSet.Remove(id);continue;}
                lateCursor++;
                var s=e.Surface;
                try{
                    if(s.EditableOrSensitive||s.Context!=e.Context||bridge.Revision!=e.Revision)continue;
                    var current=s.Read();
                    if(current==e.Applied)
                    {
                        if(!e.Verified&&elapsed()-e.AppliedAt>=.075){e.Verified=true;Verified++;}
                        if(e.Reveal!=null)e.Reveal.Maintain();
                    }
                    else if(current==e.Original)
                    {
                        if(s is IRevealReadiness readiness&&!readiness.CanApplyNow)continue;
                        Rewrites++;e.Verified=false;
                        if(s is INativeTextSurface native)e.Reveal=native.ApplyTranslation(e.Original,e.Applied);
                        else s.Set(e.Applied);
                        e.AppliedAt=elapsed();
                    }
                }catch(Exception){Errors++;}
            }
        }
        public void AbandonForQuit(){states.Clear();candidates.Clear();appliedSlots.Clear();appliedSet.Clear();pendingPresentation.Clear();pendingPresentationKeys.Clear();}
        readonly Dictionary<string,Entry> states=""")
    edit(p,"            public bool Terminal;","            public bool Terminal,Verified;\n            public double AppliedAt;")
    edit(p,'states.Remove(id);if(FirstExclusion("private:"','states.Remove(id);candidates.Remove(id);if(FirstExclusion("private:"')
    edit(p,"                if(entry==null)\n                {\n                    if(states.Count>=MaxTracked)","                if(entry==null)\n                {\n                    if(s is IRevealReadiness readiness0&&!readiness0.CanApplyNow)return;\n                    if(!Stable(id,context,current,now))return;\n                    if(states.Count>=MaxTracked)")
    edit(p,"if(s.Alive&&s.Read()==reply.Text){entry.Applied=reply.Text;Applied++;}",
         "if(s.Alive&&s.Read()==reply.Text){if(entry.Applied==null)Applied++;entry.Applied=reply.Text;entry.AppliedAt=now;entry.Verified=false;TrackApplied(id);}")
    edit(p,"        public void Prune(double now)\n        {","        public void Prune(double now)\n        {\n            foreach(var id in candidates.Where(p=>now-p.Value.Seen>10).Select(p=>p.Key).ToArray())candidates.Remove(id);")
    edit(p,"states.Clear();pendingPresentation.Clear();pendingPresentationKeys.Clear();","states.Clear();candidates.Clear();appliedSlots.Clear();appliedSet.Clear();pendingPresentation.Clear();pendingPresentationKeys.Clear();")
    # The changed presentation is only compiled for the two RA15 profiles.
    p=src/"mono/MonoPlugin.cs"
    edit(p,"void Update(){DrawDiagnostic();","void Update(){DrawDiagnostic();}\n        void LateUpdate(){")
    edit(p,"session.Tick();","session.Tick();session.LatePresent();")
    edit(p,"void OnDestroy(){LiveHud.Close();if(session!=null)session.Dispose();}","""void OnApplicationQuit(){LiveHud.Close();if(session!=null)session.EndGame();}
        void OnDestroy(){LiveHud.Close();if(session!=null)session.EndGame();}""")
    for p in (src/"mono/MonoPlugin.cs",src/"common/BootRecord.cs"):
        s=p.read_text("utf8");assert "0.8.14" in s;p.write_text(s.replace("0.8.14","0.8.15"),encoding="utf8")
