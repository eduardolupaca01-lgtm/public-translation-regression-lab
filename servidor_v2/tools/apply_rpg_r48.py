#!/usr/bin/env python3
"""R48 Japanese-only RPG overlay on the approved Godot Fix4.8 assembly."""
from pathlib import Path
import hashlib,json
import apply_godot_fix48 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r48-japanese-source-state.json"
PLUGIN="plugin/IATraductora.js"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
BASE_PLUGIN_SHA="a7e265fb88cb5b5894bfc79a68e38875eececbb6efd179b59da4fcdd2ac9b00a"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(raw):return raw.replace(b"\r\n",b"\n")
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R48_ANCHOR:"+a[:100])
    return s.replace(a,b,1)
def within(s,start,end,a,b):
    i=s.index(start);j=s.index(end,i+len(start))
    return s[:i]+once(s[i:j],a,b)+s[j:]
def plugin_patch(s,helper):
    s=once(s,'var BUILD_ID="RPG-MVMZ-R42-20261127";','var BUILD_ID="RPG-MVMZ-R48-JA-20261206";')
    s=once(s,'function nameInSpanish(name,identity){',helper+'\nfunction nameInSpanish(name,identity){')
    s=once(s,'    if(identity||actorNames[name]){\n        if(/^[ぁ-ゖァ-ヶー]{2,30}$/.test(name))','    if(identity||actorNames[name]){\n        var reading=r48NameReading(name);if(reading!==null)return reading;\n        if(/^[ぁ-ゖァ-ヶー]{2,30}$/.test(name))')
    s=within(s,'function literalSpeakerLabel(value){','function projectedSpeakerName','value.length>40','value.length>100')
    s=within(s,'function projectedSpeakerName(raw){','function protectMZName', '    if(authoredKanaReadings[raw])return authoredKanaReadings[raw];\n    if(knownNames[raw])return knownNames[raw];','    var reading=r48NameReading(raw);if(reading!==null){if(reading!==raw)r48Stats.names++;return reading;}\n    if(Object.prototype.hasOwnProperty.call(authoredKanaReadings,raw))return raw;\n    if(knownNames[raw])return knownNames[raw];')
    s=within(s,'    function protectIdentity(proto,method){','    if(typeof Window_StatusBase', 'proto[method]=function(){identityDrawDepth++;try{return original.apply(this,arguments);}finally{identityDrawDepth--;}};', 'proto[method]=function(){var prior=r48IdentityPaint;r48IdentityPaint=r48ActorPaint(method==="drawActorName"?arguments[0]:this._battler);identityDrawDepth++;try{return original.apply(this,arguments);}finally{identityDrawDepth--;r48IdentityPaint=prior;}};')
    s=once(s,'function hookNativeSurface(){','function hookNativeSurface(){\n    r48InstallBitmapGlyphs();')
    s=once(s,'function readyIndependentLines(source,text){','function readyIndependentLines(source,text){\n    // A Japanese page is atomic; retain the whole original until complete.\n    if(source==="ja"){r48Stats.pagesKeptWhole++;return null;}')
    s=within(s,'function csvProjectDisplay(text,choice,requestMissing){','function csvPlainLabel','            text=value;','            if(isJapanese(value)&&!r48VariableSafe(value))return null;\n            text=value;')
    s=within(s,'function csvProjectDisplay(text,choice,requestMissing){','function csvPlainLabel','    if(text.indexOf("\\n")>=0){','    if(text.indexOf("\\n")>=0&&!isJapanese(text)){')
    s=within(s,'function choiceDisplay(win,raw,requestMissing){','function firstViewMissing', '    var externalReady=iavraReadyValue(raw,requestMissing);','    var dynamic=r48VariableEntry(raw);\n    if(dynamic!==null){var found=readyText("ja",dynamic);if(found!==null)return found;if(requestMissing)firstViewRequest("ja",dynamic);return null;}\n    var externalReady=iavraReadyValue(raw,requestMissing);')
    s=within(s,'function firstViewMissing(win,raw,choice){','function firstViewWait', '    if(choice&&choiceDisplay(win,raw,true)!==null)return false;','    var dynamic=r48VariableEntry(raw);\n    if(dynamic!==null){if(readyText("ja",dynamic)!==null||rejectedKeys.get("ja\\u0000"+dynamic)===Infinity)return false;firstViewRequest("ja",dynamic);return true;}\n    if(choice&&choiceDisplay(win,raw,true)!==null)return false;')
    s=within(s,'function firstViewMissing(win,raw,choice){','function firstViewWait', '            raw=value;','            if(isJapanese(value)&&!r48VariableSafe(value))return false;\n            raw=value;')
    s=within(s,'function firstViewWait(win){','function hookFirstView','    if(!raw&&!choices.length)return false;','    if(!raw&&!choices.length)return false;\n    if(r48JapaneseText(raw)||choices.some(r48JapaneseText))return r48JapaneseWait(win,m,raw,choices);')
    s=within(s,'function hookChoiceFirstView(){','function hookInputForm','            var limit=state.connected?FIRST_VIEW_LIMIT:FIRST_VIEW_OFFLINE;','            var limit=gate.raw.some(r48JapaneseText)?(state.connected?1800:600):(state.connected?FIRST_VIEW_LIMIT:FIRST_VIEW_OFFLINE);')
    s=once(s,'                if(!scripted&&!entries.length&&tsv.detected&&tsvRef(keys)){','                var dynamic=!scripted&&!entries.length&&!externalEntry?r48VariableEntry(rawText):null;\n                if(dynamic!==null){\n                    var translatedDynamic=readyText("ja",dynamic);\n                    if(translatedDynamic!==null)projection={message:$gameMessage,raw:rawText,text:translatedDynamic,used:false,scripted:true};\n                    else firstViewRequest("ja",dynamic);\n                    source=null;\n                }\n                if(!scripted&&!entries.length&&tsv.detected&&tsvRef(keys)){')
    s=once(s,'        r22EnglishLocale=/^en(?:[_-]|$)/i.test(data.locale||"");','        r48Locale=data.locale||"";\n        r22EnglishLocale=/^en(?:[_-]|$)/i.test(data.locale||"");')
    s=within(s,'function scanDatabase(name,data){','// Parse a large top-level JSON array','            if(typeof row.name==="string"&&row.name.length<=100)actorNames[row.name]=true;','            if(typeof row.name==="string"&&row.name.length<=100){actorNames[row.name]=true;r48ActorIdentities[row.name]=true;literalSpeakerLabel(row.name);}')
    s=once(s,'    prefetchedMap=$dataMap;scanMap($dataMap,true);nextPrefetch();','    prefetchedMap=$dataMap;\n    if(r48JapaneseLocale()){r48ScanLiveMap($dataMap);return;}\n    scanMap($dataMap,true);nextPrefetch();')
    s=once(s,'    if(largeInventory&&activeGameplayScene()&&!cte.enabled)return;','    if(largeInventory&&activeGameplayScene()&&!cte.enabled&&(!r48JapaneseLocale()||csvLiveRequests.size>0))return;')
    s=once(s,'        r42Stats:r42Stats,r42NoticePlan:r42NoticePlan,','        r48Stats:r48Stats,r48Name:function(raw,authored){if(authored)literalSpeakerLabel(raw);return r48NameReading(raw);},\n        r48Learn:learnReadings,r48GlyphCall:r48GlyphCall,r48VariableEntry:r48VariableEntry,\n        r42Stats:r42Stats,r42NoticePlan:r42NoticePlan,')
    return s
def test_patch(s,extra):
    s=once(s,'assert.ok(overlay.textContent.includes("RPG-MVMZ-R42-20261127"));','assert.ok(overlay.textContent.includes("RPG-MVMZ-R48-JA-20261206"),"F10 reports the actual R48 plugin build");assert.ok(!overlay.textContent.includes("RPG-MVMZ-R42-20261127"),"F10 must not report the retired plugin build");')
    a=s.index("async function testR3P2KnownLinesNotHiddenByOnePendingLine(){")
    b=s.index("\nasync function ",a+1)
    part=s[a:b]
    old='"Buenos días.\\n"+missing'
    if part.count(old)!=3:raise RuntimeError("R48_OLD_PARTIAL_TEST_ANCHOR")
    part=part.replace(old,'first+"\\n"+missing')
    part=part.replace("one pending line must not hide a validated ordinary line","one pending Japanese line must not create a mixed-language page")
    s=s[:a]+part+s[b:]
    s=once(s,"(async()=>{\n    if(process.argv.length>2){",extra+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r48-japanese'){await testR48JapaneseContracts();await testR3P2KnownLinesNotHiddenByOnePendingLine();await testR12NativeSpeakerPresentation();return;}\n    if(process.argv.length>2){")
    return once(s,"    await testR30LateRoundscapeHooksAndVerticalText();","    await testR48JapaneseContracts();\n    await testR30LateRoundscapeHooksAndVerticalText();")
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=v for p,v in receipt.items()):
            raise RuntimeError("R48_SOURCE_RECEIPT_CHANGED")
        print("R48_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    for p in (PLUGIN,MAIN,TEST):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R48_BASE_RECEIPT_CHANGED:"+p)
    raw=canonical((root/PLUGIN).read_bytes())
    if sha(raw)!=BASE_PLUGIN_SHA:raise RuntimeError("R48_PLUGIN_BASE_SHA:"+sha(raw))
    helper=(root/"tools/r48_japanese_support.js.src").read_text("utf8")
    tests=(root/"tools/r48_japanese_tests.js.src").read_text("utf8")
    main=(root/MAIN).read_text("utf8")
    main=once(main,'installerBuildID="RPG-MVMZ-R42-20261127"','installerBuildID="RPG-MVMZ-R48-JA-20261206"')
    main=once(main,'packageBuildID="RPG-MVMZ-R47-MULTIENGINE-20261202"','packageBuildID="RPG-MVMZ-R48-MULTIENGINE-20261206"')
    main=once(main,' if chosen==""{return "","",errors.New("IA_SOLO_RPG_MAKER_MV_MZ")}',' if chosen==""{\n  if r48HybridRPG(root){return "","",errors.New("IA_RPG_HIBRIDO_PHASER_MV_ADAPTADOR_PENDIENTE")}\n  return "","",errors.New("IA_SOLO_RPG_MAKER_MV_MZ")\n }')
    updates={PLUGIN:plugin_patch(raw.decode("utf8"),helper),MAIN:main,TEST:test_patch((root/TEST).read_text("utf8"),tests)}
    extra={"tools/apply_rpg_r48.py","tools/r48_japanese_support.js.src","tools/r48_japanese_tests.js.src","cmd/servidor/rpg_r48_hybrid.go","cmd/servidor/rpg_r48_hybrid_test.go","docs/RPG_R48_JAPANESE.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R48_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R48_JAPANESE_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
