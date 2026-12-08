#!/usr/bin/env python3
"""R54 Fix5: preserve native message source, recover exact pages and contain async errors."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix4 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix5-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX4-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX5-20261207"
OLD_SHA="ef82e6f3c98eed3921954f8c6717458f7fa6693a4b1e8a9647518910dd20defc"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R59_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R59_RECEIPT_CHANGED")
        print("R59_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R59_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R59_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r59_japanese_recovery.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'return {raw:raw,flat:flat,count:rows.length,open:open,close:close};','return {raw:raw,flat:flat,count:rows.length,open:open,close:close,rows:rows};')
    p=once(p,'function r58EnvelopeReady(plan){\n    var flat=cachedPart("ja",plan.flat);\n    return flat===null?null:r58EnvelopeJoin(plan,flat);\n}', 'function r58EnvelopeReady(plan){return r59EnvelopeReady(plan);}')
    p=once(p,'''function r58EnvelopeTranslate(plan,priority){
    return translatePreservingControls("ja",plan.flat,true,priority).then(function(value){
        var out=r58EnvelopeJoin(plan,value);
        if(out===null){
            var until=rejectedKeys.get("ja\\u0000"+plan.flat);
            if(until)rejectedKeys.set("ja\\u0000"+plan.raw,until);
        }
        return out;
    });
}''','function r58EnvelopeTranslate(plan,priority){return r59EnvelopeTranslate(plan,priority);}')
    p=once(p,'var inline=r57InlineHeader(text,false);if(inline){var body=readyText(source,inline.body);','var inline=r57InlineHeader(text,false);if(inline){var old59=r59ExactPage(text);if(old59!==null)return old59;var body=readyText(source,inline.body);')
    p=once(p,'Object.keys(knownNames).forEach(function(k){if(k.length>=2)lookup[k]=knownNames[k];});','Object.keys(knownNames).forEach(function(k){if(k.length>=2&&text.indexOf(k)>=0)lookup[k]=knownNames[k];});')
    p=once(p,r'if(k.length<2||!/^[ァ-ヶー]+$|^[\u3400-\u9fff々]{2,12}$/.test(k))return;',r'if(k.length<2||text.indexOf(k)<0||!/^[ァ-ヶー]+$|^[\u3400-\u9fff々]{2,12}$/.test(k))return;')
    p=once(p,'''        var start=text.indexOf(name);
        if(start<0)return false;
        // Avoid counting a name just because it is embedded in another word.
        if(start>0&&/[a-záéíóúñ]/i.test(text.charAt(start-1)))return false;
        var end=start+name.length;
        if(end<text.length&&/[a-záéíóúñ]/i.test(text.charAt(end)))return false;''','''        var start=text.indexOf(name),found=false;
        while(start>=0){
            var end=start+name.length;
            if(!(start>0&&/[a-záéíóúñ]/i.test(text.charAt(start-1)))&&
               !(end<text.length&&/[a-záéíóúñ]/i.test(text.charAt(end)))){found=true;break;}
            start=text.indexOf(name,start+1);
        }
        if(!found)return false;''')
    p=once(p,'''                if(r&&containsNames(r.translated,prepared.needed)&&
                   acceptCache(source,text,r.translated,false,true)){
                    state.received++;resolve(cache.get(key));
                }else {if(source==="ja")r52Stats.bridgeRejected++;stop(true);}''','''                r59ProtectWire(function(){
                    if(r&&containsNames(r.translated,prepared.needed)&&
                       acceptCache(source,text,r.translated,false,true)){
                        state.received++;resolve(cache.get(key));
                    }else {if(source==="ja")r52Stats.bridgeRejected++;stop(true);}
                },function(){stop(false);});''')
    p=once(p,'    requestVisible(source,text).then(function(){\n        csvLiveRequests.delete(key);nextPrefetch();','    Promise.resolve().then(function(){return requestVisible(source,text);}).then(function(){\n        csvLiveRequests.delete(key);nextPrefetch();')
    p=once(p,'        csvLiveRequests.delete(key);state.errors++;nextPrefetch();\n    });','        csvLiveRequests.delete(key);state.errors++;r59Fault("VISIBLE_REQUEST",arguments[0]);nextPrefetch();\n    });')
    p=once(p,'if(source==="ja"&&r49HelpState(this))projection={message:$gameMessage,raw:rawText,text:old,used:false,scripted:true};','if(source==="ja"&&r58ContextPage(text))projection={message:$gameMessage,raw:rawText,text:old,used:false,r59Native:true};\n                        else if(source==="ja"&&r49HelpState(this))projection={message:$gameMessage,raw:rawText,text:old,used:false,scripted:true};')
    p=once(p,'''                            if(ticket&&win._iaLateTicket===ticket&&typeof result==="string"&&result!==text&&
                               validTranslation(source,text,result,true))ticket.result=result;''','''                            try{
                                if(ticket&&win._iaLateTicket===ticket&&typeof result==="string"&&result!==text&&
                                   validTranslation(source,text,result,true))ticket.result=result;
                            }catch(error){r59Fault("LATE_RESULT",error);if(win._iaLateTicket===ticket)hideLate(win);}''')
    p=once(p,'else{state.shown++;if(projection.questTxt){}else if(projection.scripted)scriptStats.shown++;else tsv.shown++;}','else{state.shown++;if(projection.questTxt||projection.r59Native){}else if(projection.scripted)scriptStats.shown++;else tsv.shown++;}')
    p=once(p,'        }catch(_){state.errors++;}\n        var out,previousProjection=tsvProjection;','        }catch(error){state.errors++;r59Fault("NATIVE_PREPARE",error);projection=null;}\n        var out,previousProjection=tsvProjection;')
    p=once(p,'        r58HeaderLabel:r58HeaderLabel,','        r59Stats:r59Stats,r59Cache:function(raw,out){return acceptCache("ja",raw,out,true,false);},r59Pending:function(){return r59Pages.size;},r59ProtectWire:r59ProtectWire,\n        r58HeaderLabel:r58HeaderLabel,')
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX4-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX5-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix4 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix5 plugin build"')
    t=once(t,'    await testR58JapaneseSpeakerContext();\n    await testR57JapaneseMarkupAndHeaders();','    await testR59JapaneseRecovery();\n    await testR58JapaneseSpeakerContext();\n    await testR57JapaneseMarkupAndHeaders();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix4'){",
        source("tools/r59_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix5'){await testR59JapaneseRecovery();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix4'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="2a06887333226020b9f3960932ec78a86e92ee5e82b76ba24675010be1579b3f")',
        'owner.PluginSHA!="2a06887333226020b9f3960932ec78a86e92ee5e82b76ba24675010be1579b3f"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix5.py","tools/r59_japanese_recovery.js.src","tools/r59_japanese_tests.js.src","docs/RPG_R54_FIX5.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R59_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R59_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
