#!/usr/bin/env python3
"""R54 Fix10 and Godot Fix5.0: real archive-derived display paths."""
import hashlib,json
from pathlib import Path
import apply_servidor_r54_fix9 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".servidor-r54-fix10-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX9-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX10-20261207"
OLD_SHA="edf92f1799ceb13c5dddb1a2c32d7064aece177562fced62567f5f972785d0ee"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R64_ANCHOR:"+a[:180])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R64_RECEIPT_CHANGED")
        print("R64_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R64_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R64_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r64_japanese_surfaces.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    var name63=!identity?r63NameCall(text):null;if(name63!==null)return name63;',
        '    var name63=!identity?r63NameCall(text):null;if(name63!==null)return name63;\n    var fixed64=!identity?r64Fixed(text):null;if(fixed64!==null)return fixed64;')
    p=once(p,'    if(source==="ja"&&(r56Semantic(original,result)||!r55FractionValid(original,result)))return false;',
        '    if(source==="ja"&&(r64TimeReason(original,result)||r56Semantic(original,result)||!r55FractionValid(original,result)))return false;')
    p=once(p,'var header=r62MvHeader(raw,true)||r63UnadornedPlan(raw);',
        'var header=r62MvHeader(raw,true)||r64ColoredNarration(raw)||r63UnadornedPlan(raw);')
    p=once(p,'        if(spaced===plan.flat||/[\\\\\\x1b]/.test(spaced))return null;\n        return translatePreservingControls("ja",spaced,true,priority)',
        '        if(spaced===plan.flat||/[\\\\\\x1b]/.test(spaced)&&!r57ColorPlan(spaced))return null;\n        return translatePreservingControls("ja",spaced,false,priority)')
    p=once(p,'''        var old=r49GroupReady(group);if(old!==null)return Promise.resolve(old);
        // The context key has no line break; the original page is only
        // persisted after the normal number/control/line validator passes.
        return translatePreservingControls("ja",group.text,true,priority).then(function(value){
            if(value!==null&&validTranslation("ja",group.text,value,true))
                return r49Reflow(value,group.rows.length);
            return null;
        });''','''        return r64ContextGroup(group,priority);''')
    p=once(p,'        var npc62=r62NpcConvert(this,raw,original,args);if(npc62!==null)return npc62.value;',
        '        var npc62=r62NpcConvert(this,raw,original,args);if(npc62!==null)return npc62.value;\n        if(r64MenuSafe(this,raw)){surfaceDepth++;try{out=original.apply(this,args);}finally{surfaceDepth--;}return r64MenuProject(this,raw,out);}')
    p=once(p,'hookPixiTextSurface();hookR42CustomWindows();r62InstallStatus();',
        'hookPixiTextSurface();hookR42CustomWindows();r62InstallStatus();r64InstallStatusPicture();r64InstallMenu();')
    p=once(p,'        r63NameCall:r63NameCall,','        r64Fixed:r64Fixed,r64PictureRects:r64PictureRects,r64Stats:r64Stats,\n        r63NameCall:r63NameCall,')
    p=once(p,'        "Ajuste MV: "+r63Stats.fit+" · Sin cabida: "+r63Stats.fitDenied+" · Vocativos: "+r63Stats.names,',
        '        "Ajuste MV: "+r63Stats.fit+" · Sin cabida: "+r63Stats.fitDenied+" · Vocativos: "+r63Stats.names,\n        "Ventanas MV: "+r64Stats.menu+" · Gráfico: "+r64Stats.picture+" · Contexto adicional: "+r64Stats.context,')
    w=source(WORKER)
    w=once(w,'def r55_numeric_surface(lang,original,out):',source("tools/r64_japanese_worker.py.src")+'\ndef r55_numeric_surface(lang,original,out):')
    w=once(w,'    local=r62_fixed(original)\n    if local is not None:return local',
        '    local=r64_fixed(original)\n    if local is not None:return local\n    local=r62_fixed(original)\n    if local is not None:return local')
    w=once(w,'    reason=r53_quality(lang,original,out) or r55_quality(lang,original,out) or r56_semantic(original,out)',
        '    reason=r53_quality(lang,original,out) or r55_quality(lang,original,out) or r56_semantic(original,out) or r64_time_reason(original,out)')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX9-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX10-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix9 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix10 plugin build"')
    t=once(t,'    await testR63JapaneseCoverage();\n    await testR62JapaneseSurfaces();','    await testR64JapaneseCoverage();\n    await testR63JapaneseCoverage();\n    await testR62JapaneseSurfaces();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix9'){",
        source("tools/r64_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix10'){await testR64JapaneseCoverage();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix9'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="567790398043c9d77890c841ab73962482acc5dc77e0090d6751b746fa776ce3")',
        'owner.PluginSHA!="567790398043c9d77890c841ab73962482acc5dc77e0090d6751b746fa776ce3"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    bridges=["cmd/servidor/godot_assets/"+v for v in ("bridge.gd","bridge_modern.gd","bridge_modern47.gd")]
    hashes=sorted({sha((root/v).read_bytes()) for v in bridges})
    for v in bridges:
        gd=source(v)
        gd=once(gd,'                if plan.get("ja_literal",false):\n                    complete=false',
            '                if plan.get("ja_literal",false) or _r64_has_japanese(s):\n                    complete=false')
        gd=once(gd,'func _consider(s: String, rich: bool, full: bool, priority: bool, parsed = null):',
            '''func _r64_has_japanese(s: String) -> bool:
    for i in range(s.length()):
        var cp=s.unicode_at(i)
        if (cp>=0x3040 and cp<=0x30ff) or (cp>=0x3400 and cp<=0x9fff):
            return true
    return false

func _consider(s: String, rich: bool, full: bool, priority: bool, parsed = null):''')
        gd=once(gd,'            elif rejected_sources.has(key):\n                target+=key\n            else:\n                _enqueue(key,true)\n                ready=false',
            '            elif rejected_sources.has(key):\n                target+=key\n                if _r64_has_japanese(source):ready=false\n            else:\n                _enqueue(key,true)\n                ready=false')
        gd=once(gd,'            elif rejected_sources.has(key):\n                target+=key\n            else:\n                _enqueue(key,true)\n                complete=false',
            '            elif rejected_sources.has(key):\n                target+=key\n                if _r64_has_japanese(source):complete=false\n            else:\n                _enqueue(key,true)\n                complete=false')
        updates[v]=gd
    g="cmd/servidor/godot_prepare47.go"
    go=source(g)
    go=once(go,'func godotPrepareExtract(name string,raw []byte,add func(string))bool{',
        source("tools/godot_fix50_story.go.src")+'\nfunc godotPrepareExtract(name string,raw []byte,add func(string))bool{')
    go=once(go,'\tSources []string `json:"sources"`','\tSources []string `json:"sources"`\n\tSpeakers []string `json:"speaker_names,omitempty"`')
    go=once(go,'\t\tfor _,line:=range strings.Split(strings.ReplaceAll(text,"\\r\\n","\\n"),"\\n"){add(line)}',
        '''        normalized:=strings.ReplaceAll(text,"\\r\\n","\\n")
        if values,_,ok:=godotQuotedVNFix50(normalized);ok{for _,line:=range values{add(line)}}else{
            for _,line:=range strings.Split(normalized,"\\n"){add(line)}
        }''')
    go=once(go,'\tseen:=map[string]bool{}\n\tvar readBytes uint64',
        '\tseen:=map[string]bool{}\n\tseenSpeakers:=map[string]bool{}\n\tvar readBytes uint64')
    go=once(go,'\t\tresult.Resources++\n\t\tif len(local)>=godotPrepareLimit',
        '''        result.Resources++
        if ext==".txt"&&godotModern(d.Version){
            if _,names,ok:=godotQuotedVNFix50(strings.ReplaceAll(strings.TrimPrefix(string(raw),"\\ufeff"),"\\r\\n","\\n"));ok{
                for _,name:=range names{if !seenSpeakers[name]&&len(result.Speakers)<512{seenSpeakers[name]=true;result.Speakers=append(result.Speakers,name)}}
            }
        }
\t\tif len(local)>=godotPrepareLimit''')
    go=once(go,'const godotAutoPlanName = "auto-prepare-v5.json"','const godotAutoPlanName = "auto-prepare-v6.json"')
    go=once(go,' destination:=filepath.Join(side,godotAutoPlanName)',
        ' name:=godotAutoPlanName;if !godotModern(d.Version){name="auto-prepare-v5.json"}\n destination:=filepath.Join(side,name)')
    updates[g]=go
    g="cmd/servidor/godot_r1.go"
    gs=source(g)
    gs=once(gs,'func godotModernHistory(value string)bool{return ',
        'func godotModernHistory(value string)bool{return '+''.join('value=="'+h+'"||' for h in hashes))
    updates[g]=gs
    g="cmd/servidor/ui_godot_windows.go"
    updates[g]=once(source(g),'[IA_GODOT_FIX4.9] OPUS local.','[IA_GODOT_FIX5.0] OPUS local.')
    g="worker/godot_runtime.py"
    gr=source(g)
    gr=once(gr,'from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer',
        'from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\nimport godot_japanese as gj')
    gr=once(gr,'        self.identity,self.neural,self.quality=identity,neural,quality\n        self.side=side',
        '''        self.identity,self.neural,self.quality=identity,neural,quality
        self.side=side
        self.jp_names=gj.load_profile(side,ordinary)
        self.jp_policy=self.jp_names is not None
        if self.jp_policy:
            self.identity=hashlib.sha256((identity+"|godot-jp-v6|"+json.dumps(self.jp_names,sort_keys=True,ensure_ascii=True)).encode()).hexdigest()
            self.quality=lambda lang,s,t:gj.reason(quality,lang,s,t,self.jp_names)
            if hasattr(neural,"_translate_many_base"):neural.r49_rpg_japanese=True''')
    gr=once(gr,'                t=self.neural.translate(lang,s)',
        '                t=gj.recover(self.neural,s,self.jp_names,self.quality) if lang=="ja" and self.jp_policy else self.neural.translate(lang,s)')
    compile(gr,g,"exec");updates[g]=gr
    g="worker/godot_prepare.py"
    gp=source(g)
    gp=once(gp,'if set(plan)!={"schema","target_sha256","sources","resources","ignored","limited"}',
        'if set(plan)-{"speaker_names"}!={"schema","target_sha256","sources","resources","ignored","limited"}')
    gp=once(gp,'    missing={"en":[],"ja":[]}',
        '    if getattr(service,"jp_policy",False):\n        for s in sources:service._translate(s)\n        return\n    missing={"en":[],"ja":[]}')
    gp=once(gp,'write_record(marker,{"schema":"ia-godot-prepared-v1","model":identity,',
        'write_record(marker,{"schema":"ia-godot-prepared-v1","model":service.identity,')
    compile(gp,g,"exec");updates[g]=gp
    g="worker/godot_auto_prepare.py"
    ga=source(g)
    ga=once(ga,'    plan_path=side/"auto-prepare-v5.json"',
        '    plan_path=side/"auto-prepare-v6.json"\n    if not ordinary(plan_path):plan_path=side/"auto-prepare-v5.json"')
    compile(ga,g,"exec");updates[g]=ga
    extra={"tools/apply_servidor_r54_fix10.py","tools/r64_japanese_surfaces.js.src","tools/r64_japanese_worker.py.src","tools/r64_japanese_tests.js.src","worker/godot_japanese.py","tools/godot_fix50_story.go.src","cmd/servidor/godot_fix50_test.go","tests/test_r64_japanese.py","docs/SERVIDOR_R54_FIX10.md","tools/probe_r49_fix2_real_model.py","tests/godot_fix49_plan_probe.py"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R64_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R64_SOURCE_COMPOSED",len(paths),"plugin",sha(p.encode("utf8")))
if __name__=="__main__":apply()
