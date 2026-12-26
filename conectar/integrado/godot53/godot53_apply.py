"""Fix5.3: targeted Dialogic presentation repair and verified prep cache."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def once(s,a,b):
    if s.count(a)!=1: raise RuntimeError("GODOT53_ANCHOR "+repr(a[:120])+" count="+str(s.count(a)))
    return s.replace(a,b,1)
def patch_bridge(s):
    s=once(s,'var prepared_requested := false','''var prepared_requested := false
var dialogic_seen := false
var dialogic_owned: Dictionary = {}
var dialogic_stable: Dictionary = {}
var dialogic_captured := 0
var dialogic_applied := 0
var dialogic_format := 0
var warm53_at := 0
var warm53_done := -128''')
    s=once(s,'func _catalog():\n    _release_local_all()', 'func _catalog():\n    _dialogic53_release()\n    warm53_done=-128\n    _release_local_all()')
    s=once(s,'func _plan(s: String, rich: bool) -> Dictionary:', 'func _plan(s: String, rich: bool, dialogic53: bool=false) -> Dictionary:')
    s=once(s,'if not style in ["b","i","u","s","color"]:', 'if not style in ["b","i","u","s","color"] and not (dialogic53 and style in ["shake","wave","font_size","center","left","right","fill"]):')
    s=once(s,'func _visit(n: Node, item_budget: int) -> int:',(HERE/'bridge_add.gd').read_text()+'\nfunc _visit(n: Node, item_budget: int) -> int:')
    s=once(s,'    if _local_display(n):\n        return item_budget','    if n is RichTextLabel and _visit_dialogic53(n):\n        return item_budget\n    if _local_display(n):\n        return item_budget')
    s=once(s,'func _untrack_surface(n: Node):\n    _release_local(n,false)','func _untrack_surface(n: Node):\n    dialogic_owned.erase(n.get_instance_id())\n    dialogic_stable.erase(n.get_instance_id())\n    _release_local(n,false)')
    s=once(s,'func _exit_tree():\n    _release_gate()','func _exit_tree():\n    _dialogic53_release()\n    _release_gate()')
    # v6 was invisible to the runtime warm cache. Do not add a startup pause.
    s=once(s,'if prepared or (FileAccess.file_exists(side.path_join("auto-prepare-v5.json"))','if prepared or (FileAccess.file_exists(side.path_join("auto-prepare-v6.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v5.json"))')
    s=once(s,'        if not loading_prepared:\n            _next_request()', '''        if not loading_prepared and dialogic_seen and urgent.is_empty() and pending.is_empty() and Time.get_ticks_msec()>=warm53_at and FileAccess.file_exists(side.path_join("auto-prepare-v6.json")):
            var done53=int(auto_progress.get("done",0))
            if done53-warm53_done>=128:
                warm53_at=Time.get_ticks_msec()+5000
                warm53_done=done53
                loading_prepared=true
                current_locale=locale
                if _request("/warm",{})!=OK:
                    loading_prepared=false
                    failed+=1
        if not loading_prepared:
            _next_request()''')
    s=once(s,'                _remember(s,t)\n                prepared_count+=1','                if not cache_ready.has(s):\n                    prepared_count+=1\n                _remember(s,t)')
    s=once(s,'    rows[1].text="Fix5.2 | "+rows[1].text','    rows[1].text="Fix5.3 | "+rows[1].text')
    s=once(s,'    for i in range(1,rows.size()):','    if dialogic_seen:\n        rows[4].text+="\\nDialogic: %d | Aplicados: %d | Formato: %d" % [dialogic_captured,dialogic_applied,dialogic_format]\n    for i in range(1,rows.size()):')
    return s
def apply(root, previous):
    ui=Path(root)/'cmd/servidor'
    r1=ui/'godot_r1.go'
    s=r1.read_text(encoding='utf8')
    history=[]
    for i,name in enumerate(['bridge.gd','bridge_modern.gd','bridge_modern47.gd']):
        f=ui/'godot_assets'/name
        old=previous[i]
        assert f.read_bytes()==old, "RECONSTRUCT_FIX52_BRIDGE_MISMATCH "+name
        recovery=f'bridge_fix53_previous_{i}.recovery'
        (f.parent/recovery).write_bytes(old)
        var=f'godotBridgeFix53Previous{i}'
        history.append(f'value==hash({var})')
        s=once(s,'func godotModernHistory(value string)bool{return ',f'//go:embed godot_assets/{recovery}\nvar {var} []byte\n\nfunc godotModernHistory(value string)bool{{return ')
        f.write_text(patch_bridge(old.decode('utf8').replace('\r\n','\n')),encoding='utf8',newline='\n')
    s=once(s,'func godotModernHistory(value string)bool{return ','func godotModernHistory(value string)bool{return '+'||'.join(history)+'||')
    r1.write_text(s,encoding='utf8',newline='\n')
    f=ui/'godot_prepare47.go';s=f.read_text(encoding='utf8')
    # Only a recognised presentation effect may remain implicitly open.
    s=once(s,'tag!="s"&&tag!="color"{return nil}', 'tag!="s"&&tag!="color"&&tag!="shake"&&tag!="wave"&&tag!="font_size"&&tag!="center"&&tag!="left"&&tag!="right"&&tag!="fill"{return nil}')
    s=once(s,' if !godotAbsent(destination){return nil}', ' if !godotAbsent(filepath.Join(side,"auto-prepare-v6.json")){return godot53RefreshDialogicPlan(d,target,filepath.Join(side,"auto-prepare-v6.json"))}\n if !godotAbsent(destination){return godot53RefreshDialogicPlan(d,target,destination)}')
    f.write_text(s,encoding='utf8',newline='\n')
    shutil.copyfile(HERE/'prepare53.go',ui/'godot_fix53_prepare.go')
    shutil.copyfile(HERE/'fix53_test.go',ui/'godot_fix53_test.go')
    for f in [ui/'ui_godot_windows.go',ui/'godot_r1.go',ui/'main.go']:
        if f.exists():
            data=f.read_text(encoding='utf8')
            new=data.replace("IA_GODOT_FIX5.2","IA_GODOT_FIX5.3").replace("Godot 4.x Fix5.2","Godot 4.x Fix5.3")
            if data!=new:f.write_text(new,encoding='utf8',newline='\n')
    print("GODOT53_APPLIED")
