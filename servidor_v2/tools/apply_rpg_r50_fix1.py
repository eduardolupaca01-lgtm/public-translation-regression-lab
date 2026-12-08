#!/usr/bin/env python3
"""R50 Fix1: preserve Japanese display ornaments and native styled log lines."""
import hashlib,json
from pathlib import Path
import apply_rpg_r50 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r50-fix1-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
BUILD="RPG-MVMZ-R50-JA-FIX1-20261206"
BASE_PLUGIN_SHA="b1cbf439b7eba14b0050f65fe5969981a8dbd24efc9ff6b6059e82a630513653"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R50_FIX1_ANCHOR:"+a[:120])
    return s.replace(a,b,1)
def patch_plugin(s,helper):
    s=once(s,'var BUILD_ID="RPG-MVMZ-R50-JA-20261206";','var BUILD_ID="'+BUILD+'";')
    s=once(s,'function r50Has(map,k){',helper+'\nfunction r50Has(map,k){')
    s=once(s,'if(source==="ja"&&r50SemanticReason(original,result)){r50Stats.semanticRejected++;return false;}',
           'if(source==="ja"&&!r51OrnamentsValid(original,result)){r51Stats.ornamentRejected++;return false;}\n    if(source==="ja"&&r50SemanticReason(original,result)){r50Stats.semanticRejected++;return false;}')
    s=once(s,'    r49InstallNativeHooks();r50InstallChoiceHelp();','    r49InstallNativeHooks();r50InstallChoiceHelp();r51InstallBattlePictureLog();')
    s=once(s,'if(cmd.code===108){r49RememberChoiceHelp(list,i,priority);continue;}',
           'if(cmd.code===108){r49RememberChoiceHelp(list,i,priority);r51RememberBattlePicture(list,i,priority);continue;}')
    s=once(s,'        r50Stats:r50Stats,r50Fixed:r50Fixed,',
           '        r51Stats:r51Stats,r51OrnamentsValid:r51OrnamentsValid,r51BattleRows:r51BattlePictureRows,\n        r50Stats:r50Stats,r50Fixed:r50Fixed,')
    return s
def patch_worker(s,helper):
    s=once(s,'def normalize_ja_digits(text):',helper+'\ndef normalize_ja_digits(text):')
    s=once(s,'    if reason or lang!="ja":return reason\n    fixed=r50_fixed(original)',
           '    if reason or lang!="ja":return reason\n    if not r51_ornaments_valid(original,out):return "IA_QUALITY_RPG_ORNAMENTS_CHANGED"\n    fixed=r50_fixed(original)')
    s=once(s,'    variants=r49_fix2_counter_variants(original)\n    if not isinstance(original,str)',
           '    variants=r49_fix2_counter_variants(original)\n    ornament=r51_ornament_plan(original)\n    if ornament is not None:variants.insert(0,ornament[0].strip())\n    if not isinstance(original,str)')
    s=once(s,'output=r50_surface(lang,original,r49_fix2_rpg_numeric_surface(lang,original,output))\n                    if quality(lang,original,output) is None:',
           'output=r50_surface(lang,original,r49_fix2_rpg_numeric_surface(lang,original,output))\n                        output=r51_restore_ornaments(lang,original,output)\n                    if quality(lang,original,output) is None:')
    return s
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R50_FIX1_RECEIPT_CHANGED")
        print("R50_FIX1_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R50_FIX1_BASE_RECEIPT_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    plugin=source(PLUGIN)
    if sha(plugin.encode("utf8"))!=BASE_PLUGIN_SHA:raise RuntimeError("R50_FIX1_PLUGIN_BASE_SHA:"+sha(plugin.encode("utf8")))
    tests=once(source(TEST),'includes("RPG-MVMZ-R50-JA-20261206"),"F10 reports the actual R50 plugin build"',
               'includes("'+BUILD+'"),"F10 reports the actual R50 Fix1 plugin build"')
    tests=once(tests,'    await testR50JapaneseCoverage();\n    await testR49JapaneseNativeCoverage();',
               '    await testR50Fix1BattlePictureAndOrnaments();\n    await testR50JapaneseCoverage();\n    await testR49JapaneseNativeCoverage();')
    tests=once(tests,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-japanese')",
               (root/"tools/r50_fix1_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-fix1'){await testR50Fix1BattlePictureAndOrnaments();return;}\n    if(process.argv.slice(2).join(' ')==='--r50-japanese')")
    updates={PLUGIN:patch_plugin(plugin,(root/"tools/r50_fix1_native.js.src").read_text("utf8")),
             WORKER:patch_worker(source(WORKER),(root/"tools/r50_fix1_worker.py.src").read_text("utf8")),
             MAIN:once(once(source(MAIN),'installerBuildID="RPG-MVMZ-R50-JA-20261206"','installerBuildID="'+BUILD+'"'),
                       'packageBuildID="RPG-MVMZ-R50-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R50-FIX1-MULTIENGINE-20261206"'),TEST:tests}
    extra={"tools/apply_rpg_r50_fix1.py","tools/r50_fix1_native.js.src","tools/r50_fix1_worker.py.src",
           "tools/r50_fix1_tests.js.src","tests/test_r50_fix1.py","tools/probe_r49_fix2_real_model.py",
           "tools/probe_rpg_r49_package.py","docs/RPG_R50_FIX1.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R50_FIX1_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R50_FIX1_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
