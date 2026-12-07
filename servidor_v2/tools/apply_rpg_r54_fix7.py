#!/usr/bin/env python3
"""R54 Fix7: native complete-page capture and grammatical named recovery."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix6 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-fix7-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX6-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX7-20261207"
# These hashes were independently reconstructed from the user's exact
# verified Fix5 plugin and the immutable Fix6 source composition.
OLD_SHA="fcefaec97904c2cccbfccc7c295c5812e991d246f36dc79adc1f046dccbd528e"
RELEASED_FIX6="019f36511182afeb6343d4abe5c56eaa46d9e2c937ccb4c4ce6e607561ec3f2a"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R61_ANCHOR:"+a[:150])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R61_RECEIPT_CHANGED")
        print("R61_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R61_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R61_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r61_japanese_page.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'state.namedRpg=d.named_rpg===true;','state.namedRpg=d.named_rpg===true;state.namedRpgV2=d.named_rpg_v2===true;')
    p=once(p,'var wire="IA_RPG_NAMES_V1:"+JSON.stringify([prepared.text,prepared.needed]);',
        'var wire=(state.namedRpgV2?"IA_RPG_NAMES_V2:":"IA_RPG_NAMES_V1:")+JSON.stringify([prepared.text,prepared.needed]);')
    p=once(p,'            return command.apply(this,arguments);\n        };\n        b._iaR55=true;', '''            var complete=false;r61Depth++;
            try{var result=command.apply(this,arguments);complete=true;return result;}
            finally{
                r61Depth--;
                if(!r61Depth){if(complete)r61DispatchPage();else r61Captured=null;}
            }
        };
        b._iaR55=true;''')
    p=once(p,'                if(source){\n                    r22Remember(text,true,"message");addPrefetch(text,true,source);',
        '                if(r61CaptureRow(this,source))return out;\n                if(source){\n                    r22Remember(text,true,"message");addPrefetch(text,true,source);')
    p=once(p,'    if(now-g.started>=(state.connected?1200:300)){\n        g.released=true;r48Stats.gateReleased++;return false;',
        '    if(now-g.started>=r61WaitBudget(raw,choices)){\n        g.released=true;r48Stats.gateReleased++;r61Stats.timeouts++;return false;')
    p=once(p,'else{state.shown++;if(projection.questTxt||projection.r59Native){}else if(projection.scripted)scriptStats.shown++;else tsv.shown++;}',
        'else{state.shown++;if(projection.r59Native)r61Stats.firstPaint++;else if(projection.questTxt){}else if(projection.scripted)scriptStats.shown++;else tsv.shown++;}')
    p=once(p,'        "Errores: "+state.errors+" · Avisos CTE: "+cte.errors,',
        '        "Errores: "+state.errors+" · Avisos CTE: "+cte.errors,\n        "Páginas JA: "+r61Stats.pages+" · Contexto: "+r61Stats.firstPaint+" · Límite: "+r61Stats.timeouts,\n        "Identidad: "+(state.namedRpgV2?"V2":state.namedRpg?"V1":"sin contrato")+" · "+r60Stats.accepted+"/"+r60Stats.named,')
    p=once(p,'        r60Wire:function(raw){','        r61Stats:r61Stats,r61WaitBudget:r61WaitBudget,\n        r60Wire:function(raw){')
    w=source(WORKER)
    w=once(w,'R60_NAMES_WIRE="IA_RPG_NAMES_V1:"','''R60_NAMES_WIRE="IA_RPG_NAMES_V2:"
R60_NAMES_LEGACY="IA_RPG_NAMES_V1:"
def r61_is_wire(text):
    return isinstance(text,str) and text.startswith((R60_NAMES_WIRE,R60_NAMES_LEGACY))''')
    w=once(w,'if not isinstance(wire,str) or not wire.startswith(R60_NAMES_WIRE) or len(wire)>1800:return None',
        'if not r61_is_wire(wire) or len(wire)>1800:return None')
    # Both version prefixes have the same length.
    w=once(w,'isinstance(original,str) and original.startswith(R60_NAMES_WIRE)','r61_is_wire(original)')
    w=once(w,'not any(t.startswith(R60_NAMES_WIRE) for t in texts)','not any(r61_is_wire(t) for t in texts)')
    w=once(w,'if not t.startswith(R60_NAMES_WIRE)]','if not r61_is_wire(t)]')
    w=once(w,'if not t.startswith(R60_NAMES_WIRE):continue','if not r61_is_wire(t):continue')
    w=once(w,'def r60_named_neural(neural,wire,plan):',source("tools/r61_named_worker.py.src")+'\ndef r60_named_neural(neural,wire,plan):')
    w=once(w,'    # A different source key plus an exact numeric identity mapping gives',
        '''    # Use native Japanese grammatical aliases before the numeric marker
    # route; old and new aliases never become persisted display strings.
    alias=r61_alias_neural(neural,text,names)
    if accepted(alias):return alias
    # A different source key plus an exact numeric identity mapping gives''')
    w=once(w,'"named_rpg":bool(getattr(service.neural,"r49_rpg_japanese",False) and getattr(service.memory,"r50_rpg",False))',
        '"named_rpg":bool(getattr(service.neural,"r49_rpg_japanese",False) and getattr(service.memory,"r50_rpg",False)),\n                "named_rpg_v2":bool(getattr(service.neural,"r49_rpg_japanese",False) and getattr(service.memory,"r50_rpg",False))')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX6-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX7-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'active:true,batch:!!options.batch,named_rpg:options.namedRpg===true',
        'active:true,batch:!!options.batch,named_rpg:options.namedRpg===true,named_rpg_v2:options.namedRpgV2===true')
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix6 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix7 plugin build"')
    t=once(t,'    await testR60NamedWorkerContract();\n    await testR59JapaneseRecovery();','    await testR61NativePageCoalescing();\n    await testR60NamedWorkerContract();\n    await testR59JapaneseRecovery();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix6'){",
        source("tools/r61_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix7'){await testR61NativePageCoalescing();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix6'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="8a83c10118c7ba7a96d33da5747c6e62d966a5e4be2c217586341681068070e0")',
        'owner.PluginSHA!="8a83c10118c7ba7a96d33da5747c6e62d966a5e4be2c217586341681068070e0"&&owner.PluginSHA!="'+OLD_SHA+'"&&owner.PluginSHA!="'+RELEASED_FIX6+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    extra={"tools/apply_rpg_r54_fix7.py","tools/r61_japanese_page.js.src","tools/r61_named_worker.py.src","tools/r61_japanese_tests.js.src","tests/test_r61_japanese.py","tools/probe_r49_fix2_real_model.py","tools/probe_rpg_r49_package.py","docs/RPG_R54_FIX7.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R61_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R61_SOURCE_COMPOSED",len(paths),"plugin",sha(p.encode("utf8")))
if __name__=="__main__":apply()
