"""Apply Fix5.2 after the established server source composition, before Go build."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent

def once(s,a,b):
    if s.count(a)!=1: raise RuntimeError("GODOT51_ANCHOR "+a[:110]+" count="+str(s.count(a)))
    return s.replace(a,b,1)

def patch_bridge(s):
    s=once(s,'var rejected_sources: Dictionary = {}','''var rejected_sources: Dictionary = {}
var retry_after: Dictionary = {}
var local_owned: Dictionary = {}
var local_stable: Dictionary = {}
var local_applied := 0
var stretch := RegEx.new()
var sentence_break := RegEx.new()''')
    s=once(s,'warmup_until=Time.get_ticks_msec()+25000','''stretch.compile("([A-Za-z])\\\\1{3,}")
    sentence_break.compile("[!?…]+[ \\t]+|[.]{2,}[ \\t]+")
    warmup_until=Time.get_ticks_msec()+15000''')
    s=once(s,'func _catalog():\n    _release_display_domains()','func _catalog():\n    _release_local_all()\n    retry_after.clear()\n    _release_display_domains()')
    s=once(s,'func _plan(s: String, rich: bool) -> Dictionary:', (HERE/'bridge_add.gd').read_text()+'\nfunc _plan(s: String, rich: bool) -> Dictionary:')
    s=once(s,'    if s.length()<2 or s.length()>65536:\n        return {}','''    if s.length()<2 or s.length()>65536:
        return {}
    if s.strip_edges().begins_with("<<"):
        return _dramatic_plan(s,rich)''')
    s=once(s,'            if _display_key(tag)', '            if _speaker_marker(s,pos,end,tag) or _display_key(tag)')
    # CRLF is a single line delimiter. Preserve the original bytes on output.
    s=once(s,'        var segment = s.substr(from,pos-from)\n        if not _piece(parts,segment):','''        var segment = s.substr(from,pos-from)
        var newline="\\n"
        if c=="\\n" and segment.ends_with("\\r"):
            segment=segment.trim_suffix("\\r")
            newline="\\r\\n"
        if not _piece(parts,segment):''')
    s=once(s,'            parts.append({"literal":"\\n"})\n            parsed+="\\n"','            parts.append({"literal":newline})\n            parsed+=newline')
    s=once(s,'func _enqueue(s: String, priority: bool):\n    if cache_ready.has(s) or rejected_sources.has(s) or s==current:\n        return','''func _enqueue(s: String, priority: bool):
    if cache_ready.has(s) or rejected_sources.has(s) or s==current:
        return
    if retry_after.has(s):
        if Time.get_ticks_msec()<int(retry_after[s]):
            return
        retry_after.erase(s)''')
    s=once(s,'        _reject(current)\n        current = ""','        _retry_later(current)\n        current = ""')
    s=once(s,'        phase="Motor sin respuesta"\n        _reject(s)','        phase="Motor sin respuesta"\n        _retry_later(s)')
    old='''    var complete := true
    var target := ""
    for part in plan["parts"]:
        if part.has("literal"):
            target+=String(part["literal"])
        else:
            var source: String = part["source"]
            if cache_ready.has(source):
                target+=String(cache_ready[source])
            elif rejected_sources.has(source):
                target+=source # retain rejected fragments, never lose words
            else:
                complete=false
                _enqueue(source,priority)'''
    # Fix4.9 adds a no-partial-Japanese guard inside this loop.
    if old not in s:
        old=old.replace("                target+=source # retain rejected fragments, never lose words","                target+=source # retain rejected fragments, never lose words\n                if plan.get(\"ja_literal\",false) or _r64_has_japanese(s):\n                    complete=false")
    s=once(s,old,'''    var resolved=_resolve_plan(plan,priority)
    var complete: bool=resolved["ready"]
    var target: String=resolved["text"]''')
    s=once(s,'(parsed!=null and parsed!=plan["parsed"])','(parsed!=null and String(parsed).replace("\\r\\n","\\n")!=String(plan["parsed"]).replace("\\r\\n","\\n"))')
    s=once(s,'    if not legacy_rich_refresh or n.threaded or n.is_selection_enabled() or not _is_full(n):','    if n.threaded or n.is_selection_enabled() or not _is_full(n):')
    # Rebuild only a proven identical stale stack, not arbitrary rich formatting.
    s=once(s,'    if _visit_native_domain(n):\n        return item_budget','''    if _local_display(n):
        return item_budget
    if _visit_native_domain(n):
        return item_budget''')
    s=once(s,'func _untrack_surface(n: Node):\n    _release_display_domain(n)','''func _untrack_surface(n: Node):
    _release_local(n,false)
    local_stable.erase(n.get_instance_id())
    _release_display_domain(n)''')
    s=once(s,'    _release_gate()\n    _release_display_domains()','    _release_gate()\n    _release_local_all()\n    _release_display_domains()')
    s=once(s,'    style.bg_color=Color(0.06,0.10,0.16,0.92)','''    style.bg_color=Color(0.14,0.09,0.18,0.94)
    style.border_color=Color(0.67,0.38,0.87,1.0)
    style.border_width_left=3''')
    a='    rows[0].text="IA Traductora - Godot 4.x Fix4.7" if expanded else (notice if Time.get_ticks_msec()<warmup_until and not notice.is_empty() else "IA Traductora | F10")'
    s=once(s,a,'    rows[0].text="IA Traductora | GODOT | F10"')
    s=once(s,'    if gate_active:\n        rows[0].text=_gate_caption()+" | F10"\n','')
    s=once(s,'        rows[1].text="Preparando textos iniciales"','        rows[1].text=_gate_caption()')
    s=once(s,'    rows[2].text="Vistos:','    rows[1].text="Fix5.2 | "+rows[1].text\n    rows[2].text="Vistos:')
    s=once(s,'    for i in range(1,rows.size()):','    rows[4].text+="\\nAplicaciones directas: %d | Reintentos: %d" % [local_applied,retry_after.size()]\n    for i in range(1,rows.size()):')
    # Real Dialogic and Dialogue Manager inline presentation tags.
    s=once(s,'var stretch := RegEx.new()','var stretch := RegEx.new()\nvar timing51 := RegEx.new()\nvar effect51 := RegEx.new()\nvar fontsize51 := RegEx.new()')
    s=once(s,'    warmup_until=Time.get_ticks_msec()+15000','''    timing51.compile("^(speed|wait|pause|p)(=-?[0-9]{1,4}([.][0-9]{1,4})?)?$")
    effect51.compile("^(wave|shake)( (amp|freq|rate|level|connected)=-?[0-9]{1,4}([.][0-9]{1,4})?){0,5}$")
    fontsize51.compile("^font_size=[0-9]{1,3}$")
    warmup_until=Time.get_ticks_msec()+15000''')
    s=once(s,'            if not rich:\n                return {}','''            if tag in ["input","next"] or timing51.search(tag)!=null:
                if not rich:
                    return {}
                parts.append({"literal":raw})
                pos=end+1
                from=pos
                if parts.size()>768:
                    return {}
                continue
            if not rich:
                return {}''')
    s=once(s,'                if color_tag.search(tag)!=null:\n                    name="color"','''                if color_tag.search(tag)!=null:
                    name="color"
                elif effect51.search(tag)!=null:
                    name=tag.split(" ",false)[0]
                elif fontsize51.search(tag)!=null:
                    name="font_size"''')
    return s

def apply(root, previous=None):
    ui=Path(root)/'cmd/servidor'
    a=ui/'godot_assets'
    gen=['bridge.gd','bridge_modern.gd','bridge_modern47.gd']
    # Retain each exact previous installed bridge for migration/restoration.
    r1=ui/'godot_r1.go'
    s=r1.read_text(encoding='utf8')
    history=[]
    for i,name in enumerate(gen):
        f=a/name
        source=f.read_bytes()
        old=previous[i] if previous is not None else source
        recovery=f'bridge_fix51_previous_{i}.recovery'
        (a/recovery).write_bytes(old)
        var=f'godotBridgeFix51Previous{i}'
        history.append(f'value==hash({var})')
        s=once(s,'func godotModernHistory(value string)bool{return ',f'//go:embed godot_assets/{recovery}\nvar {var} []byte\n\nfunc godotModernHistory(value string)bool{{return ')
        # Anchor insertion introduces same function signature only once.
        data=old.decode('utf8').replace('\r\n','\n')
        if source!=old:
            recovery2=f'bridge_fix51_source_{i}.recovery'
            (a/recovery2).write_bytes(source)
            var2=f'godotBridgeFix51Source{i}'
            history.append(f'value==hash({var2})')
            s=once(s,'func godotModernHistory(value string)bool{return ',f'//go:embed godot_assets/{recovery2}\nvar {var2} []byte\n\nfunc godotModernHistory(value string)bool{{return ')
        f.write_text(patch_bridge(data),encoding='utf8',newline='\n')
    s=once(s,'func godotModernHistory(value string)bool{return ','func godotModernHistory(value string)bool{return '+'||'.join(history)+'||')
    r1.write_text(s,encoding='utf8',newline='\n')
    f=ui/'godot_r2_pack.go';s=f.read_text(encoding='utf8')
    s=once(s,'(godotAncientPack(d)&&image.Machine==pe.IMAGE_FILE_MACHINE_I386&&is32))','(godotAncientPack(d)&&image.Machine==pe.IMAGE_FILE_MACHINE_I386&&is32)||godotModernPE32(d,exe,image))')
    f.write_text(s,encoding='utf8',newline='\n')
    shutil.copyfile(HERE/'pe32.go',ui/'godot_fix51_pe32.go')
    shutil.copyfile(HERE/'fix51_test.go',ui/'godot_fix51_test.go')
    shutil.copyfile(HERE/'typed_text.go',ui/'godot_fix51_typed.go')
    f=ui/'godot_prepare47.go';s=f.read_text(encoding='utf8')
    s=once(s,'func godotPrepareParts(s string) []string {',(HERE/'prepare_add.go').read_text()+'\nfunc godotPrepareParts(s string) []string {')
    s=once(s,'\tif godotPrepareEligible(s){return []string{s}}','''\tif core:=strings.TrimSpace(s);strings.HasPrefix(core,"<<"){
        if !strings.HasSuffix(core,">>")||len(core)<6{return nil}
        body:=core[2:len(core)-2];if strings.ContainsAny(body,"<>"){return nil}
        return godotPrepareParts(body)
    }
    s=strings.ReplaceAll(s,"\\r\\n","\\n")
    if godotPrepareEligible(s){return []string{s}}''')
    s=once(s,'if godotDisplayKey(tag)','if godotSpeakerMarker(s,i,i+k+1,tag)||godotDisplayKey(tag)')
    s=once(s,'if strings.HasPrefix(tag,"/"){','if godot51ControlTag(tag){i+=k+2;start=i;continue};if strings.HasPrefix(tag,"/"){')
    s=once(s,'default:if !godotPrepareColor.MatchString(tag){return nil};name="color"','default:if effect:=godot51EffectName(tag);effect!=""{name=effect}else{if !godotPrepareColor.MatchString(tag){return nil};name="color"}')
    s=once(s,'func godotPrepareExtract(name string,raw []byte,add func(string))bool{','''func godotPrepareExtract(name string,raw []byte,add func(string))bool{
 if godot51TimelineName(name){return godot51Timeline(name,raw,add)}
 if strings.EqualFold(path.Ext(name),".gd"){return godot51ScriptDialogue(name,raw,add)}''')
    s=once(s,'&&!(ext==".txt"&&godotPrepareTextName(name))&&!godotStoryININame(name)', '&&!(ext==".txt"&&godotPrepareTextName(name))&&!godotStoryININame(name)&&!godot51TimelineName(name)&&ext!=".gd"')
    s=once(s,"for _,part:=range godotPrepareParts(s)", "for _,part:=range godot51PrepareCandidates(s)")
    f.write_text(s,encoding='utf8',newline='\n')
    # Installer text may be composed from older UI strings. Change only
    # the Godot-specific revision, not global build IDs or other engines.
    for f in [ui/'ui_godot_windows.go',ui/'godot_r1.go',ui/'main.go']:
        if f.exists():
            data=f.read_text(encoding='utf8')
            new=data.replace("IA_GODOT_FIX4.7","IA_GODOT_FIX5.2").replace("IA_GODOT_FIX5.0","IA_GODOT_FIX5.2").replace("Godot 4.x Fix5.0","Godot 4.x Fix5.2")
            if data!=new:f.write_text(new,encoding='utf8',newline='\n')
    print("GODOT51_APPLIED")
if __name__=='__main__':
    import sys
    apply(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd())
