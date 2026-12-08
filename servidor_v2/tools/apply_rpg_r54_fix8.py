#!/usr/bin/env python3
"""R54 Fix8: native MV speaker pages, exact counters and custom window coverage."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix7 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix8-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX7-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX8-20261207"
OLD_SHA="312433f861ab405346de9fcd5bf81253f4e2d333af33300e53b0fbf34c81fe27"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R62_ANCHOR:"+a[:180])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R62_RECEIPT_CHANGED")
        print("R62_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R62_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R62_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r62_japanese_surfaces.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    var header58=r58HeaderLabel(text);if(header58!==null)return header58;',
        '    var header58=r58HeaderLabel(text);if(header58!==null)return header58;\n    var r62=!identity&&!actorNames[text]&&r58Enabled()?r62Fixed(text):null;if(r62!==null)return r62;')
    p=once(p,'    return !!r58EnvelopePlan(h?h.body:raw);','    return !!r58EnvelopePlan(h?h.body:raw)||!!r62PagePlan(raw);')
    p=once(p,'    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var keyword=r57KeywordCanonical(text);',
        '    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var plan62=r62PagePlan(text);if(plan62){var ready62=r62PageReady(plan62);if(ready62!==null)return ready62;}\n        var keyword=r57KeywordCanonical(text);')
    p=once(p,'    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var envelope58=!skipPlan?r58EnvelopePlan(text):null;',
        '    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var plan62=!skipPlan?r62PagePlan(text):null;if(plan62)return r62TranslatePage(plan62,priority).then(function(v){return v!==null?v:translatePreservingControls(source,text,true,priority);});\n        var envelope58=!skipPlan?r58EnvelopePlan(text):null;')
    nested_old=r'\\n[cr]?<[^\\<>\r\n]{1,75}>'
    nested_new=r'\\n[cr]?<(?:\\n\[\d{1,5}\]|[^\\<>\r\n]{1,75})>'
    if p.count(nested_old)!=4:raise RuntimeError("R62_NESTED_NAME_ANCHORS")
    p=p.replace(nested_old,nested_new)
    p=once(p,'        if(knownNames[name])return knownNames[name];\n        var explicit=',
        '        var r62=r62ActorReading(name);if(r62!==null)return r62;\n        if(knownNames[name])return knownNames[name];\n        var explicit=')
    p=once(p,'    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var typed58=',
        '    var r62=(identity||actorNames[name])?r62ActorReading(name):null;if(r62!==null)return r62;\n    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var typed58=')
    p=once(p,'    if(!r56StaticActor||inputFormActive()||!r48JapaneseLocale())return false;',
        '    if(r62FixedActor(raw))return true;\n    if(!r56StaticActor||inputFormActive()||!r48JapaneseLocale())return false;')
    p=once(p,'    r56ResolveProfile();r56ReadRubyCatalog();','    r56ResolveProfile();r56ReadRubyCatalog();r62ResolveActorProfile();')
    p=once(p,'        var args=Array.prototype.slice.call(arguments),raw=args[0],csv=csvWindowEligible(this),choice=csv&&csvWindowChoice(this),out;',
        '        var args=Array.prototype.slice.call(arguments),raw=args[0],csv=csvWindowEligible(this),choice=csv&&csvWindowChoice(this),out;\n        var npc62=r62NpcConvert(this,raw,original,args);if(npc62!==null)return npc62.value;')
    p=once(p,'        if(cmd.code===108){r49RememberChoiceHelp(list,i,priority);r51RememberBattlePicture(list,i,priority);continue;}',
        '        if(cmd.code===122)r62StatusLiteral(cmd,priority);\n        if(cmd.code===108){r62RememberNpc(list,i,priority);r49RememberChoiceHelp(list,i,priority);r51RememberBattlePicture(list,i,priority);continue;}')
    p=once(p,'    hookPixiTextSurface();hookR42CustomWindows();','    hookPixiTextSurface();hookR42CustomWindows();r62InstallStatus();')
    p=once(p,'        "Páginas JA: "+r61Stats.pages+" · Contexto: "+r61Stats.firstPaint+" · Límite: "+r61Stats.timeouts,',
        '        "Páginas JA: "+r61Stats.pages+" · Contexto: "+r61Stats.firstPaint+" · Límite: "+r61Stats.timeouts,\n        "MV: "+r62Stats.pages+" · NPC: "+(r62Stats.npc+r62Stats.npcLate)+" · Estado: "+r62Stats.status+" · Actor: "+r62Stats.actor,')
    p=once(p,'        r61Stats:r61Stats,r61WaitBudget:r61WaitBudget,',
        '        r62Plan:r62PagePlan,r62NpcBodies:r62NpcBodies,r62MatchProfile:r62MatchProfile,r62Stats:r62Stats,\n        r61Stats:r61Stats,r61WaitBudget:r61WaitBudget,')
    w=source(WORKER)
    w=once(w,'def r55_numeric_surface(lang,original,out):',source("tools/r62_japanese_worker.py.src")+'\ndef r55_numeric_surface(lang,original,out):')
    w=once(w,'    out=r58_age_course_surface(lang,original,out)\n    out=r55_fraction_surface(original,out)',
        '    out=r62_counter_surface(lang,original,out)\n    out=r58_age_course_surface(lang,original,out)\n    out=r55_fraction_surface(original,out)')
    w=once(w,'    local=r57_fixed(original)\n    if local is not None:return local',
        '    local=r62_fixed(original)\n    if local is not None:return local\n    local=r57_fixed(original)\n    if local is not None:return local')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX7-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX8-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix7 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix8 plugin build"')
    t=once(t,'    await testR61NativePageCoalescing();\n    await testR60NamedWorkerContract();',
        '    await testR62JapaneseSurfaces();\n    await testR61NativePageCoalescing();\n    await testR60NamedWorkerContract();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix7'){",
        source("tools/r62_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix8'){await testR62JapaneseSurfaces();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix7'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="019f36511182afeb6343d4abe5c56eaa46d9e2c937ccb4c4ce6e607561ec3f2a")',
        'owner.PluginSHA!="019f36511182afeb6343d4abe5c56eaa46d9e2c937ccb4c4ce6e607561ec3f2a"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix8.py","tools/r62_japanese_surfaces.js.src","tools/r62_japanese_worker.py.src","tools/r62_japanese_tests.js.src","tests/test_r62_japanese.py","tools/probe_r49_fix2_real_model.py","tools/probe_rpg_r49_package.py","tools/probe_r54_picture_canvas.py","docs/RPG_R54_FIX8.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R62_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R62_SOURCE_COMPOSED",len(paths),"plugin",sha(p.encode("utf8")))
if __name__=="__main__":apply()
