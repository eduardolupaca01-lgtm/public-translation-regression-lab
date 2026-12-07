#!/usr/bin/env python3
"""R54 Fix9 plus Godot 4.9: Japanese display coverage, with unchanged engine ownership."""
import hashlib,json
from pathlib import Path
import apply_rpg_r54_fix8 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".servidor-r54-fix9-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R54-JA-FIX8-20261207"
BUILD="RPG-MVMZ-R54-JA-FIX9-20261207"
OLD_SHA="567790398043c9d77890c841ab73962482acc5dc77e0090d6751b746fa776ce3"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R63_ANCHOR:"+a[:180])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R63_RECEIPT_CHANGED")
        print("R63_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(path):
        raw=(root/path).read_bytes()
        if path in old and old[path]!=sha(raw):raise RuntimeError("R63_BASE_CHANGED:"+path)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R63_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',source("tools/r63_japanese_display.js.src")+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    var header58=r58HeaderLabel(text);if(header58!==null)return header58;',
        '    var header58=r58HeaderLabel(text);if(header58!==null)return header58;\n    var name63=!identity?r63NameCall(text):null;if(name63!==null)return name63;')
    p=once(p,'    var header=r62MvHeader(raw,true);if(!header||!header.body.trim())return null;',
        '    var header=r62MvHeader(raw,true)||r63UnadornedPlan(raw);if(!header||!header.body.trim())return null;')
    p=once(p,'hideLate(this);this._iaSourceMessage=null;',
        'hideLate(this);this._iaSourceMessage=null;this._iaR63FitScope=null;')
    p=once(p,'if(source==="ja"&&r58ContextPage(text))projection={message:$gameMessage,raw:rawText,text:old,used:false,r59Native:true};',
        'if(source==="ja"&&r63VisualPlan(old))this._iaR63FitScope={r59Native:true,text:old};\n                        if(source==="ja"&&r58ContextPage(text))projection={message:$gameMessage,raw:rawText,text:old,used:false,r59Native:true};')
    p=once(p,'finally{tsvProjection=previousProjection;bindNativeMessageBitmap(this);}',
        'finally{tsvProjection=previousProjection;this._iaR63FitScope=null;bindNativeMessageBitmap(this);}')
    p=once(p,'try{return newPage.apply(this,arguments);}finally{bindNativeMessageBitmap(this);}',
        'try{var out=newPage.apply(this,arguments);r63FitNative(this,arguments[0],tsvProjection&&tsvProjection.r59Native?tsvProjection:this._iaR63FitScope);return out;}finally{bindNativeMessageBitmap(this);}')
    p=once(p,'        "MV: "+r62Stats.pages+" · NPC: "+(r62Stats.npc+r62Stats.npcLate)+" · Estado: "+r62Stats.status+" · Actor: "+r62Stats.actor,',
        '        "MV: "+r62Stats.pages+" · NPC: "+(r62Stats.npc+r62Stats.npcLate)+" · Estado: "+r62Stats.status+" · Actor: "+r62Stats.actor,\n        "Ajuste MV: "+r63Stats.fit+" · Sin cabida: "+r63Stats.fitDenied+" · Vocativos: "+r63Stats.names,')
    p=once(p,'        r62Plan:r62PagePlan,','        r63NameCall:r63NameCall,r63FitRows:r63FitRows,r63Stats:r63Stats,\n        r62Plan:r62PagePlan,')
    w=source(WORKER)
    w=once(w,'def r55_numeric_surface(lang,original,out):',source("tools/r63_japanese_worker.py.src")+'\ndef r55_numeric_surface(lang,original,out):')
    w=once(w,'    out=r62_counter_surface(lang,original,out)','    out=r63_half_year_surface(lang,original,out)\n    out=r62_counter_surface(lang,original,out)')
    w=once(w,'variants=list(dict.fromkeys(r52_context_variants(original)+r55_variants(original)))[:12]',
        'variants=list(dict.fromkeys(r63_colloquial_variants(original)+r52_context_variants(original)+r55_variants(original)))[:12]')
    compile(w,WORKER,"exec")
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R54-FIX8-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-FIX9-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R54 Fix8 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 Fix9 plugin build"')
    t=once(t,'    await testR62JapaneseSurfaces();\n    await testR61NativePageCoalescing();',
        '    await testR63JapaneseCoverage();\n    await testR62JapaneseSurfaces();\n    await testR61NativePageCoalescing();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix8'){",
        source("tools/r63_japanese_tests.js.src")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54-fix9'){await testR63JapaneseCoverage();return;}\n    if(process.argv.slice(2).join(' ')==='--r54-fix8'){")
    u="cmd/servidor/rpg_hybrid_upgrade.go"
    upgrade=once(source(u),'owner.PluginSHA!="312433f861ab405346de9fcd5bf81253f4e2d333af33300e53b0fbf34c81fe27")',
        'owner.PluginSHA!="312433f861ab405346de9fcd5bf81253f4e2d333af33300e53b0fbf34c81fe27"&&owner.PluginSHA!="'+OLD_SHA+'")')
    updates={PLUGIN:p,WORKER:w,MAIN:main,TEST:t,u:upgrade}
    # Modern Godot display-only change. All three previously identical
    # bridge variants must be verified; keep their exact old hashes as
    # owned upgrade identities, not arbitrary user bridge authorization.
    godot_dir="cmd/servidor/godot_assets/"
    bridges=[godot_dir+v for v in ("bridge.gd","bridge_modern.gd","bridge_modern47.gd")]
    hashes=sorted({sha((root/v).read_bytes()) for v in bridges})
    for v in bridges:
        gd=source(v)
        gd=once(gd,'func _plan(s: String, rich: bool) -> Dictionary:',source("tools/godot_fix49_brackets.gd.src")+'\nfunc _plan(s: String, rich: bool) -> Dictionary:')
        gd=once(gd,'    if _plain(s):\n        return {"parts":[{"source":s}],"parsed":s}',
            '    var envelope = _ja_envelope(s)\n    if not envelope.is_empty():\n        return envelope\n    if _plain(s):\n        return {"parts":[{"source":s}],"parsed":s}')
        gd=once(gd,'            if not rich:\n                return {}\n            if tag.begins_with("/"):',
            '''            if _ja_literal_bracket(tag):
                parts.append({"literal":"["})
                if not _piece(parts,tag):
                    return {}
                parts.append({"literal":"]"})
                parsed+=raw
                pos=end+1
                from=pos
                if parts.size()>768:
                    return {}
                continue
            if not rich:
                return {}
            if tag.begins_with("/"):''')
        gd=once(gd,'    var parts: Array = []\n    var stack: Array[String] = []\n    var parsed := ""',
            '    var parts: Array = []\n    var stack: Array[String] = []\n    var parsed := ""\n    var ja_literal := false')
        gd=once(gd,'            if _ja_literal_bracket(tag):\n                parts.append',
            '            if _ja_literal_bracket(tag):\n                ja_literal=true\n                parts.append')
        gd=once(gd,'return {"parts":parts,"parsed":parsed} if sources>0 and sources<=256 else {}',
            'return {"parts":parts,"parsed":parsed,"ja_literal":ja_literal} if sources>0 and sources<=256 else {}')
        gd=once(gd,'                target+=source # retain rejected fragments, never lose words',
            '                target+=source # retain rejected fragments, never lose words\n                if plan.get("ja_literal",false):\n                    complete=false')
        # Existing native localization must use the same validated literal
        # plan; no override of non-simple nodes or original game domains.
        gd=once(gd,'    if not _plain(visible):\n        return false\n    if n is RichTextLabel:',
            '    var plan=_plan(visible,false)\n    if plan.is_empty() or plan["parsed"]!=visible:\n        return false\n    if n is RichTextLabel:')
        gd=once(gd,'    if not cache_ready.has(visible):\n        _enqueue(visible,true)\n        return true\n    if (n is Label or n is RichTextLabel) and not _is_full(n):\n        return true\n    var target=String(cache_ready[visible])\n    if not _target_plain(visible,target) or _numbers(target)!=_numbers(visible) or target==visible:',
            '''    var target=""
    var complete=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=String(part["literal"])
        else:
            var item=String(part["source"])
            if not cache_ready.has(item):
                _enqueue(item,true)
                complete=false
            else:
                var translated=String(cache_ready[item])
                if not _target_plain(item,translated) or _numbers(item)!=_numbers(translated):
                    complete=false
                target+=translated
    if not complete:
        return true
    if (n is Label or n is RichTextLabel) and not _is_full(n):
        return true
    if _numbers(target)!=_numbers(visible) or target==visible:''')
        updates[v]=gd
    g="cmd/servidor/godot_prepare47.go"
    go=source(g)
    go=once(go,'func godotPrepareParts(s string) []string {',source("tools/godot_fix49_brackets.go.src")+'\nfunc godotPrepareParts(s string) []string {')
    go=once(go,'\tif godotPrepareEligible(s){return []string{s}}','\tif body,ok:=godotJapaneseEnvelope(s);ok{return []string{body}}\n\tif godotPrepareEligible(s){return []string{s}}')
    go=once(go,"\t\t\tif k<0||k>63{return nil}\n\t\t\ttag:=s[i+1:i+1+k]", "\t\t\tif k<0||k>252{return nil}\n\t\t\ttag:=s[i+1:i+1+k]\n\t\t\tif utf8.RuneCountInString(tag)>63{return nil}")
    go=once(go,'\t\t\tif godotDisplayKey(tag){i+=k+2;start=i;continue}',
        '\t\t\tif godotDisplayKey(tag){i+=k+2;start=i;continue}\n\t\t\tif godotJapaneseLiteral(tag){if !piece(tag){return nil};i+=k+2;start=i;continue}')
    updates[g]=go
    g="cmd/servidor/godot_r1.go"
    s=source(g)
    s=once(s,'func godotModernHistory(value string)bool{return value==hash(godotBridgeR15)',
        'func godotModernHistory(value string)bool{return '+''.join('value=="'+h+'"||' for h in hashes)+'value==hash(godotBridgeR15)')
    updates[g]=s
    g="cmd/servidor/ui_godot_windows.go"
    updates[g]=once(source(g),'[IA_GODOT_FIX4.7] OPUS local.','[IA_GODOT_FIX4.9] OPUS local.')
    extra={"tools/apply_servidor_r54_fix9.py","tools/r63_japanese_display.js.src","tools/r63_japanese_worker.py.src","tools/r63_japanese_tests.js.src","tests/test_r63_japanese.py","tools/godot_fix49_brackets.gd.src","tools/godot_fix49_brackets.go.src","cmd/servidor/godot_fix49_test.go","tests/godot_fix49_plan_probe.py","docs/SERVIDOR_R54_FIX9.md"}
    for path in extra:
        if not (root/path).is_file():raise RuntimeError("R63_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({path:sha((root/path).read_bytes()) for path in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R63_SOURCE_COMPOSED",len(paths),"plugin",sha(p.encode("utf8")))
if __name__=="__main__":apply()
