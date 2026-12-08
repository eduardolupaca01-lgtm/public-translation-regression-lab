#!/usr/bin/env python3
"""R54 Fix11: restore complete colored Japanese pages from their native cache."""
import hashlib,json
from pathlib import Path
import apply_servidor_r54_fix10 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".servidor-r54-fix11-source-state.json"
PLUGIN="plugin/IATraductora.js"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX10-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX11-20261207"
OLD_SHA="fff911a1a06b2d39e9d8d9b0e238063dcba37b6e4ad4d4d85b4af7599cb8106c"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R65_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R65_RECEIPT_CHANGED")
        print("R65_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R65_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R65_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r65_color_page.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var typed58=r58NameLabel(name);',
        '    if(Object.prototype.hasOwnProperty.call(knownNames,name))return knownNames[name];\n    var typed65=r65CanonicalName(name);if(typed65!==null){r65Stats.identity++;return typed65;}\n    var typed58=r58NameLabel(name);')
    p=once(p,'    var rows=r62Reflow(value,plan.parts.length);if(!rows)return null;',
        '    var rows=r65ColorRows(plan,value);if(!rows)return null;')
    p=once(p,'''function r62PageReady(plan){
    var exact=r59ExactPage(plan.raw);if(exact!==null)return exact;
    var flat=readyText("ja",plan.flat);return flat===null?null:r62JoinPage(plan,flat);
}''','function r62PageReady(plan){return r65PageReady(plan);}')
    p=once(p,'function r62TranslatePage(plan,priority){\n    return translatePreservingControls',
        'function r62TranslatePage(plan,priority){\n    if(r57ColorPlan(plan.flat))return r65TranslateColorPage(plan,priority);\n    return translatePreservingControls')
    p=once(p,'function hookNativeSurface(){','function hookNativeSurface(){\n    r65PrimeQuestFonts();')
    p=once(p,'        r64Fixed:r64Fixed,','        r65ColorRows:r65ColorRows,r65Stats:r65Stats,\n        r64Fixed:r64Fixed,')
    p=once(p,'        "Ventanas MV: "+r64Stats.menu+" · Gráfico: "+r64Stats.picture+" · Contexto adicional: "+r64Stats.context,',
        '        "Ventanas MV: "+r64Stats.menu+" · Gráfico: "+r64Stats.picture+" · Contexto adicional: "+r64Stats.context,\n        "Color JA: "+r65Stats.colorLayout+" · Contexto recuperado: "+r65Stats.spacedReplay+" · Identidad: "+r65Stats.identity,')
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX10-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX11-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix10 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix11 plugin build"')
    t=once(t,'    await testR64JapaneseCoverage();\n    await testR63JapaneseCoverage();',
        '    await testR65QuestFontsBeforeInventory();\n    await testR65ContextColorNames();\n    await testR64JapaneseCoverage();\n    await testR63JapaneseCoverage();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix10'){",
        source("tools/r65_color_page_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix11'){await testR65QuestFontsBeforeInventory();await testR65ContextColorNames();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix10'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="edf92f1799ceb13c5dddb1a2c32d7064aece177562fced62567f5f972785d0ee")',
        'owner.PluginSHA!="edf92f1799ceb13c5dddb1a2c32d7064aece177562fced62567f5f972785d0ee"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_servidor_r54_fix11.py","tools/r65_color_page.js.src","tools/r65_color_page_tests.js.src","docs/RPG_R54_FIX11.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R65_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R65_SOURCE_COMPOSED",len(paths),"plugin",sha(p.encode("utf8")))
if __name__=="__main__":apply()
