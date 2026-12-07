#!/usr/bin/env python3
"""R54 Fix3: reusable native Japanese markup, speaker headers and display contracts."""
from pathlib import Path
import hashlib,json
import apply_rpg_r54_fix2 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix3-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX2-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX3-20261207"
OLD_SHA="135d7f90caac38c8754235ed0095b00457a3cbbb9413c4aa3e04e3a5413a8fab"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R57_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R57_RECEIPT_CHANGED")
        print("R57_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R57_BASE_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R57_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    lex=json.loads((root/"tools/r57_rpg_display.json").read_text("utf8"))
    helper=(root/"tools/r57_japanese_display.js.src").read_text("utf8").replace("__TERMS__",json.dumps(lex["terms"],ensure_ascii=False,separators=(",",":"))).replace("__READINGS__",json.dumps(lex["readings"],ensure_ascii=False,separators=(",",":")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',helper+'\nfunction stableDisplay(text,identity){')
    p=once(p,'function r56Fixed(raw){\n    if(typeof raw!=="string"||raw.length>450)return null;',
        'function r56Fixed(raw){\n    var extended=r57Fixed(raw);if(extended!==null)return extended;\n    if(typeof raw!=="string"||raw.length>450)return null;')
    p=once(p,'if(/^[ぁ-ゖァ-ヶー]{1,30}$/.test(name))return romanizeKana(name);\n        return null;',
        'if(/^[ぁ-ゖァ-ヶー]{1,30}$/.test(name))return romanizeKana(name);\n        return r57FallbackName(name);')
    p=once(p,'    if(identity){var common=r54Role(name);if(common!==null)return common;}',
        '    if(identity||r57InlineNames[name]){var common=r54Role(name);if(common!==null)return common;}')
    p=once(p,'function speakerHeader(text){\n    if(typeof text!=="string"||text.length<5)return null;',
        'function speakerHeader(text){\n    if(typeof text!=="string"||text.length<5)return null;\n    var inline=r57InlineHeader(text,false);if(inline)return inline;')
    p=once(p,'            // Same exact group and component fragments used by native rendering.',
        '            if(code===401&&parts.length>1&&i-parts.length>=0&&list[i-parts.length]&&list[i-parts.length].code===101)r57InlineHeader(parts.join("\\n"),true);\n            // Same exact group and component fragments used by native rendering.')
    p=once(p,'                var raw=rows.join("\\n");\n                if(raw.length<=1800&&hasJapaneseProse(raw)',
        '                var raw=rows.join("\\n");r57InlineHeader(raw,true);\n                if(raw.length<=1800&&hasJapaneseProse(raw)')
    p=once(p,'function validTranslation(source,original,result,composed){',
        'function validTranslation(source,original,result,composed){\n    if(source==="ja"&&typeof original==="string"&&!externalTables()&&!cte.enabled){var k=r57KeywordCanonical(original);if(k!==null){original=k;result=r57KeywordCanonical(result)||result;}}')
    p=once(p,'function readyText(source,text){\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=',
        'function readyText(source,text){\n    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var keyword=r57KeywordCanonical(text);if(keyword!==null){var k=readyText(source,keyword);return k!==null&&validTranslation(source,text,k,true)?k:null;}\n        var inline=r57InlineHeader(text,false);if(inline){var body=readyText(source,inline.body);if(body!==null){var merged=(nameInSpanish(inline.name)||inline.name)+inline.separator+body;if(acceptCache(source,text,merged,true,true))return merged;}}\n    }\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=')
    p=once(p,'    if(exact!==null)return exact;\n    var csvEquivalent=csvAlternateReady(source,text);',
        '    if(exact!==null)return exact;\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var color=r57ColorPlan(text);if(color){var rich=r57ColorReady(color);if(rich!==null)return rich;}}\n    var csvEquivalent=csvAlternateReady(source,text);')
    p=once(p,'    if(ready!==null)return Promise.resolve(ready);\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=',
        '    if(ready!==null)return Promise.resolve(ready);\n    if(source==="ja"&&!externalTables()&&!cte.enabled){\n        var keyword=r57KeywordCanonical(text);if(keyword!==null)return translatePreservingControls(source,keyword,skipPlan,priority).then(function(v){if(v!==null&&acceptCache(source,text,v,true,true)){r57Stats.keyword++;return v;}return null;});\n        var color=!skipPlan?r57ColorPlan(text):null;if(color)return r57ColorTranslate(color,priority).then(function(v){if(v!==null&&acceptCache(source,text,v,true,true)){r57Stats.context++;return v;}return translatePreservingControls(source,text,true,priority);});\n    }\n    if(source==="ja"&&!externalTables()&&!cte.enabled){var ruby=')
    # Blank rows are layout, not failed semantic fragments. Existing
    # contextual reflow is still limited to plain control-free groups.
    p=once(p,'        return !row||row!==row.trim()||!isJapanese(row)||actorNames[row]||row.length>300;',
        '        return row.trim()&&(row!==row.trim()||!isJapanese(row)||actorNames[row]||row.length>300);')
    p=once(p,'    var groups=[],parts=[rows[0]];\n    for(var i=1;i<rows.length;i++){\n        if(/[。！？!?…」』）)]$/.test(rows[i-1])){\n            groups.push({rows:parts,text:parts.join("")});parts=[];\n        }\n        parts.push(rows[i]);\n    }\n    groups.push({rows:parts,text:parts.join("")});',
        '    var groups=[],parts=[];\n    function flush(){if(parts.length){groups.push({rows:parts,text:parts.join("")});parts=[];}}\n    rows.forEach(function(row,i){\n        if(!row.trim()){flush();groups.push({rows:[row],text:row,blank:true});return;}\n        if(i&&/[。！？!?…」』）)]$/.test(rows[i-1]))flush();\n        parts.push(row);\n    });flush();')
    p=once(p,'function r49GroupReady(group){\n    // Prefer','function r49GroupReady(group){\n    if(group.blank)return group.rows.slice();\n    // Prefer')
    p=once(p,'function nativeRenderParts(text){\n    if(typeof text!=="string"||text.length>1800)return null;',
        'function nativeRenderParts(text){\n    if(typeof text!=="string"||text.length>1800)return null;\n    if(!externalTables()&&!cte.enabled)text=r57KeywordCanonical(text)||text;')
    p=once(p,'ticket.r49Help||r52PlainMessage(ticket.original)||r55PlainPage(ticket.original)',
        'ticket.r49Help||r52PlainMessage(ticket.original)||r55PlainPage(ticket.original)||r57RichPage(ticket.original)')
    p=once(p,'function inputFormActive(){\n    if(builtinNameInputActive())return true;',
        'function inputFormActive(){\n    if(r57NumberInputActive(null)||builtinNameInputActive())return true;')
    p=once(p,'function displayLate(win){\n    var ticket=win._iaLateTicket;if(!ticket)return;',
        'function displayLate(win){\n    var ticket=win._iaLateTicket;if(!ticket)return;\n    if(r57NumberInputActive(win)){hideLate(win);return;}')
    p=once(p,'if(isMZ&&(cmd.code===357||cmd.code===355||cmd.code===122)){\n            scriptScanCommand(cmd,list[i+1],priority);continue;',
        'if(isMZ&&(cmd.code===357||cmd.code===355||cmd.code===122)){\n            r57NoticeRemember(cmd,priority);scriptScanCommand(cmd,list[i+1],priority);continue;')
    p=once(p,'function r42NativeSurface(win,raw,request){\n    if(!inputFormActive()', 
        'function r42NativeSurface(win,raw,request){\n    var notice57=r57NoticeProject(win,raw,request);if(notice57!==null)return notice57;\n    if(!inputFormActive()')
    p=once(p,'    if(group.kind==="help")return r55HelpRects(group,name,w,h);',
        '    if(group.kind==="phase")return r57PhaseRects(group,name,w,h);\n    if(group.kind==="help")return r55HelpRects(group,name,w,h);')
    p=once(p,'keys.some(function(k){return !/^[A-Za-z0-9_-]{1,80}$/.test(k);})',
        'keys.some(function(k){return group.kind==="phase"?!/^[朝夜][12]$/.test(k):!/^[A-Za-z0-9_-]{1,80}$/.test(k);})')
    p=once(p,'        r56Fixed:r56Fixed,r56Semantic:r56Semantic,',
        '        r57Fixed:r57Fixed,r57Keyword:r57KeywordCanonical,r57Header:r57InlineHeader,r57ColorPlan:r57ColorPlan,r57ColorJoin:r57ColorJoin,r57Number:r57NumberInputActive,r57Notice:r57NoticeProject,r57Stats:r57Stats,\n        r56Fixed:r56Fixed,r56Semantic:r56Semantic,')
    w=source(WORKER)
    worker=(root/"tools/r57_japanese_worker.py.src").read_text("utf8").replace("__TERMS__",repr(lex["terms"]))
    w=once(w,'def r50_playthrough(original):',worker+'\ndef r50_playthrough(original):')
    w=once(w,'    local=r56_fixed(original)\n    if local is not None:return local',
        '    local=r57_fixed(original)\n    if local is not None:return local\n    local=r56_fixed(original)\n    if local is not None:return local')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX2-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX3-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix2 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix3 plugin build"')
    t=once(t,'    await testR56JapaneseCardsAndReadings();\n    await testR54Fix1HelpAndLivePages();',
        '    await testR57JapaneseMarkupAndHeaders();\n    await testR56JapaneseCardsAndReadings();\n    await testR54Fix1HelpAndLivePages();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix2'){",
        (root/"tools/r57_japanese_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix3'){await testR57JapaneseMarkupAndHeaders();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix2'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="8f842739aad8d2bffefa769199a26cb020338b9eb73b991e1a3df55d9bd6595e")',
        'owner.PluginSHA!="8f842739aad8d2bffefa769199a26cb020338b9eb73b991e1a3df55d9bd6595e"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix3.py","tools/r57_rpg_display.json","tools/r57_japanese_display.js.src","tools/r57_japanese_worker.py.src","tools/r57_japanese_tests.js.src","tests/test_r57_japanese.py","tools/probe_r49_fix2_real_model.py","tools/probe_rpg_r49_package.py","tools/probe_r54_picture_canvas.py","docs/RPG_R54_JAPANESE.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R57_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R57_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
