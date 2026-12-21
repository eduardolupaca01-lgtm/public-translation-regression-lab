"""RA16: read verified game scenario structures and present full captions early."""
from pathlib import Path
import shutil
from unity415.repair import edit

def repair(src,legacy):
    base=Path(__file__).resolve().parent
    shutil.copyfile(base/"ScenarioPreparation.cs",src/"unity/ScenarioPreparation.cs")
    shutil.copyfile(base/"PurpleHud.cs",src/"unity/LiveHud.cs")
    p=src/"unity/RuntimeObjectIndex.cs"
    edit(p,"            ScriptDialoguePreparation.Track(c);","            ScriptDialoguePreparation.Track(c);\n            try{ScenarioPreparation.Track(c);}catch(Exception){}")
    edit(p,"            ScriptDialoguePreparation.Reset();","            ScriptDialoguePreparation.Reset();\n            ScenarioPreparation.Reset();")
    if not legacy:
        edit(p,'            // A limited optional look-ahead for scenario fields, without','''            foreach(var name in new[]{"EngineMain","UIAdv"}){
                var type=Known(name);if(type==null)continue;
                GlobalQueries++;var a=UnityEngine.Object.FindObjectsOfType(type,true);
                if(a.Length<=64){yield return null;foreach(var item in a)yield return item as Component;}
            }
            // A limited optional look-ahead for scenario fields, without''')
    p=src/"unity/UnitySurfaces.cs"
    edit(p,"IRevealReadiness\n    {","IRevealReadiness, IScenarioSurface\n    {")
    edit(p,"        public string Kind {get;private set;}","        public string ScenarioRole{get{return ScenarioPreparation.Role(component);}}\n        public bool KnownSpeakerName(string value){return ScenarioPreparation.IsSpeakerName(value);}\n        public string Kind {get;private set;}")
    edit(p,"            if(!presentation.HasApplied||!protection.Refresh())return;\n            presentation.MaintainApplied(withinBudget);","""            if(!protection.Refresh())return;
            ScenarioPreparation.Live(presentation,protection,null);
            if(presentation.HasApplied)presentation.MaintainApplied(withinBudget);""")
    edit(p,'                stage="scan";','''                stage="scenario-preparation";
                try{ScenarioPreparation.Pump(bridge,()=>frame.Elapsed.TotalMilliseconds<1.5,log);}catch(Exception error){CaptureFault(stage,error);}
                stage="scan";''')
    edit(p,"Discovering=!RuntimeObjectIndex.Complete||ScriptDialoguePreparation.Busy,","Discovering=!RuntimeObjectIndex.Complete||ScriptDialoguePreparation.Busy||ScenarioPreparation.Busy,")
    edit(p,"ScriptsLocated=ScriptDialoguePreparation.Located,","ScriptsLocated=ScriptDialoguePreparation.Located+ScenarioPreparation.Located,")
    edit(p,'+" | input_guard="+ReflectionUI.LastFailure','+" | input_guard="+ReflectionUI.LastFailure+" | scenario_assets="+ScenarioPreparation.ReadAssets+"/"+ScenarioPreparation.Located+" | scenario_queued="+ScenarioPreparation.Submitted+" | scenario_errors="+ScenarioPreparation.Failed+" | early_render="+presentation.EarlyApplied+" | during_reveal="+presentation.DuringReveal')
    edit(p,"            presentation.AbandonForQuit();\n            RuntimeObjectIndex.Reset();\n            bridge.Dispose();","""            try{log("RA16_QUIT presentation");presentation.AbandonForQuit();}
            finally{try{log("RA16_QUIT registry");RuntimeObjectIndex.Reset();}
                finally{log("RA16_QUIT bridge");bridge.Dispose();log("RA16_QUIT complete");}}""")
    edit(p,"                Worker=bridge.Snapshot,Elapsed=", """                #if !RA_NATIVE_HOOKS
                HookEvents=presentation.EarlyApplied,
#endif
                Worker=bridge.Snapshot,Elapsed=""")
    p=src/"common/Presentation.cs"
    edit(p,"    public sealed class Presentation\n    {","""    public interface IScenarioSurface {string ScenarioRole{get;} bool KnownSpeakerName(string value);}
    public sealed class Presentation
    {
        sealed class CompleteEntry{public string Original,Locale,Applied,Context;public Unit Unit;public double Seen;public bool FontChecked,Terminal;}
        readonly Dictionary<string,CompleteEntry> complete=new Dictionary<string,CompleteEntry>(StringComparer.Ordinal);
        public int EarlyApplied{get;private set;}
        public int DuringReveal{get;private set;}
        public static Unit ScenarioKey(string text,string locale,string revision)
        {return new Unit{Resource="runtime/scenario",Context="line:"+Identity.Hash(locale,text),Text=text,Locale=locale,ResourceSha=revision};}
        static string VisibleOriginal(string s)
        {return System.Text.RegularExpressions.Regex.Replace(s??"",@"<[^<>]*>","").Trim();}
        static bool MatchesReveal(string current,string source)
        {
            string a=VisibleOriginal(current),b=VisibleOriginal(source);
            return a.Length>0&&b.StartsWith(a,StringComparison.Ordinal);
        }
        // Exact renderer binding (never a guessed prefix match elsewhere in
        // the scene). The game's source, choice callbacks, timers and script
        // data stay unchanged. Display a complete ready line instead of
        // sending a request for every animated prefix.
        public void ObserveComplete(ISurface s,string full,string locale,bool rich)
        {
            if(s==null||!s.Alive||s.EditableOrSensitive||!Identity.IsSha(bridge.Revision)||
               !LanguageEvidence.Natural(full)||full.Length>1800)return;
            if(declaredLocale!="auto"&&locale!=declaredLocale)return;
            if(locale=="en"&&(!Identity.Latin(full)||Identity.Kana(full)||Identity.Han(full)))return;
            if(locale=="ja"&&!Identity.Kana(full)&&!Identity.Han(full))return;
            string slot=s.Slot,context=s.Context,current=s.Read();double now=elapsed();
            CompleteEntry e;
            if(complete.TryGetValue(slot,out e)&&(e.Context!=context||e.Original!=full||e.Locale!=locale)){complete.Remove(slot);e=null;}
            if(e!=null&&e.Applied!=null&&current==e.Applied){e.Seen=now;return;}
            if(!MatchesReveal(current,full))return;
            if(e==null)
            {
                if(complete.Count>=128)return;
                var u=ScenarioKey(full,locale,bridge.Revision);
                if(!bridge.Enqueue(u))return;
                e=new CompleteEntry{Original=full,Locale=locale,Context=context,Unit=u,Seen=now};complete[slot]=e;
                Observed++;states.Remove(slot);candidates.Remove(slot);
            }
            e.Seen=now;
            if(e.Terminal)return;
            var reply=bridge.Read(e.Unit);
            if(reply==null||reply.State=="pending"||reply.State=="not-prepared")return;
            if(reply.State!="ready"||!Identity.ValidSource(reply.Text)||reply.Text==full){e.Terminal=true;return;}
            if(!e.FontChecked){if(!s.CanRender(reply.Text)){FontRejected++;e.Terminal=true;return;}e.FontChecked=true;}
            if(!s.Alive||s.EditableOrSensitive||s.Context!=context||!MatchesReveal(s.Read(),full))return;
            bool revealing=VisibleOriginal(current).Length<VisibleOriginal(full).Length||current.IndexOf("<alpha=",StringComparison.OrdinalIgnoreCase)>=0;
            s.Set(reply.Text);
            if(s.Read()==reply.Text){
                if(e.Applied==null){e.Applied=reply.Text;Applied++;EarlyApplied++;if(revealing)DuringReveal++;}
            }
        }
        static readonly Dictionary<string,string> choiceLabels=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase){
            {"flustered","Nervioso"},{"furious","Furioso"},{"true","Historia"},{"endless","Sin fin"},
            {"yes","Sí"},{"no","No"},{"save","Guardar"},{"load","Cargar"},{"exit","Salir"},
            {"home","Inicio"},{"hide","Ocultar"},{"skip","Saltar"},{"quit","Salir"},
            {"continue","Continuar"},{"cancel","Cancelar"},{"back","Atrás"},{"confirm","Confirmar"},
            {"new game","Nueva partida"},{"settings","Ajustes"},{"options","Opciones"},{"quit the game?","¿Salir del juego?"}};
        static string ChoiceLocale(string text,string requested)
        {
            if(requested=="ja")return Identity.Kana(text)||Identity.Han(text)?"ja":null;
            if(requested=="en")return Identity.Latin(text)&&!Identity.Han(text)&&!Identity.Kana(text)?"en":null;
            if(Identity.Kana(text)||Identity.Han(text))return "ja";
            return Identity.Latin(text)?"en":null;
        }
""")
    edit(p,"                var current=s.Read();\n                var revision=bridge.Revision;","""                var current=s.Read();
                var roleSurface=s as IScenarioSurface;
                string role=roleSurface==null?null:roleSurface.ScenarioRole;
                if(role=="speaker"||(role=="choice"&&roleSurface.KnownSpeakerName(current))){if(entry!=null)RestoreEntry(entry);states.Remove(id);candidates.Remove(id);return;}
                CompleteEntry direct;
                if(complete.TryGetValue(id,out direct)&&now-direct.Seen<.3)return;
                var revision=bridge.Revision;""")
    edit(p,"                    if(!Stable(id,context,current,now))return;","                    if(role!=\"choice\"&&!Stable(id,context,current,now))return;")
    edit(p,"                    if(locale==null){if(FirstExclusion","                    if(locale==null&&role==\"choice\")locale=ChoiceLocale(current,declaredLocale);\n                    if(locale==null){if(FirstExclusion")
    edit(p,"                    var unit=exact??new Unit{Resource=\"runtime/\"+s.Kind,Context=context,Locale=locale,Text=current,ResourceSha=revision};","""                    var unit=exact??(role=="choice"?ScenarioKey(current,locale,revision):new Unit{Resource="runtime/"+s.Kind,Context=context,Locale=locale,Text=current,ResourceSha=revision});""")
    # Translate known labels only after the exact native role is proven. Unknown
    # choices still go through the standard worker; never force names globally.
    edit(p,"                    if(!bridge.Enqueue(unit))return;\n                    entry=new Entry","""                    string authored;
                    if(role=="choice"&&locale=="en"&&choiceLabels.TryGetValue(current.Trim(),out authored)&&authored!=current&&s.CanRender(authored))
                    {
                        entry=new Entry{Surface=s,Original=current,Applied=authored,Context=context,Revision=revision,Unit=unit,Seen=now,AppliedAt=now};
                        if(s.Read()==current){s.Set(authored);if(s.Read()==authored){states[id]=entry;Observed++;Applied++;TrackApplied(id);return;}}
                    }
                    if(!bridge.Enqueue(unit))return;
                    entry=new Entry""")
    edit(p,"            foreach(var id in candidates.Where","            foreach(var id in complete.Where(p=>now-p.Value.Seen>2).Select(p=>p.Key).ToArray())complete.Remove(id);\n            foreach(var id in candidates.Where")
    edit(p,"public void AbandonForQuit(){states.Clear();","public void AbandonForQuit(){complete.Clear();states.Clear();")
    edit(p,"            foreach(var entry in states.Values)RestoreEntry(entry);","            complete.Clear();\n            foreach(var entry in states.Values)RestoreEntry(entry);")
    project=src/"mono/UnityRA.Mono.csproj"
    edit(project,"</Project>",'  <ItemGroup><Reference Include="System.Xml"/></ItemGroup>\n</Project>')
    p=src/"common/LocalBridge.cs"
    edit(p,"const int MaxJobs=8192;","const int MaxJobs=65536;")
    # Only scenario rows use the shared exact source-in-game key; OPUS queue
    # prioritizes currently-visible units ahead of the background catalog.
    for p in (src/"mono/MonoPlugin.cs",src/"common/BootRecord.cs"):
        s=p.read_text("utf8");assert "0.8.15" in s;p.write_text(s.replace("0.8.15","0.8.16"),encoding="utf8")
