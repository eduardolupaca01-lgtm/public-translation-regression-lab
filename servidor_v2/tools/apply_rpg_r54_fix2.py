#!/usr/bin/env python3
"""R54 Fix2: general typed RPG terminology, ruby readings and title sprites."""
from pathlib import Path
import hashlib,json
import apply_rpg_r54_fix1 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix2-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX1-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX2-20261207"
OLD_SHA="8f842739aad8d2bffefa769199a26cb020338b9eb73b991e1a3df55d9bd6595e"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R56_ANCHOR:"+a[:140])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R56_RECEIPT_CHANGED")
        print("R56_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R56_BASE_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R56_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    lex=json.loads((root/"tools/r56_rpg_terms.json").read_text("utf8"))
    helper=(root/"tools/r56_japanese_display.js.src").read_text("utf8").replace("__LEX__",json.dumps(lex,ensure_ascii=False,separators=(",",":")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',helper+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    var r54=!identity&&!actorNames[text]?r54Term(text):null;', '    var r56=!identity&&!actorNames[text]?r56Fixed(text):null;if(r56!==null)return r56;\n    var r54=!identity&&!actorNames[text]?r54Term(text):null;')
    p=once(p,'    if(source==="ja"&&!r55FractionValid(original,result))return false;', '    if(source==="ja"&&(r56Semantic(original,result)||!r55FractionValid(original,result)))return false;')
    p=once(p,'function learnReadings(text){\n    if(typeof text!=="string")return;', 'function learnReadings(text){\n    if(typeof text!=="string")return;\n    r56LearnRuby(text);')
    p=once(p,'        if(player&&typeof player.name==="function"&&player.name()===raw)return raw;\n    }catch(_){return raw;}',
        '        if(player&&typeof player.name==="function"&&player.name()===raw&&!r56FixedPlayer(raw))return raw;\n    }catch(_){return raw;}')
    p=once(p,'if(id===1||!def||def.name!==raw||!r48ActorIdentities[raw])return null;', 'if(id===1&&!r56FixedPlayer(raw)||!def||def.name!==raw||!r48ActorIdentities[raw])return null;')
    p=once(p,'    var role=r49RoleLabel(raw);if(role!==null){r49Stats.roleLabels++;return role;}', '    var role=r49RoleLabel(raw);if(role!==null){r49Stats.roleLabels++;return role;}\n    if(/^(?:体育教師|体育の先生|担任|担任教師|校長|学園長|教頭|教師|教員|野球部|部員)$/.test(raw))return r56Fixed(raw);')
    p=once(p,'    r49InstallNativeHooks();r50InstallChoiceHelp();r51InstallBattlePictureLog();','    r49InstallNativeHooks();r50InstallChoiceHelp();r51InstallBattlePictureLog();r56InstallTitle();')
    # Exact deterministic UI phrases win even over old cached/approved
    # neural answers. External localization profiles keep their precedence.
    p=once(p,'function cachedPart(source,text){\n    if(remNativeSpanishText(text)||source==="en"&&r25ClearlySpanish(text)&&!r25DeclaredEnglish(text))return text;', 'function cachedPart(source,text){\n    if(remNativeSpanishText(text)||source==="en"&&r25ClearlySpanish(text)&&!r25DeclaredEnglish(text))return text;\n    if(source==="ja"&&!externalTables()&&!cte.enabled&&!actorNames[text]){var local=r56Fixed(text);if(local!==null)return local;}')
    p=once(p,'function readyText(source,text){\n    if(typeof hexChoicePlans', 'function readyText(source,text){\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=r56LearnRuby(text);if(ruby){var clean=readyText(source,ruby.body);if(clean!==null&&validTranslation(source,text,clean,true))return clean;}}\n    if(typeof hexChoicePlans')
    p=once(p,'    if(ready!==null)return Promise.resolve(ready);\n    if(typeof hexChoicePlans', '    if(ready!==null)return Promise.resolve(ready);\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=r56LearnRuby(text);if(ruby)return translatePreservingControls(source,ruby.body,skipPlan,priority).then(function(out){return out!==null&&acceptCache(source,text,out,true,true)?out:null;});}\n    if(typeof hexChoicePlans')
    # Typed exact card UI on any native window or bitmap. It is synchronous,
    # with no cache wait or mutation of the card/item itself.
    p=once(p,'    if(identity)return isMZ?text:nameInSpanish(text,true)||text;\n    var source=languageFor(text);','    if(identity)return isMZ?text:nameInSpanish(text,true)||text;\n    var local=!actorNames[text]?r56Fixed(text):null;if(local!==null)return local;\n    var source=languageFor(text);')
    p=once(p,'            var args=Array.prototype.slice.call(arguments),raw=typeof args[0]==="string"?args[0]:null;\n            if(raw&&!identityDrawDepth&&statusPresentationScope()){',
        '            var args=Array.prototype.slice.call(arguments),raw=typeof args[0]==="string"?args[0]:null;\n            var r56=raw&&!identityDrawDepth&&!actorNames[raw]&&!externalTables()&&!cte.enabled&&!/[\\\\\\x1b]/.test(raw)?r56Fixed(raw):null;\n            if(r56!==null){args[0]=r56;return callBitmapDraw(this,args);}\n            if(raw&&!identityDrawDepth&&statusPresentationScope()){')
    p=once(p,'            var bitmap=this,args=Array.prototype.slice.call(arguments),label=null;\n            if(!identityDrawDepth&&statusPresentationScope())',
        '            var bitmap=this,args=Array.prototype.slice.call(arguments),label=null;\n            var r56=typeof text==="string"&&!identityDrawDepth&&!actorNames[text]&&!externalTables()&&!cte.enabled&&!/[\\\\\\x1b]/.test(text)?r56Fixed(text):null;\n            if(r56!==null){args[0]=r56;return withQuestGlyphs(bitmap,r56,function(){return measure.apply(bitmap,args);});}\n            if(!identityDrawDepth&&statusPresentationScope())')
    p=once(p,'function r42NativeSurface(win,raw,request){\n    if(r42BattleScope(win)){',
        'function r42NativeSurface(win,raw,request){\n    if(!inputFormActive()&&!identityDrawDepth&&!actorNames[raw]&&!externalTables()&&!cte.enabled){var label=r56Fixed(raw);if(label!==null)return label;}\n    if(r42BattleScope(win)){')
    p=once(p,'        r55Stats:r55Stats,r55Pages:r55CollectPages,','        r56Fixed:r56Fixed,r56Semantic:r56Semantic,r56RubyPlan:r56RubyPlan,r56Learn:r56LearnRuby,r56TitlePaint:r56TitlePaint,r56Stats:r56Stats,\n        r55Stats:r55Stats,r55Pages:r55CollectPages,')
    w=source(WORKER)
    extra=(root/"tools/r56_japanese_worker.py.src").read_text("utf8").replace("__LEX__",repr(lex))
    w=once(w,'def r50_playthrough(original):',extra+'\ndef r50_playthrough(original):')
    w=once(w,'    role=r54_role_label(original)\n    if role is not None:return role', '    role=r54_role_label(original)\n    if role is not None:return role\n    local=r56_fixed(original)\n    if local is not None:return local')
    w=once(w,'    reason=r53_quality(lang,original,out) or r55_quality(lang,original,out)', '    reason=r53_quality(lang,original,out) or r55_quality(lang,original,out) or r56_semantic(original,out)')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
       'packageBuildID="RPG-MVMZ-R54-FIX1-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX2-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix1 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix2 plugin build"')
    t=once(t,'    await testR54Fix1HelpAndLivePages();\n    await testR54PictureAndJapaneseRoles();','    await testR56JapaneseCardsAndReadings();\n    await testR54Fix1HelpAndLivePages();\n    await testR54PictureAndJapaneseRoles();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix1'){",(root/"tools/r56_japanese_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix2'){await testR56JapaneseCardsAndReadings();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix1'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="adc751e571d1005fefe8021b533bf2b5c8719bbc10bb9189488d0ee688e9486f")','owner.PluginSHA!="adc751e571d1005fefe8021b533bf2b5c8719bbc10bb9189488d0ee688e9486f"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix2.py","tools/r56_rpg_terms.json","tools/r56_japanese_display.js.src","tools/r56_japanese_worker.py.src","tools/r56_japanese_tests.js.src","tests/test_r56_japanese.py","tools/probe_r54_picture_canvas.py","tools/probe_rpg_r49_package.py","docs/RPG_R54_JAPANESE.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R56_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R56_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
