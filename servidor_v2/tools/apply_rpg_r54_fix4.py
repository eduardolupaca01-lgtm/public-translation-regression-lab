#!/usr/bin/env python3
"""R54 Fix4: typed Japanese identity, contextual quoted pages and numeric units."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix3 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix4-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX3-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX4-20261207"
OLD_SHA="2a06887333226020b9f3960932ec78a86e92ee5e82b76ba24675010be1579b3f"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R58_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def section(s,begin,end,replacement):
    if s.count(begin)!=1 or s.count(end)!=1:raise RuntimeError("R58_SECTION:"+begin)
    a=s.index(begin);b=s.index(end,a)
    return s[:a]+replacement+s[b:]
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R58_RECEIPT_CHANGED")
        print("R58_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R58_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R58_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    helper=source("tools/r58_japanese_dialogue.js.src")
    p=once(p,"function stableDisplay(text,identity){",helper+"\nfunction stableDisplay(text,identity){")
    p=section(p,"function r57InlineHeader(raw,learn){","function r57KeywordCanonical(raw){",'''function r57InlineHeader(raw,learn){
    var h=r58HeaderParts(raw);if(!h||h.body===undefined||!r58Enabled())return null;
    if(learn&&!r58LearnHeader(h))return null;
    return r57InlineNames[h.name]?h:null;
}
''')
    p=once(p,'    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var role=roleLabel(name);',
        '    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var typed58=r58NameLabel(name);if(typed58!==null)return typed58;\n    var role=roleLabel(name);')
    p=once(p,'function stableDisplay(text,identity){\n    if(typeof text!=="string"||!text)return null;',
        'function stableDisplay(text,identity){\n    if(typeof text!=="string"||!text)return null;\n    var header58=r58HeaderLabel(text);if(header58!==null)return header58;')
    p=section(p,"function prepareNamedDialogue(text,source){","function containsNames(output,expected){",r'''function prepareNamedDialogue(text,source){
    var output={text:text,needed:[]};
    if(source!=="ja"||!isJapanese(text))return output;
    var typed=r58NameLookup(text),lookup=typed.lookup;
    var keys=Object.keys(lookup).sort(function(a,b){return b.length-a.length;});
    var escaped=keys.map(function(k){return k.replace(/[.*+?^$()|[\]\\]/g,"\\$&");});
    if(!escaped.length)return output;
    var used=[];
    var rewritten=text.replace(new RegExp(escaped.join("|"),"g"),function(k,at,original){
        if(typed.typed[k]&&!r58NameBoundary(k,at,original))return k;
        var reading=lookup[k];
        if(used.indexOf(reading)<0)used.push(reading);
        return " "+reading+" ";
    });
    output.text=rewritten.replace(/[ \t]{2,}/g," ");
    output.needed=used;
    return output;
}
''')
    p=once(p,'    var fixed=stableDisplay(original,false);\n    if(fixed!==null&&fixed!==result)return false;',
        '    var fixed=stableDisplay(original,false);\n    if(fixed!==null&&fixed!==result)return false;\n    if(source==="ja"&&r58Enabled()){\n        var header58=r57InlineHeader(original,false);\n        if(header58){var expected58=(nameInSpanish(header58.name)||header58.name)+header58.separator;\n            if(result.indexOf(expected58)!==0)return false;}\n    }')
    p=once(p,'    if(approvedKeys.has(key))return approvedKeys.get(key);\n    var fixed=stableDisplay(text,false);',
        '    var label58=source==="ja"?r58HeaderLabel(text):null;if(label58!==null)return label58;\n    if(approvedKeys.has(key))return approvedKeys.get(key);\n    var fixed=stableDisplay(text,false);')
    p=once(p,'        var inline=r57InlineHeader(text,false);if(inline){var body=readyText(source,inline.body);if(body!==null){var merged=(nameInSpanish(inline.name)||inline.name)+inline.separator+body;if(acceptCache(source,text,merged,true,true))return merged;}}',
        '        var inline=r57InlineHeader(text,false);if(inline){var body=readyText(source,inline.body);if(body!==null){var merged=(nameInSpanish(inline.name)||inline.name)+inline.separator+body;if(acceptCache(source,text,merged,true,true))return merged;}if(r58EnvelopePlan(inline.body))return null;}\n        var envelope58=r58EnvelopePlan(text);if(envelope58)return r58EnvelopeReady(envelope58);')
    p=once(p,'        var keyword=r57KeywordCanonical(text);if(keyword!==null)return translatePreservingControls(source,keyword,skipPlan,priority)',
        '        var envelope58=!skipPlan?r58EnvelopePlan(text):null;if(envelope58)return r58EnvelopeTranslate(envelope58,priority);\n        var keyword=r57KeywordCanonical(text);if(keyword!==null)return translatePreservingControls(source,keyword,skipPlan,priority)')
    p=once(p,'            if(!out)return null;\n            var name=nameInSpanish(speaker.name)||speaker.name;',
        '            if(!out){var until=rejectedKeys.get(source+"\\u0000"+speaker.body);if(until)rejectedKeys.set(key,until);return null;}\n            var name=nameInSpanish(speaker.name)||speaker.name;')
    p=once(p,'var contextual=!special&&r49ContextPlan(parts.join("\\n"));',
        'var contextual=!special&&(r58ContextPage(parts.join("\\n"))||r49ContextPlan(parts.join("\\n")));')
    p=once(p,'!(source==="ja"&&r49ContextPlan(raw))','!(source==="ja"&&(r58ContextPage(raw)||r49ContextPlan(raw)))')
    p=once(p,'if(id===1&&!r56FixedPlayer(raw)||!def||def.name!==raw||!r48ActorIdentities[raw])return null;',
        'if(id===1&&!r56FixedPlayer(raw)&&!r58StaticActor(raw)||!def||def.name!==raw||!r48ActorIdentities[raw])return null;')
    p=once(p,'var shown=r50AuthoredName(raw)||r48NameReading(raw);',
        'var shown=r58NameLabel(raw)||r50AuthoredName(raw)||r48NameReading(raw);')
    p=once(p,'        r57Fixed:r57Fixed,','        r58HeaderLabel:r58HeaderLabel,r58Envelope:r58EnvelopePlan,r58Prepare:function(raw){return prepareNamedDialogue(raw,"ja");},r58Valid:function(raw,out){return validTranslation("ja",raw,out,true);},r58Stats:r58Stats,\n        r57Fixed:r57Fixed,')
    w=source(WORKER)
    w=once(w,"def r55_numeric_surface(lang,original,out):",source("tools/r58_japanese_worker.py.src")+"\ndef r55_numeric_surface(lang,original,out):")
    w=once(w,'    out=r55_fraction_surface(original,out)','    out=r58_age_course_surface(lang,original,out)\n    out=r55_fraction_surface(original,out)')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX3-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX4-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix3 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix4 plugin build"')
    t=once(t,'    await testR57JapaneseMarkupAndHeaders();\n    await testR56JapaneseCardsAndReadings();','    await testR58JapaneseSpeakerContext();\n    await testR57JapaneseMarkupAndHeaders();\n    await testR56JapaneseCardsAndReadings();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix3'){",
        source("tools/r58_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix4'){await testR58JapaneseSpeakerContext();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix3'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="135d7f90caac38c8754235ed0095b00457a3cbbb9413c4aa3e04e3a5413a8fab")',
        'owner.PluginSHA!="135d7f90caac38c8754235ed0095b00457a3cbbb9413c4aa3e04e3a5413a8fab"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix4.py","tools/r58_japanese_dialogue.js.src","tools/r58_japanese_worker.py.src","tools/r58_japanese_tests.js.src","tests/test_r58_japanese.py","docs/RPG_R54_FIX4.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R58_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R58_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
