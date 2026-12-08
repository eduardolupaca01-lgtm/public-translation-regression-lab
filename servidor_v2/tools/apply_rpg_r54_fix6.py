#!/usr/bin/env python3
"""R54 Fix6: align RPG neural candidate, SQLite and client identity validation."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix5 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix6-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX5-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX6-20261207"
OLD_SHA="8a83c10118c7ba7a96d33da5747c6e62d966a5e4be2c217586341681068070e0"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R60_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R60_RECEIPT_CHANGED")
        print("R60_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R60_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R60_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,"function stableDisplay(text,identity){",source("tools/r60_named_display.js.src")+"\nfunction stableDisplay(text,identity){")
    p=once(p,"state.batch=d.batch===true;","state.batch=d.batch===true;state.namedRpg=d.named_rpg===true;")
    p=once(p,'wireQueue[i].text===prepareNamedDialogue(text,source).text','wireQueue[i].text===r60WireText(source,prepareNamedDialogue(text,source))')
    p=once(p,'    var prepared=prepareNamedDialogue(text,source);\n    var raw=new Promise(function(resolve){',
        '    var prepared=prepareNamedDialogue(text,source),wireText=r60WireText(source,prepared);\n    if(wireText!==prepared.text)r60Stats.named++;else if(prepared.needed.length)r60Stats.legacy++;\n    var raw=new Promise(function(resolve){')
    p=once(p,'wireTranslate(source,prepared.text,priority).then(function(r){','wireTranslate(source,wireText,priority).then(function(r){')
    p=once(p,'                        state.received++;resolve(cache.get(key));','                        if(wireText!==prepared.text)r60Stats.accepted++;\n                        state.received++;resolve(cache.get(key));')
    p=once(p,'/^(?:はい|ええ|うん|いや|まあ|ああ|悪い|ごめん|すまない|なるほど|よし|そうか|了解|大丈夫)[、。！？…]*$/.test(plan.rows[0])',
        '/^(?:はい|ええ|うん|いや|まあ|ああ|悪い|ごめん|すまない|なるほど|よし|そうか|了解|大丈夫)[、。！？…]*$/.test(plan.rows[0])||/(?:でしょ|でしょう|だろ|だろう|です|ます|だよ|だね|だった)$/.test(plan.rows[0])')
    p=once(p,'        if(!containsNames(result,prepareNamedDialogue(visibleOriginal,source).needed))return false;',
        '        if(!r60NamedCoverage(prepareNamedDialogue(visibleOriginal,source),result))return false;')
    p=once(p,'        r59Stats:r59Stats,','        r60Wire:function(raw){return r60WireText("ja",prepareNamedDialogue(raw,"ja"));},r60Stats:r60Stats,\n        r59Stats:r59Stats,')
    w=source(WORKER)
    w=once(w,'def r55_numeric_surface(lang,original,out):',source("tools/r60_named_worker.py.src")+'\ndef r55_numeric_surface(lang,original,out):')
    w=once(w,'def r50_quality_reason(lang,original,out):\n','''def r50_quality_reason(lang,original,out):
    if lang=="ja" and isinstance(original,str) and original.startswith(R60_NAMES_WIRE):
        plan=r60_decode(original)
        if plan is None:return "IA_QUALITY_RPG_NAMED_WIRE"
        text,names=plan
        return r50_quality_reason(lang,text,out) or r60_names_reason(text,names,out)
''')
    w=once(w,'    def translate_many(self, lang: str, texts: list[str]) -> list[str | None]:','''    def translate_many(self, lang: str, texts: list[str]) -> list[str | None]:
        if not texts or len(texts)>6:raise ValueError("IA_LOTE_INVALIDO")
        if lang!="ja" or not getattr(self,"r49_rpg_japanese",False) or not any(t.startswith(R60_NAMES_WIRE) for t in texts):
            return self._translate_many_base(lang,texts)
        answers=[None]*len(texts)
        ordinary=[i for i,t in enumerate(texts) if not t.startswith(R60_NAMES_WIRE)]
        if ordinary:
            for i,value in zip(ordinary,self._translate_many_base(lang,[texts[i] for i in ordinary])):answers[i]=value
        for i,t in enumerate(texts):
            if not t.startswith(R60_NAMES_WIRE):continue
            plan=r60_decode(t)
            if plan:answers[i]=r60_named_neural(self,t,plan)
        return answers

    def _translate_many_base(self, lang: str, texts: list[str], r60_required=None) -> list[str | None]:''')
    w=once(w,'            quality=r50_quality_reason if r50_profile else native_quality_reason','''            base_quality=r50_quality_reason if r50_profile else native_quality_reason
            def quality(language,original,out):
                reason=base_quality(language,original,out)
                if not reason and r60_required and original in r60_required:
                    return r60_names_reason(original,r60_required[original],out)
                return reason''')
    w=once(w,'"quality_rejected":service.quality_rejected,"batch":True','"quality_rejected":service.quality_rejected,"batch":True,"named_rpg":bool(getattr(service.neural,"r49_rpg_japanese",False) and getattr(service.memory,"r50_rpg",False))')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX5-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX6-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'active:true,batch:!!options.batch','active:true,batch:!!options.batch,named_rpg:options.namedRpg===true')
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix5 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix6 plugin build"')
    t=once(t,'    await testR59JapaneseRecovery();\n    await testR58JapaneseSpeakerContext();','    await testR60NamedWorkerContract();\n    await testR59JapaneseRecovery();\n    await testR58JapaneseSpeakerContext();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix5'){",
        source("tools/r60_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix6'){await testR60NamedWorkerContract();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix5'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="ef82e6f3c98eed3921954f8c6717458f7fa6693a4b1e8a9647518910dd20defc")',
        'owner.PluginSHA!="ef82e6f3c98eed3921954f8c6717458f7fa6693a4b1e8a9647518910dd20defc"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix6.py","tools/r60_named_worker.py.src","tools/r60_named_display.js.src","tools/r60_japanese_tests.js.src","tests/test_r60_japanese.py","tools/probe_r49_fix2_real_model.py","docs/RPG_R54_FIX6.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R60_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R60_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
