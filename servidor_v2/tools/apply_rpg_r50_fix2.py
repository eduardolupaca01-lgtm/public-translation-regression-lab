#!/usr/bin/env python3
"""R50 Fix2: conventional interjection envelopes, bounded inference and late native paint."""
import hashlib,json
from pathlib import Path
import apply_rpg_r50_fix1 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r50-fix2-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
BUILD="RPG-MVMZ-R50-JA-FIX2-20261206"
BASE_PLUGIN_SHA="833e0c81dc73f46d6153277249db9a40bad7ccec2926434f5acd884aac623f01"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R50_FIX2_ANCHOR:"+a[:120])
    return s.replace(a,b,1)
def patch_plugin(s,helper):
    s=once(s,'var BUILD_ID="RPG-MVMZ-R50-JA-FIX1-20261206";','var BUILD_ID="'+BUILD+'";')
    s=once(s,'var r51Stats={inventory:0,painted:0,late:0,ornamentRejected:0};',helper+'\nvar r51Stats={inventory:0,painted:0,late:0,ornamentRejected:0};')
    s=once(s,'                    state.received++;resolve(cache.get(key));\n                }else stop(true);',
           '                    state.received++;resolve(cache.get(key));\n                }else {if(source==="ja")r52Stats.bridgeRejected++;stop(true);}')
    s=once(s,'                if((error&&error.permanent)||attempts>=2){\n                    stop(!!(error&&error.permanent));return;',
           '                if((error&&error.permanent)||attempts>=2){\n                    if(source==="ja"){if(error&&error.permanent)r52Stats.workerRejected++;else r52Stats.transport++;}\n                    stop(!!(error&&error.permanent));return;')
    s=once(s,'if(!ops&&ticket.r49Help&&ticket.source==="ja"&&Number(stage.fontSize)>16){',
           'if(!ops&&ticket.source==="ja"&&(ticket.r49Help||r52PlainMessage(ticket.original))&&Number(stage.fontSize)>16){')
    s=once(s,'                ops=planNativeWords(parsed,stage,win,g);\n            }\n        }\n        if(!ops)return false;',
           '                ops=planNativeWords(parsed,stage,win,g);\n            }\n            if(ops&&r52PlainMessage(ticket.original))r52Stats.lateFit++;\n        }\n        if(!ops)return false;')
    s=once(s,'    else lateStats.unsupported++;',
           '    else {lateStats.unsupported++;if(ticket.source==="ja")r52Stats.lateUnavailable++;}')
    s=once(s,'            "QA: "+state.qualityRejected+"   Caché revisada: "+diskStats.rejected,',
           '            "QA: "+state.qualityRejected+" · Motor:"+r52Stats.workerRejected+" · Puente:"+r52Stats.bridgeRejected+" · Redib.:"+r52Stats.lateUnavailable,')
    s=once(s,'        r51Stats:r51Stats,r51OrnamentsValid:r51OrnamentsValid,',
           '        r52Stats:r52Stats,r52PlainMessage:r52PlainMessage,\n        r51Stats:r51Stats,r51OrnamentsValid:r51OrnamentsValid,')
    return s
def patch_worker(s,helper):
    s=once(s,'def normalize_ja_digits(text):',helper+'\ndef normalize_ja_digits(text):')
    s=once(s,'                    variants=r50_variants(original)','                    variants=r52_context_variants(original)')
    # Before splitting a Japanese expressive line into standalone fragments,
    # keep the conventional opening and translate the complete body.
    anchor='            # A decorated Japanese display line is recovered only as a'
    s=once(s,anchor,'''            # Opening interjections separated by an authored decoration
            # need not pass an isolated one-word neural translation. Keep
            # both ornaments and translate the complete remaining clause.
            if lang=="ja" and r50_profile:
                for i,answer in enumerate(answers):
                    if answer is not None:continue
                    original=texts[i]
                    plan=r52_interjection_plan(original)
                    if plan is None:continue
                    body=plan[2]
                    forms=list(dict.fromkeys([body,re.sub(r"[\\u3000\\u00a0]+"," ",body)]))
                    encoded_body=[encode_source(source,v,eos) for v in forms]
                    if not encoded_body or any(not v for v in encoded_body):continue
                    for beam in (4,1,3):
                        options=dict(kwargs,beam_size=beam,num_hypotheses=beam,disable_unk=True,
                                     max_decoding_length=max(decoding_budget(lang,len(v)) for v in encoded_body))
                        try:
                            candidates=model.translate_batch(encoded_body,**options)
                            if len(candidates)!=len(encoded_body):continue
                            for result in candidates:
                                body_out=choose(body,result)
                                combined=r52_join_interjection(original,plan,body_out)
                                if combined is not None:
                                    answers[i]=combined
                                    break
                        except (RuntimeError,ValueError,TypeError):
                            continue
                        if answers[i] is not None:break
'''+anchor)
    return s
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R50_FIX2_RECEIPT_CHANGED")
        print("R50_FIX2_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R50_FIX2_BASE_RECEIPT_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    plugin=source(PLUGIN)
    if sha(plugin.encode("utf8"))!=BASE_PLUGIN_SHA:raise RuntimeError("R50_FIX2_PLUGIN_BASE_SHA:"+sha(plugin.encode("utf8")))
    tests=once(source(TEST),'includes("RPG-MVMZ-R50-JA-FIX1-20261206"),"F10 reports the actual R50 Fix1 plugin build"',
               'includes("'+BUILD+'"),"F10 reports the actual R50 Fix2 plugin build"')
    tests=once(tests,'    await testR50Fix1BattlePictureAndOrnaments();\n    await testR50JapaneseCoverage();',
               '    await testR50Fix2OrdinaryMessage();\n    await testR50Fix1BattlePictureAndOrnaments();\n    await testR50JapaneseCoverage();')
    tests=once(tests,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-fix1')",
               (root/"tools/r50_fix2_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-fix2'){await testR50Fix2OrdinaryMessage();return;}\n    if(process.argv.slice(2).join(' ')==='--r50-fix1')")
    updates={PLUGIN:patch_plugin(plugin,(root/"tools/r50_fix2_native.js.src").read_text("utf8")),
             WORKER:patch_worker(source(WORKER),(root/"tools/r50_fix2_worker.py.src").read_text("utf8")),
             MAIN:once(once(source(MAIN),'installerBuildID="RPG-MVMZ-R50-JA-FIX1-20261206"','installerBuildID="'+BUILD+'"'),
                       'packageBuildID="RPG-MVMZ-R50-FIX1-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R50-FIX2-MULTIENGINE-20261206"'),TEST:tests}
    extra={"tools/apply_rpg_r50_fix2.py","tools/r50_fix2_native.js.src","tools/r50_fix2_worker.py.src",
           "tools/r50_fix2_tests.js.src","tests/test_r50_fix2.py","tools/probe_r49_fix2_real_model.py",
           "tools/probe_rpg_r49_package.py","docs/RPG_R50_FIX2.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R50_FIX2_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R50_FIX2_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
