#!/usr/bin/env python3
"""Japanese MV/MZ presentation overlay. Compose the approved R48 Fix1 first."""
from pathlib import Path
import hashlib,json
import apply_rpg_r48 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r49-japanese-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
BASE_PLUGIN_SHA="8fc1b085f62ff34dbe8efce4f2c59ee0da80727b20a443cfbaa1b8b0d2644b5b"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R49_ANCHOR:"+a[:100])
    return s.replace(a,b,1)
def within(s,start,end,a,b):
    i=s.index(start);j=s.index(end,i+len(start))
    return s[:i]+once(s[i:j],a,b)+s[j:]
def patch_plugin(s,helper):
    s=once(s,'var BUILD_ID="RPG-MVMZ-R48-JA-20261206";','var BUILD_ID="RPG-MVMZ-R49-JA-20261206";')
    s=once(s,'var knownUi={','var knownUi={\n    "ギャラリー":"Galería","難易度":"Dificultad","タイトルに戻る":"Volver al título","戦闘開始":"Iniciar combate",')
    s=once(s,'        "りゃ":"rya","りゅ":"ryu","りょ":"ryo"};','        "りゃ":"rya","りゅ":"ryu","りょ":"ryo",\n        "ふぁ":"fa","ふぃ":"fi","ふぇ":"fe","ふぉ":"fo","てぃ":"ti","でぃ":"di",\n        "うぃ":"wi","うぇ":"we","うぉ":"wo","しぇ":"she","じぇ":"je","ちぇ":"che",\n        "つぁ":"tsa","つぃ":"tsi","つぇ":"tse","つぉ":"tso","ゔぁ":"va","ゔぃ":"vi","ゔぇ":"ve","ゔぉ":"vo"};')
    s=once(s,'        else{var index=kana.indexOf(ch);if(index<0)return null;part=latin[index];}','        else if(ch==="ゔ"){part="vu";}\n        else{var index=kana.indexOf(ch);if(index<0)return null;part=latin[index];}')
    s=once(s,'function nameInSpanish(name,identity){',helper+'\nfunction nameInSpanish(name,identity){')
    s=within(s,'function projectedSpeakerName(raw){','function protectMZName','    if(Object.prototype.hasOwnProperty.call(roles,raw))return roles[raw];','    if(Object.prototype.hasOwnProperty.call(roles,raw))return roles[raw];\n    var role=r49RoleLabel(raw);if(role!==null){r49Stats.roleLabels++;return role;}')
    s=once(s,'function hookNativeSurface(){\n    r48InstallBitmapGlyphs();','function hookNativeSurface(){\n    r48InstallBitmapGlyphs();\n    r49InstallNativeHooks();')
    s=within(s,'function readyText(source,text){','function loadApprovedTranslations','    var chunks=protectedParts(text);','    if(source==="ja"){var context=r49ContextPlan(text);if(context){var full=r49ContextReady(text,context);if(full!==null)return full;}}\n    var chunks=protectedParts(text);')
    s=within(s,'function translatePreservingControls(source,text,skipPlan,priority){','var knownUi={','        var lines=text.split(/(\\r?\\n)/);','        var contextual=source==="ja"&&!skipPlan?r49ContextPlan(text):null;\n        if(contextual)return r49ContextTranslate(text,contextual,priority).then(function(value){\n            return value!==null?value:translatePreservingControls(source,text,true,priority);\n        });\n        var lines=text.split(/(\\r?\\n)/);')
    s=within(s,'function firstViewMissing(win,raw,choice){','function firstViewWait','    if(!choice&&raw.indexOf("\\n")>=0){','    if(!choice&&raw.indexOf("\\n")>=0&&!(source==="ja"&&r49ContextPlan(raw))){')
    s=within(s,'function scanCommands(list,priority){','function scanMap','        if(isMZ&&cmd.code===101){','        if(cmd.code===108){r49RememberChoiceHelp(list,i,priority);continue;}\n        if(isMZ&&cmd.code===101){')
    s=within(s,'function scanCommands(list,priority){','function scanMap','            for(var j=0;j<parts.length;j++){\n                if(!special&&!r42NoticeRemember(parts[j],priority))','            var contextual=!special&&r49ContextPlan(parts.join("\\n"));\n            for(var j=0;j<parts.length;j++){\n                if(!special&&!contextual&&!r42NoticeRemember(parts[j],priority))')
    s=once(s,'    ticket.formEpoch=formEpoch;\n    var ts=win._textState,b=win.contents;','    ticket.formEpoch=formEpoch;\n    ticket.r49Help=r49HelpState(win);\n    var ts=win._textState,b=win.contents;')
    s=within(s,'function displayLate(win){','var FIRST_VIEW_LIMIT','    if(!ticket.result||ticket.drawn||!win.pause||win._textState||\n       (typeof win.isAnySubWindowActive==="function"&&win.isAnySubWindowActive())||\n       (typeof $gameMessage.isChoice==="function"&&$gameMessage.isChoice()))return;','    var help=r49HelpActive(win,ticket);\n    if(ticket.r49Help&&!help){hideLate(win);return;}\n    if(!ticket.result||ticket.drawn||(!win.pause&&!help)||win._textState||\n       (!help&&typeof win.isAnySubWindowActive==="function"&&win.isAnySubWindowActive())||\n       (!help&&typeof $gameMessage.isChoice==="function"&&$gameMessage.isChoice()))return;')
    s=once(s,'if(ticket.pages<=1&&replaceNativeMessage(win,ticket)){state.shown++;lateStats.shown++;','if(ticket.pages<=1&&replaceNativeMessage(win,ticket)){state.shown++;lateStats.shown++;if(help)r49Stats.helpRepaints++;')
    s=within(s,'function hookMessages(){','function ', 'this.pause&&!this._textState){','(this.pause||r49HelpActive(this,ticket))&&!this._textState){') if False else s
    s=once(s,'           this.pause&&!this._textState){\n            try{\n                var source=ticket.source||"en"','           (this.pause||r49HelpActive(this,ticket))&&!this._textState){\n            try{\n                var source=ticket.source||"en"')
    s=once(s,'    if(r42BattleScope(win)){\n        var battle=r42BattleProject(raw,win,request);','    if(r42BattleScope(win)){\n        if(typeof raw==="string"&&isJapanese(raw))return r49BattleProject(raw,win,request);\n        var battle=r42BattleProject(raw,win,request);')
    s=once(s,'    var cap=first.priority?6:4;','    var cap=first.source==="ja"&&activeGameplayScene()?(first.priority?3:1):(first.priority?6:4);')
    s=once(s,'if(now-g.started>=(state.connected?2500:600)){','if(now-g.started>=(state.connected?1200:300)){')
    s=once(s,'if(g.checked&&now-g.checked<60)return g.missing;','if(g.checked&&now-g.checked<120)return g.missing;')
    s=once(s,'var limit=gate.raw.some(r48JapaneseText)?(state.connected?1800:600):','var limit=gate.raw.some(r48JapaneseText)?(state.connected?900:300):')
    s=once(s,'        r48Stats:r48Stats,r48Name:','        r49Stats:r49Stats,r49Role:r49RoleLabel,r49Battle:r49BattleTemplate,r49ContextPlan:r49ContextPlan,r49Reflow:r49Reflow,\n        r49Ready:function(raw){return readyText("ja",raw);},\n        r48Stats:r48Stats,r48Name:')
    return s
def patch_worker(s,helper):
    s=once(s,'def normalize_ja_digits(text):',helper+'\ndef normalize_ja_digits(text):')
    s=once(s,'            threads=getattr(self,"pilot_threads",None)\n            if threads is not None:options["intra_threads"]=threads','            threads=getattr(self,"pilot_threads",None)\n            if threads is None and lang=="ja" and getattr(self,"r49_rpg_japanese",False):\n                threads=min(3,max(1,(os.cpu_count() or 2)//2))\n            if threads is not None:options["intra_threads"]=threads')
    s=once(s,'                    output=recover_numeric_surface(lang,original,output)\n                    if native_quality_reason','                    output=recover_numeric_surface(lang,original,output)\n                    if getattr(self,"r49_rpg_japanese",False):output=r49_rpg_numeric_surface(lang,original,output)\n                    if native_quality_reason')
    s=once(s,'        self.neural=neural if neural is not None else NeuralOPUS(engine)\n        self.token=','        self.neural=neural if neural is not None else NeuralOPUS(engine)\n        if neural is None and not (self.web or self.vxace or self.rpgxp):self.neural.r49_rpg_japanese=True\n        self.token=')
    return s
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R49_SOURCE_RECEIPT_CHANGED")
        print("R49_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    for p in (PLUGIN,MAIN,TEST,WORKER):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R49_BASE_RECEIPT_CHANGED:"+p)
    plugin=(root/PLUGIN).read_bytes().replace(b"\r\n",b"\n")
    if sha(plugin)!=BASE_PLUGIN_SHA:raise RuntimeError("R49_INSTALLED_PLUGIN_BASE_SHA:"+sha(plugin))
    main=(root/MAIN).read_text("utf8")
    main=once(main,'installerBuildID="RPG-MVMZ-R48-JA-20261206"','installerBuildID="RPG-MVMZ-R49-JA-20261206"')
    main=once(main,'packageBuildID="RPG-MVMZ-R48-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R49-MULTIENGINE-20261206"')
    tests=(root/TEST).read_text("utf8")
    tests=once(tests,'includes("RPG-MVMZ-R48-JA-20261206"),"F10 reports the actual R48 plugin build"','includes("RPG-MVMZ-R49-JA-20261206"),"F10 reports the actual R49 plugin build"')
    tests=once(tests,'    await testR48JapaneseContracts();\n    await testR30LateRoundscapeHooksAndVerticalText();','    await testR49JapaneseNativeCoverage();\n    await testR49ChoiceHelpLateSameSelection();\n    await testR48JapaneseContracts();\n    await testR30LateRoundscapeHooksAndVerticalText();')
    tests=once(tests,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r48-japanese')",(root/"tools/r49_japanese_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r49-japanese'){await testR49JapaneseNativeCoverage();await testR49ChoiceHelpLateSameSelection();return;}\n    if(process.argv.slice(2).join(' ')==='--r48-japanese')")
    updates={PLUGIN:patch_plugin(plugin.decode("utf8"),(root/"tools/r49_japanese_support.js.src").read_text("utf8")),
             WORKER:patch_worker((root/WORKER).read_text("utf8"),(root/"tools/r49_worker_numeric.py.src").read_text("utf8")),
             MAIN:main,TEST:tests}
    extra={"tools/apply_rpg_r49.py","tools/r49_japanese_support.js.src","tools/r49_japanese_tests.js.src","tools/r49_worker_numeric.py.src","tests/test_r49_numeric.py","docs/RPG_R49_JAPANESE.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R49_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R49_JAPANESE_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
