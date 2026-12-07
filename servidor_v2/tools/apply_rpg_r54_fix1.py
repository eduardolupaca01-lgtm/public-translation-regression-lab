#!/usr/bin/env python3
"""R54 Fix1: exact help graphics, shared Japanese fractions and active pages."""
from pathlib import Path
import hashlib,json
import apply_rpg_r54 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix1-source-state.json"
PLUGIN="plugin/IATraductora.js"
MAIN="cmd/servidor/main.go"
WORKER="worker/IATraductora.py"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX1-20261207"
OLD_SHA="adc751e571d1005fefe8021b533bf2b5c8719bbc10bb9189488d0ee688e9486f"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R54_FIX1_ANCHOR:"+a[:140])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R54_FIX1_RECEIPT_CHANGED")
        print("R54_FIX1_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R54_FIX1_BASE_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R54_FIX1_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'var r54Stats={profiles:0,verifiedGroups:0,deniedGroups:0,painted:0,errors:0};',
        'var r54Stats={profiles:0,verifiedGroups:0,deniedGroups:0,painted:0,errors:0};\n'+(root/"tools/r54_fix1_support.js.src").read_text("utf8"))
    p=once(p,'    if(group.kind==="icons"){\n        var n=Number(name.slice(3))','    if(group.kind==="help")return r55HelpRects(group,name,w,h);\n    if(group.kind==="icons"){\n        var n=Number(name.slice(3))')
    p=once(p,'            rect(81,139,72,19,"Exp.","#ffffff","#111111",17),',
        '            rect(81,139,72,19,"Exp.","#ffffff","#111111",17),\n            rect(87,186,76,18,"Enciclopedia","#d5bf96","#17120c",12),')
    p=once(p,'    return priorityQueueAt<priorityQueue.length||prefetchQueueAt<prefetchQueue.length;',
        '    return r55Urgent.some(function(item){return item.status==="queued";})||priorityQueueAt<priorityQueue.length||prefetchQueueAt<prefetchQueue.length;')
    p=once(p,'function takePriorityPrefetch(){\n    while(priorityQueueAt<priorityQueue.length){',
        'function takePriorityPrefetch(){\n    var urgent=r55TakeUrgent();if(urgent)return urgent;\n    while(priorityQueueAt<priorityQueue.length){')
    p=once(p,'hookAuthoredMZ();r54InstallPictures();hookRemNative();',
        'hookAuthoredMZ();r54InstallPictures();r55InstallEventLookahead();hookRemNative();')
    p=once(p,'if(!ops&&ticket.source==="ja"&&(ticket.r49Help||r52PlainMessage(ticket.original))&&Number(stage.fontSize)>16){',
        'if(!ops&&ticket.source==="ja"&&(ticket.r49Help||r52PlainMessage(ticket.original)||r55PlainPage(ticket.original))&&Number(stage.fontSize)>16){')
    p=once(p,'            if(ops&&r52PlainMessage(ticket.original))r52Stats.lateFit++;',
        '            if(ops&&r52PlainMessage(ticket.original))r52Stats.lateFit++;\n            if(ops&&r55PlainPage(ticket.original))r55Stats.lateFit++;')
    p=once(p,'if((source==="en"||tableStats.root||isMZ)&&nativeRenderParts(text)){',
        'if((source==="ja"||source==="en"||tableStats.root||isMZ)&&nativeRenderParts(text)){')
    p=once(p,'    if(source==="ja"&&!r51OrnamentsValid(original,result))',
        '    if(source==="ja"&&!r55FractionValid(original,result))return false;\n    if(source==="ja"&&!r51OrnamentsValid(original,result))')
    p=once(p,'        r54Stats:r54Stats,r54Term:r54Term,',
        '        r55Stats:r55Stats,r55Pages:r55CollectPages,r55PlainPage:r55PlainPage,r55FractionValid:r55FractionValid,\n        r54Stats:r54Stats,r54Term:r54Term,')
    w=source(WORKER)
    w=once(w,'def normalize_ja_digits(text):',(root/"tools/r54_fix1_worker.py.src").read_text("utf8")+'\ndef normalize_ja_digits(text):')
    w=once(w,'    reason=r53_quality(lang,original,out)\n    if reason:return reason',
        '    reason=r53_quality(lang,original,out) or r55_quality(lang,original,out)\n    if reason:return reason')
    w=once(w,'                        output=r53_percent_surface(lang,original,output)',
        '                        output=r55_numeric_surface(lang,original,output)\n                        output=r53_percent_surface(lang,original,output)')
    w=once(w,'                    variants=r52_context_variants(original)',
        '                    variants=list(dict.fromkeys(r52_context_variants(original)+r55_variants(original)))[:12]')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX1-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix1 plugin build"')
    t=once(t,'    await testR54PictureAndJapaneseRoles();\n    await testR50Fix2OrdinaryMessage();',
        '    await testR54Fix1HelpAndLivePages();\n    await testR54PictureAndJapaneseRoles();\n    await testR50Fix2OrdinaryMessage();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54'){",
        (root/"tools/r54_fix1_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix1'){await testR54Fix1HelpAndLivePages();return;}\n    if(process.argv.slice(2).join(' ')==='--r54'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="95c83e6462beb0e70ca6486720ac0966f699b5aa9a378a95520c6e78428da2db")',
        'owner.PluginSHA!="95c83e6462beb0e70ca6486720ac0966f699b5aa9a378a95520c6e78428da2db"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix1.py","tools/r54_fix1_support.js.src","tools/r54_fix1_worker.py.src","tools/r54_fix1_tests.js.src","tests/test_r54_fix1.py","tools/probe_r54_picture_canvas.py","tools/probe_r49_fix2_real_model.py","tools/probe_rpg_r49_package.py","docs/RPG_R54_JAPANESE.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R54_FIX1_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R54_FIX1_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
