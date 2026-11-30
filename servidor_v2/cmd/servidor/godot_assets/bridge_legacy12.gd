extends Node
# Legacy 1.x/2.x presentation-only adapter (R13 controlled profile).
# Only explicitly authorized native display surfaces may be changed.
# A trusted outside launcher supplies an owned per-session mailbox.
# This bridge never launches an executable, installs resources or connects
# to a remote service. Legacy 1.x lacks the modern worker SHA256 binding.
const SCHEMA="ia-godot-legacy-mailbox-v1"
const MAX_QUEUE=1024
const MAX_INDEXED_SURFACES=100000
var mailbox=""
var warmup_until=0
var gate_active=false
var next_progress_read=0
var auto_progress={}

var token=""
var phase="Motor no disponible"
var locale=""
var queue=[]
var urgent=[]
var rejected={}
var requested=0
var seen={}
var resolved={}
var own_targets={}
var current=""
var sequence=0
var started=0
var connected=false
var elapsed=0.0
var accepted=0
var applied=0
var failed=0
var rows=[]
var expanded=false
var surface_index={}
var bootstrap_stack=[]
var index_ready=false
var index_dirty=true
var index_overflow=0
var indexed_world_nodes=0
var ui_walk=[]
var ui_cursor=0
var rejected_count=0

func _ready():
    print("IA_GODOT_LEGACY_READY_BEGIN")
    set_pause_mode(PAUSE_MODE_PROCESS)
    set_message_translation(false)
    print("IA_GODOT_LEGACY_HUD_BEGIN")
    _make_hud()
    print("IA_GODOT_LEGACY_HUD_READY")
    set_process_input(true)
    set_process(true)
    mailbox=OS.get_environment("IA_GODOT_LEGACY_MAILBOX").replace("\\","/")
    token=OS.get_environment("IA_GODOT_LEGACY_TOKEN")
    if mailbox.length()==0 or token.length()!=64:
        return
    var session_path=mailbox.plus_file("session.json")
    var d=_read_json(session_path)
    if _value(d,"schema","")!=SCHEMA:
        return
    if _value(d,"token","")!=token:
        return
    print("IA_GODOT_LEGACY_SESSION_VERIFIED")
    locale=TranslationServer.get_locale()
    connected=true
    warmup_until=OS.get_ticks_msec()+25000
    phase="Traduciendo"
    get_tree().connect("tree_changed",self,"_tree_dirty")
    get_tree().connect("node_removed",self,"_untrack_surface")
    _begin_index()
    _start_gate()

func _value(d,k,fallback):
    if typeof(d)==TYPE_DICTIONARY and d.has(k):
        return d[k]
    return fallback

func _read_json(path):
    var f=File.new()
    if not f.file_exists(path) or f.open(path,File.READ)!=OK:
        return {}
    var length=f.get_len()
    if length<=0 or length>65536:
        f.close()
        return {}
    # Godot 1.0 File.get_as_text() drops the final line when get_line()
    # has already reached EOF. Our mailbox is a single UTF-8 JSON line.
    # In that version Dictionary.parse_json("") may dereference null.
    # Read the actual line directly and never parse an empty/truncated file.
    var raw=f.get_line()
    var position=f.get_pos()
    f.close()
    if position!=length or raw.empty():
        return {}
    raw=raw.strip_edges()
    if raw.length()<2:
        return {}
    if not raw.begins_with("{") or raw.substr(raw.length()-1,1)!="}":
        return {}
    var d={}
    if d.parse_json(raw)!=OK:
        return {}
    return d

func _publish(d):
    var f=File.new()
    var tmp=mailbox.plus_file("request.tmp")
    var final_path=mailbox.plus_file("request.json")
    if f.file_exists(final_path) or f.file_exists(tmp):
        return false
    if f.open(tmp,File.WRITE)!=OK:
        return false
    f.store_string(d.to_json())
    f.close()
    # Directory.new() defaults to ACCESS_RESOURCES. In exported legacy
    # projects the resource backend is read-only DirAccessPack even when
    # rename receives an absolute path. Open the actual OS directory first.
    var dir=Directory.new()
    if dir.open(mailbox)!=OK:
        return false
    return dir.rename(tmp,final_path)==OK

# Only literal key legends and numeric percentages are presentation text.
# Format placeholders, URLs, code, file paths and unknown tags stay protected.
func _display_key(s):
    if s.length()==1 and "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789".find(s)>=0:
        return true
    return s in ["Space","Enter","Return","Esc","Escape","Tab","Backspace","Delete","Shift","Ctrl","Control","Alt","Up","Down","Left","Right","Left Mouse Button","Right Mouse Button","Middle Mouse Button","LMB","RMB","MMB","F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12"]

func _percent_ok(s):
    for i in range(s.length()):
        if s.substr(i,1)!="%":
            continue
        var before=i-1
        while before>=0 and (s.substr(before,1)==" " or s.substr(before,1)==" "):
            before-=1
        if before<0 or "0123456789".find(s.substr(before,1))<0:
            return false
        if i+1<s.length() and "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_".find(s.substr(i+1,1))>=0:
            return false
    return true

func _fraction_token(word):
    var core=word
    while core.length()>0 and ".,;:!?)]".find(core.substr(core.length()-1,1))>=0:
        core=core.substr(0,core.length()-1)
    if core.begins_with("("):
        core=core.substr(1,core.length()-1)
    var halves=core.split("/")
    if halves.size()!=2:
        return false
    for half in halves:
        if half.length()==0:
            return false
        for i in range(half.length()):
            if "0123456789".find(half.substr(i,1))<0:
                return false
    return true

func _prose_slash(s):
    if s.find("/")<0:
        return true
    if s.find(" ")<0 or s.find("//")>=0 or s.strip_edges().begins_with("/"):
        return false
    for word in s.split(" ",false):
        if word.find("/")>=0 and not _fraction_token(word) and (word.find(".")>=0 or word.find(":")>=0 or word.begins_with("/") or word.ends_with("/")):
            return false
    return true

func _plain(s):
    if typeof(s)!=TYPE_STRING or s.length()<2 or s.length()>4096:
        return false
    if s.strip_edges().empty():
        return false
    for c in ["[","]","{","}","\\","\n","\r","\t","<",">","="]:
        if s.find(c)>=0:
            return false
    return _percent_ok(s) and _prose_slash(s)

func _marked(n):
    # Old setters store their argument in the public text property.
    # Explicit authorization is indispensable; do not infer it from
    # a node's name, visibility, class alone or absence of a script.
    if not n.is_visible() or not n.can_translate_messages():
        return false
    if n.get_script()!=null or not n.has_meta("ia_legacy_display_only"):
        return false
    return n.get_meta("ia_legacy_display_only")==true

func _target_piece(s,priority=false):
    if not _plain(s) or own_targets.has(s) or rejected.has(s):
        return ""
    # Never replace an existing native catalogue entry. In particular,
    # do not install a global Translation resource: it would also change
    # unmarked controls sharing the same source.
    if str(TranslationServer.translate(s))!=s:
        return ""
    if resolved.has(s):
        var t=resolved[s]
        if str(TranslationServer.translate(t))==t:
            return t
        return ""
    if not seen.has(s) and queue.size()+urgent.size()<MAX_QUEUE:
        seen[s]=true
        requested+=1
        if priority:
            urgent.append(s)
        else:
            queue.append(s)
    return ""

func _legend_plan(s):
    var parts=[]
    var pos=0
    while pos<s.length():
        var left=s.find("[",pos)
        if left<0:
            left=s.length()
        var segment=s.substr(pos,left-pos)
        var core=segment.strip_edges()
        if not core.empty():
            if not _plain(core):
                return []
            var at=segment.find(core)
            if at>0:
                parts.append({"literal":segment.substr(0,at)})
            parts.append({"source":core})
            var end=at+core.length()
            if end<segment.length():
                parts.append({"literal":segment.substr(end,segment.length()-end)})
        elif not segment.empty():
            parts.append({"literal":segment})
        if left==s.length():
            break
        var right=s.find("]",left+1)
        if right<0 or right-left>64 or not _display_key(s.substr(left+1,right-left-1)):
            return []
        parts.append({"literal":s.substr(left,right-left+1)})
        pos=right+1
        if parts.size()>256:
            return []
    return parts

func _target(s,priority=false):
    if s.length()>65536 or own_targets.has(s):
        return ""
    if s.find("\n")<0 and s.find("[")<0:
        return _target_piece(s,priority)
    var lines=s.split("\n",true)
    if lines.size()>256:
        return ""
    var result=""
    var complete=true
    for i in range(lines.size()):
        if i>0:
            result+="\n"
        var line=lines[i]
        var parts=_legend_plan(line)
        if parts.empty():
            result+=line
            continue
        for part in parts:
            if part.has("literal"):
                result+=part["literal"]
            else:
                var source=part["source"]
                if rejected.has(source):
                    result+=source
                else:
                    var t=_target_piece(source,priority)
                    if t.empty():
                        complete=false
                        result+=source
                    else:
                        result+=t
    if complete and result!=s:
        return result
    return ""

func _apply_rich(n):
    if not n.has_method("get_bbcode") or not n.has_method("set_bbcode") or not n.has_method("is_using_bbcode"):
        return
    var raw=n.call("get_bbcode")
    if typeof(raw)!=TYPE_STRING or raw.empty() or own_targets.has(raw):
        return
    # Legacy engines cannot inspect an externally pushed rich stack.
    # Only plain marked BBCode captions are admitted; tags remain untouched.
    # The old marked-only native contract may retain simple opening
    # styles, but does not reconstruct any external or custom stack.
    var body=raw
    var prefix=""
    for i in range(8):
        var matched=false
        for tag in ["[b]","[i]","[u]","[s]"]:
            if body.begins_with(tag):
                prefix+=tag
                body=body.substr(tag.length(),body.length()-tag.length())
                matched=true
                break
        if not matched:
            break
    if body.find("[")>=0 or body.find("]")>=0:
        return
    var translated=_target(body,true)
    if translated.empty():
        return
    var target=prefix+translated
    if n.call("get_bbcode")!=raw:
        return
    if n.has_method("get_visible_characters") and n.has_method("get_total_character_count"):
        var count=n.call("get_visible_characters")
        if count>=0 and (count==0 or count<n.call("get_total_character_count")):
            return
    n.call("set_bbcode",target)
    if n.has_method("set_percent_visible"):
        n.call("set_percent_visible",1.0)
    elif n.has_method("set_visible_characters"):
        n.call("set_visible_characters",-1)
    if n.call("get_bbcode")==target:
        own_targets[target]=true
        applied+=1

func _apply_text(n,priority=false):
    var s=n.get_text()
    var target=_target(s,priority)
    if not target.empty() and n.get_text()==s:
        # Only authorized display labels arrive here; the scan excluded
        # partially revealed labels. Preserve their completed native state.
        var complete_label=n.is_type("Label")
        n.set_text(target)
        if complete_label and n.get_text()==target:
            n.set_percent_visible(1.0)
        if n.get_text()==target:
            own_targets[target]=true
            applied+=1

func _apply_item(n,index):
    # A popup must be independently authorized. Only its caption is
    # writable; the item ID, metadata, flags and signals are untouched.
    if n.is_item_separator(index) or not n.get_item_submenu(index).empty():
        return
    var s=n.get_item_text(index)
    var target=_target(s,true)
    if not target.empty() and n.get_item_text(index)==s:
        n.set_item_text(index,target)
        if n.get_item_text(index)==target:
            own_targets[target]=true
            applied+=1

func _tree_dirty():
    # Coalesce changes. Never abandon a large unfinished traversal.
    index_dirty=true

func _untrack_surface(n):
    var id=n.get_instance_ID()
    if surface_index.has(id):
        surface_index.erase(id)
        index_dirty=true

func _track_surface(n):
    if not n.is_type("Label") and not n.is_type("Button") and not n.is_type("PopupMenu") and not n.is_type("RichTextLabel"):
        return
    if n==self or is_a_parent_of(n):
        return
    var id=n.get_instance_ID()
    if not surface_index.has(id) and surface_index.size()>=MAX_INDEXED_SURFACES:
        index_overflow+=1
        return
    surface_index[id]=weakref(n)

func _begin_index():
    bootstrap_stack=[]
    bootstrap_stack.append({"ref":weakref(get_tree().get_root()),"next":-2})
    index_ready=false
    index_dirty=false
    index_overflow=0
    indexed_world_nodes=0

func _index_step():
    if index_ready and index_dirty:
        _begin_index()
    var budget=1024
    var until=OS.get_ticks_msec()+4
    while budget>0 and bootstrap_stack.size()>0 and OS.get_ticks_msec()<until:
        budget-=1
        var i=bootstrap_stack.size()-1
        var frame=bootstrap_stack[i]
        var n=frame["ref"].get_ref()
        if n==null or n==self or not n.is_inside_tree() or is_a_parent_of(n):
            bootstrap_stack.remove(i)
            continue
        if int(frame["next"])==-2:
            indexed_world_nodes+=1
            _track_surface(n)
            frame["next"]=n.get_child_count()-1
        var next=min(int(frame["next"]),n.get_child_count()-1)
        if next<0:
            bootstrap_stack.remove(i)
            continue
        frame["next"]=next-1
        bootstrap_stack[i]=frame
        bootstrap_stack.append({"ref":weakref(n.get_child(next)),"next":-2})
    index_ready=bootstrap_stack.size()==0

func _scan():
    # Index only controls, then scan them in independent small batches.
    # Marked native controls retain their old explicit presentation contract.
    if ui_walk.size()==0 or ui_cursor>=ui_walk.size():
        # Dictionary.values() is absent in Godot 1.0, 1.1 and 2.0.
        # All four legacy engines implement keys(). Snapshot IDs once
        # per pass, then resolve only the bounded batch of live controls.
        ui_walk=surface_index.keys()
        ui_cursor=0
    var budget=96
    var menu_budget=128
    while ui_cursor<ui_walk.size() and budget>0:
        var id=ui_walk[ui_cursor]
        ui_cursor+=1
        budget-=1
        # A control can disappear between batches. Never dereference an
        # erased index entry or a freed native object.
        if not surface_index.has(id):
            continue
        var n=surface_index[id].get_ref()
        if n==null or n==self or not n.is_inside_tree() or is_a_parent_of(n):
            continue
        if n.is_type("RichTextLabel"):
            if _marked(n):
                _apply_rich(n)
        elif n.is_type("Label"):
            if not _marked(n):
                continue
            var p=n.get_percent_visible()
            if p>=0 and p<1:
                _target(n.get_text(),true)
                continue
            _apply_text(n,n.get_text().length()>=45)
        elif n.is_type("Button") and not n.is_type("OptionButton"):
            if _marked(n):
                _apply_text(n,true)
        elif n.is_type("PopupMenu"):
            if not _marked(n):
                continue
            var count=min(n.get_item_count(),min(64,menu_budget))
            for index in range(count):
                _apply_item(n,index)
                menu_budget-=1

func _disconnect(message):
    connected=false
    failed+=1
    phase=message
    current=""
    queue.clear()
    urgent.clear()

func _receive():
    if current.empty():
        return
    var f=File.new()
    var path=mailbox.plus_file("reply.json")
    if not f.file_exists(path):
        if OS.get_ticks_msec()-started>15000:
            _disconnect("Motor sin respuesta")
        return
    var d=_read_json(path)
    if _value(d,"schema","")!=SCHEMA or _value(d,"token","")!=token or int(_value(d,"seq",-1))!=sequence or _value(d,"source","")!=current:
        _disconnect("Respuesta no verificada")
        return
    var dir=Directory.new()
    if dir.open(mailbox)!=OK:
        _disconnect("Directorio de respuesta bloqueado")
        return
    if dir.remove(path)!=OK:
        _disconnect("Respuesta bloqueada")
        return
    var t=_value(d,"text","")
    if typeof(t)==TYPE_STRING and t!=current and _plain(t):
        resolved[current]=t
        accepted+=1
    else:
        if rejected.size()>=4096:
            rejected.erase(rejected.keys()[0])
        rejected[current]=true
        rejected_count+=1
    seen.erase(current)
    current=""
    if queue.size()==0 and urgent.size()==0:
        phase="Cola al dia"
    else:
        phase="Traduciendo"

func _process(delta):
    if connected:
        _index_step()
    elapsed+=delta
    if elapsed<0.15:
        return
    elapsed=0
    if connected:
        if TranslationServer.get_locale()!=locale:
            _disconnect("Idioma cambiado")
        else:
            _receive()
            if connected:
                _scan()
                if current.empty() and (queue.size()>0 or urgent.size()>0):
                    if urgent.size()>0:
                        current=urgent[0]
                        urgent.remove(0)
                    else:
                        current=queue[0]
                        queue.remove(0)
                    sequence+=1
                    started=OS.get_ticks_msec()
                    var message={}
                    message["schema"]=SCHEMA
                    message["token"]=token
                    message["seq"]=sequence
                    message["source"]=current
                    if not _publish(message):
                        _disconnect("Solicitud bloqueada")
    _refresh_hud()

func _make_hud():
    var layer=CanvasLayer.new()
    layer.set_layer(100)
    add_child(layer)
    for i in range(5):
        var row=Label.new()
        row.set_message_translation(false)
        row.set_ignore_mouse(true)
        layer.add_child(row)
        rows.append(row)
    _refresh_hud()

func _start_gate():
    var f=File.new()
    var side=mailbox.get_base_dir()
    if f.file_exists(side.plus_file("startup-nopause-v1.flag")):
        return
    if not (f.file_exists(side.plus_file("auto-prepare-v5.json")) or f.file_exists(side.plus_file("auto-prepare-v4.json")) or f.file_exists(side.plus_file("auto-prepare-v3.json")) or f.file_exists(side.plus_file("auto-prepare-v2.json"))) or f.file_exists(side.plus_file("prepared-v1.json")):
        return
    if not get_tree().has_method("set_pause") or not get_tree().has_method("is_paused") or get_tree().call("is_paused"):
        return
    gate_active=true
    get_tree().call("set_pause",true)

func _release_gate():
    if not gate_active:
        return
    gate_active=false
    if get_tree()!=null and get_tree().has_method("is_paused") and get_tree().call("is_paused"):
        get_tree().call("set_pause",false)

func _tick_gate():
    if not gate_active:
        return
    var total=int(_value(auto_progress,"initial_total",0))
    var done=int(_value(auto_progress,"initial_done",0))
    var state=str(_value(auto_progress,"state",""))
    if OS.get_ticks_msec()>=warmup_until or state=="done" or state=="error" or state=="stopped" or (total>0 and done>=total) or not connected:
        _release_gate()

func _preparation_notice():
    if not connected or mailbox.empty():
        return ""
    var now=OS.get_ticks_msec()
    if now>=next_progress_read:
        next_progress_read=now+250
        var p=_read_json(mailbox.get_base_dir().plus_file("auto-progress-v1.json"))
        if _value(p,"schema","")=="ia-godot-auto-progress-v1" and mailbox.get_file()=="legacy-session-"+str(_value(p,"nonce","")):
            auto_progress=p
    var done=int(_value(auto_progress,"done",0))
    var total=int(_value(auto_progress,"total",0))
    if total>0 and done>=0 and done<=total and _value(auto_progress,"state","")=="working":
        return "Preparando IA: "+str(done)+"/"+str(total)+" | Puedes jugar"
    return ""

func _refresh_hud():
    if rows.size()!=5:
        return
    var viewport=get_tree().get_root()
    var bounds=viewport.get_visible_rect()
    var dimensions=bounds.size
    var x=max(8,dimensions.x-300)
    var notice=_preparation_notice()
    _tick_gate()
    if expanded:
        rows[0].set_text("IA Traductora - Godot antiguo")
    elif OS.get_ticks_msec()<warmup_until and not notice.empty():
        rows[0].set_text(notice)
    else:
        rows[0].set_text("IA Traductora | F10")
    if gate_active:
        rows[0].set_text("Inicio "+str(_value(auto_progress,"initial_done",0))+"/"+str(_value(auto_progress,"initial_total",0))+" | F9 jugar")
    if notice.empty():
        rows[1].set_text(phase)
    else:
        rows[1].set_text(notice)
    rows[2].set_text("Vistos: "+str(requested)+" | Listos: "+str(accepted))
    rows[3].set_text("Pendientes: "+str(queue.size()+urgent.size())+" | Fallos: "+str(failed)+" | Rech.: "+str(rejected_count))
    rows[4].set_text("Aplicados: "+str(applied)+" | UI: "+str(surface_index.size())+" | Limite: "+str(index_overflow))
    for i in range(5):
        rows[i].set_pos(Vector2(x,8+i*22))
        if i==0 or expanded:
            rows[i].show()
        else:
            rows[i].hide()

func _input(event):
    if gate_active and event.type==InputEvent.KEY and event.is_pressed() and not event.is_echo() and event.scancode==KEY_F9:
        _release_gate()
        get_tree().set_input_as_handled()
        return
    if event.type==InputEvent.KEY and event.is_pressed() and not event.is_echo() and event.scancode==KEY_F10:
        expanded=not expanded
        _refresh_hud()
        get_tree().set_input_as_handled()


func _exit_tree():
    _release_gate()
