extends Node
# Godot 3.0-3.6 candidate. This file is NOT installed by the released
# Servidor until native source and actual Windows export tests pass.
const SCHEMA = "ia-servidor-godot-r1"
const MENU_CAPTIONS = ["START","PLAY","CONTINUE","LOAD","SAVE","OPTIONS","SETTINGS","EXIT","QUIT","BACK","RESUME","GALLERY","CREDITS","HELP","MENU","LANGUAGE","CONTROLS","AUDIO","VIDEO","PAUSE","RETURN","NEXT","PREVIOUS","GAMEPLAY","VIDEOS","TUTORIAL","HISTORY","INVENTORY","STATUS","ABOUT","NEWS","UPDATES","GUIDE","RETRY","CONFIRM","CANCEL","YES","NO","SOUND","MUSIC","DISPLAY","GRAPHICS","SURVIVOR","BUILDER","LEADER","FARMER","REST","CLOSE","BUILDING","TASKS","QUESTS","SKILLS","ABILITIES","EQUIPMENT","MAP","JOURNAL","CHARACTERS","SHOP","BUY","SELL","TALK","ATTACK","DEFEND","CRAFT","TRAIN","SELECT","ACCEPT","DECLINE","DIFFICULTY","NEW","NORMAL","EASY","HARD"]
const CAPACITY = 4096
const MAX_INDEXED_SURFACES = 100000
var root_dir = ""
var side = ""
var warmup_until=0
var gate_active=false
var gate_button=null
var warm_requested=false
var loading_warm=false
var prepared_count=0
var rejected_format=0
var rich_owned={}
var color_tag=RegEx.new()
var next_progress_read=0
var auto_progress={}
var original_counts={}
var scan_completed={}

var nonce = ""
var worker_pid = -1
var verifier = null
var checking = false
var verify_mutex = Mutex.new()
var verify_done = false
var verify_valid = false
var session = {}
var request = null
var request_started = 0
var started_at = 0
var phase = "Verificando"
var locale = ""
var catalog = null
var queued = []
var urgent = []
var rejected = {}
var observed_count = 0
var rejected_count = 0
var discovered = {}
var resolved = {}
var current = ""
var current_locale = ""
var accepted = 0
var applied = 0
var failed = 0
var elapsed = 0.0
var expanded = false
var rows = []
var walk = []
var surface_index = {}
var bootstrap_stack = []
var index_ready = false
var index_overflow = 0
var indexed_world_nodes = 0
var rejected_filter = 0
var rejected_model = 0
var cursor = 0
var scene_id = 0
var keys = RegEx.new()
var numbers = RegEx.new()

func _ready():
    pause_mode = Node.PAUSE_MODE_PROCESS
    set_message_translation(false)
    var version = Engine.get_version_info()
    if int(version.major)!=3 or int(version.minor)<0 or int(version.minor)>6:
        set_process(false)
        set_process_input(false)
        return
    root_dir=ProjectSettings.globalize_path("res://")
    if root_dir.ends_with("/"):
        root_dir=root_dir.substr(0,root_dir.length()-1)
    # A server SDK may advertise standalone even with an actual source
    # project. Use the executable root only when no disk project exists.
    var disk=File.new()
    if root_dir.empty() or not disk.file_exists(root_dir.plus_file("project.godot")):
        root_dir=OS.get_executable_path().get_base_dir()
    side=root_dir.plus_file("IA Traductora Godot")
    print("IA_GODOT_CLASSIC_BOOT ",version.major,".",version.minor)
    var key_code=keys.compile("^[A-Z0-9_]+$|^[A-Za-z_][A-Za-z0-9_]*[.][A-Za-z_][A-Za-z0-9_.]*$|^(res|user|https?):")
    var num_code=numbers.compile("[0-9]+(?:[.,][0-9]+)*")
    var color_code=color_tag.compile("^color=(#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?|black|white|red|green|blue|yellow|orange|purple|pink|cyan|magenta|gray|grey|brown|lime|navy|teal|aqua|gold|silver|violet|coral)$")
    if key_code!=OK or num_code!=OK or color_code!=OK:
        phase="Filtro no disponible"
        print("IA_GODOT_CLASSIC_FILTER_ERROR")
        set_process(false)
        set_process_input(false)
        return
    warmup_until=OS.get_ticks_msec()+25000
    _build_hud()
    _start_gate()
    set_process_input(true)
    request=HTTPRequest.new()
    request.set_use_threads(true)
    request.set_max_redirects(0)
    request.set_body_size_limit(2097152)
    add_child(request)
    request.connect("request_completed",self,"_received")
    _reset_catalog()
    get_tree().connect("node_added",self,"_track_surface")
    get_tree().connect("node_removed",self,"_untrack_surface")
    _begin_index()
    verifier=Thread.new()
    checking=verifier.start(self,"_verify_thread",null)==OK
    if not checking:
        phase="Motor no disponible"

func _read_json(path,limit):
    var f=File.new()
    if f.open(path,File.READ)!=OK:
        return {}
    if f.get_len()>limit:
        f.close()
        return {}
    var value=parse_json(f.get_as_text())
    f.close()
    return value if typeof(value)==TYPE_DICTIONARY else {}

# Dictionary.get(key,default) is not bound in the earliest 3.0 engine.
func _value(d,key,default_value):
    return d[key] if typeof(d)==TYPE_DICTIONARY and d.has(key) else default_value

func _verify_thread(_unused):
    var owner=_read_json(side.plus_file("owner-v1.json"),1048576)
    var f=File.new()
    var valid=_value(owner,"schema","")==SCHEMA
    if valid and owner.has("target"):
        var target=owner.target
        valid=typeof(target)==TYPE_DICTIONARY and str(_value(target,"launcher","")).to_lower()==OS.get_executable_path().get_file().to_lower()
    if valid:
        valid=f.get_sha256(root_dir.plus_file("ia_godot_bridge/bridge.gd"))==_value(owner,"bridge_sha256","") and f.get_sha256(root_dir.plus_file("override.cfg"))==_value(owner,"override_sha256","")
    if valid:
        var hashes=_value(owner,"engine_sha256",{})
        valid=typeof(hashes)==TYPE_DICTIONARY
        if valid:
            var expected=str(_value(hashes,"IATraductora.exe",""))
            var worker=side.plus_file("engine/IATraductora.exe")
            valid=expected.length()==64 and f.file_exists(worker) and f.get_sha256(worker)==expected
    # Publish through a tiny mutex, never join a running thread from its
    # own deferred callback. Godot 3.0 has no Thread.is_alive().
    verify_mutex.lock()
    verify_valid=valid
    verify_done=true
    verify_mutex.unlock()
    return valid

func _poll_verifier():
    if not checking:
        return
    verify_mutex.lock()
    var done=verify_done
    var valid=verify_valid
    verify_mutex.unlock()
    if done:
        _verified(valid)

func _verified(valid):
    if not checking:
        return
    verifier.wait_to_finish()
    checking=false
    if not valid:
        phase="Motor no disponible"
        print("IA_GODOT_CLASSIC_OWNERSHIP_OR_WORKER_INVALID")
        return
    print("IA_GODOT_CLASSIC_VERIFIED")
    # This nonce correlates one local session; it is NOT the secret.
    # The Python worker generates the random 256-bit auth token itself.
    nonce=("%s:%s:%s:%s" % [OS.get_process_id(),OS.get_ticks_msec(),OS.get_unix_time(),randi()]).md5_text()
    worker_pid=OS.execute(side.plus_file("engine/IATraductora.exe"),PoolStringArray([
        "--godot-root",root_dir,"--godot-session",nonce,"--parent-pid",str(OS.get_process_id()),
        "--diagnostic-file",side.plus_file("worker-startup.json")]),false)
    started_at=OS.get_ticks_msec()
    phase="Conectando" if worker_pid>0 else "Motor no disponible"
    print("IA_GODOT_CLASSIC_WORKER_LAUNCH ",worker_pid>0)

func _reset_catalog():
    if catalog!=null:
        TranslationServer.remove_translation(catalog)
    locale=TranslationServer.get_locale()
    catalog=Translation.new()
    catalog.set_locale(locale)
    TranslationServer.add_translation(catalog)
    discovered.clear()
    resolved.clear()
    warm_requested=false
    prepared_count=0
    queued.clear()
    urgent.clear()
    rejected.clear()
    walk.clear()
    scene_id=0

# Use code-point ranges, not PCRE Unicode properties. Godot 3.0's
# official PCRE build does not support \p{...}. Same languages as worker.
func _has_letter(s):
    for i in range(s.length()):
        var c=s.ord_at(i)
        if (c>=65 and c<=90) or (c>=97 and c<=122) or (c>=0x3040 and c<=0x30ff) or (c>=0x3400 and c<=0x9fff):
            return true
    return false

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
    if typeof(s)!=TYPE_STRING or s.length()<2 or s.length()>4096 or not _has_letter(s) or (keys.search(s.strip_edges())!=null and not s.strip_edges() in MENU_CAPTIONS):
        return false
    for c in ["[","]","{","}","\\","\n","\r","\t","<",">","="]:
        if s.find(c)>=0:
            return false
    return _percent_ok(s) and _prose_slash(s)

func _target_plain(source, target):
    if _plain(target):
        return true
    if not source.strip_edges() in MENU_CAPTIONS or target.length()<2 or target.length()>40:
        return false
    for i in range(target.length()):
        if "ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜÑ".find(target.substr(i,1))<0:
            return false
    return true

func _digits(s):
    var result=[]
    for item in numbers.search_all(s):
        result.append(item.get_string())
    return result

func _enqueue(s,priority):
    if rejected.has(s) or resolved.has(s) or s==current:
        return
    if discovered.has(s):
        if priority and not discovered[s]:
            var pos=queued.find(s)
            if pos>=0:
                queued.remove(pos)
                urgent.append(s)
                discovered[s]=true
        return
    if queued.size()+urgent.size()>=CAPACITY:
        if priority and not queued.empty():
            discovered.erase(queued[queued.size()-1])
            queued.remove(queued.size()-1)
        else:
            return
    discovered[s]=priority
    observed_count+=1
    if priority:
        urgent.append(s)
    else:
        queued.append(s)

func _reject(s):
    if rejected.size()>=CAPACITY:
        rejected.erase(rejected.keys()[0])
    rejected[s]=true
    rejected_count+=1

func _piece(parts, segment):
    if segment.empty():
        return true
    if segment.find("\r")>=0 or segment.find("\t")>=0:
        return false
    var core = segment.strip_edges()
    if core.empty():
        parts.append({"literal":segment})
        return true
    if not _plain(core):
        if not _has_letter(core):
            for c in ["[","]","{","}","%","\\","<",">","/","="]:
                if core.find(c)>=0:
                    return false
            parts.append({"literal":segment})
            return true
        return false
    var start = segment.find(core)
    if start>0:
        parts.append({"literal":segment.substr(0,start)})
    parts.append({"source":core})
    var end = start+core.length()
    if end<segment.length():
        parts.append({"literal":segment.substr(end,segment.length()-end)})
    return true

func _plan(s, rich):
    if s.length()<2 or s.length()>65536:
        return {}
    if _plain(s):
        return {"parts":[{"source":s}],"parsed":s}
    var parts = []
    var stack = []
    var parsed = ""
    var pos = 0
    var segment_start = 0
    while pos<s.length():
        var c = s.substr(pos,1)
        if c!="[" and c!="]" and c!="\n":
            pos+=1
            continue
        var segment = s.substr(segment_start,pos-segment_start)
        if not _piece(parts,segment):
            return {}
        parsed+=segment
        if c=="\n":
            parts.append({"literal":"\n"})
            parsed+="\n"
            pos+=1
        elif c=="[":
            var end = s.find("]",pos+1)
            if end<0 or end-pos>64:
                return {}
            var raw = s.substr(pos,end-pos+1)
            var tag = s.substr(pos+1,end-pos-1)
            if _display_key(tag):
                parts.append({"literal":raw})
                parsed+=raw
                pos=end+1
                segment_start=pos
                if parts.size()>768:
                    return {}
                continue
            if not rich:
                return {}
            if tag.begins_with("/"):
                if stack.empty() or stack[stack.size()-1]!=tag.substr(1,tag.length()-1):
                    return {}
                stack.remove(stack.size()-1)
            else:
                var name = tag
                if color_tag.search(tag)!=null:
                    name="color"
                elif not tag in ["b","i","u","s","center","left","right","fill"]:
                    return {}
                stack.append(name)
                if stack.size()>8:
                    return {}
            parts.append({"literal":raw})
            pos=end+1
        else:
            return {}
        segment_start=pos
        if parts.size()>768:
            return {}
    for style in stack:
        if not style in ["b","i","u","s","color"]:
            return {}
    var tail = s.substr(segment_start,s.length()-segment_start)
    if not _piece(parts,tail):
        return {}
    parsed+=tail
    var sources = 0
    for part in parts:
        if part.has("source"):
            sources+=1
    return {"parts":parts,"parsed":parsed} if sources>0 and sources<=256 else {}

func _classic_rich_plan(n):
    var parsed=n.get_text()
    var raw=n.get_bbcode()
    var use_bbcode=n.is_using_bbcode()
    if not use_bbcode:
        raw=parsed
    elif raw.empty():
        rejected_format+=1
        return {}
    var plan=_plan(raw,use_bbcode)
    if plan.empty() or plan["parsed"]!=parsed:
        rejected_format+=1
        return {}
    return {"source":raw,"parsed":parsed,"rich":use_bbcode,"parts":plan["parts"]}

func _visit_rich(n):
    var id=n.get_instance_id()
    var current_text=n.get_text()
    if rich_owned.has(id):
        var own=rich_owned[id]
        if current_text==own["parsed"] and (not own["rich"] or n.get_bbcode()==own["target"]):
            # Scripts sometimes retain the original character count.
            if own["count"]>0 and n.get_visible_characters()==own["count"] and n.get_total_character_count()>own["count"]:
                n.set_percent_visible(1.0)
            return
        rich_owned.erase(id)
    if n.is_selection_enabled():
        rejected_format+=1
        return
    var plan=_classic_rich_plan(n)
    if plan.empty():
        return
    var target=""
    var parsed_target=""
    var complete=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=str(part["literal"])
        else:
            var source=part["source"]
            if resolved.has(source):
                target+=str(resolved[source])
            elif rejected.has(source):
                target+=source
            else:
                _enqueue(source,true)
                complete=false
    if not complete or target==plan["source"] or _digits(target)!=_digits(plan["source"]):
        return
    # Earlier 3.x RichTextLabel setters do not update percent_visible when
    # given a positive character count. Check the actual native count.
    var count=n.get_total_character_count()
    var visible=n.get_visible_characters()
    if visible>=0 and (visible==0 or count<=0 or visible<count):
        return
    if not n.is_visible_in_tree() or not n.can_translate_messages() or n.get_text()!=plan["parsed"]:
        return
    if plan["rich"] and n.get_bbcode()!=plan["source"]:
        return
    var translated_plan=_plan(target,plan["rich"])
    if translated_plan.empty():
        return
    var scroll=n.get_v_scroll()
    var old_scroll=scroll.value if scroll!=null else 0
    if plan["rich"]:
        n.set_bbcode(target)
    else:
        n.set_text(target)
    n.set_percent_visible(1.0)
    if scroll!=null:
        scroll.value=old_scroll
    if n.get_text()==translated_plan["parsed"]:
        if not rich_owned.has(id) and rich_owned.size()>=MAX_INDEXED_SURFACES:
            rich_owned.erase(rich_owned.keys()[0])
        rich_owned[id]={"parsed":n.get_text(),"target":target,"rich":plan["rich"],"count":count}
        applied+=1

func _consider(s,full,priority,proposed,revealing):
    if s.empty() or str(TranslationServer.translate(s))!=s:
        return
    var plan=_plan(s,false)
    if plan.empty():
        rejected_format+=1
        return
    var target=""
    var complete=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=str(part["literal"])
        else:
            var source=part["source"]
            if resolved.has(source):
                target+=str(resolved[source])
            elif rejected.has(source):
                target+=source
            else:
                complete=false
                _enqueue(source,priority)
    if not full:
        revealing[s]=true
    if complete and target!=s and _digits(target)==_digits(s):
        proposed[s]=target

var scan_proposed={}
var scan_revealing={}

func _track_surface(n):
    if not (n is Label or n is Button or n.is_class("LinkButton") or n.is_class("Tabs") or n.is_class("TabContainer") or n is PopupMenu or n is RichTextLabel or n is ItemList):
        return
    if n==self or is_a_parent_of(n):
        return
    var id=n.get_instance_id()
    if not surface_index.has(id) and surface_index.size()>=MAX_INDEXED_SURFACES:
        index_overflow+=1
        return
    surface_index[id]=weakref(n)

func _untrack_surface(n):
    var id=n.get_instance_id()
    rich_owned.erase(id)
    if surface_index.has(id):
        surface_index.erase(id)
        if index_overflow>0 and index_ready:
            _begin_index()

func _begin_index():
    bootstrap_stack=[{"ref":weakref(get_tree().get_root()),"next":-2}]
    index_ready=false
    indexed_world_nodes=0
    index_overflow=0

func _index_step():
    var budget=1024
    var until=OS.get_ticks_msec()+4
    while budget>0 and not bootstrap_stack.empty() and OS.get_ticks_msec()<until:
        budget-=1
        var i=bootstrap_stack.size()-1
        var frame=bootstrap_stack[i]
        var node=frame["ref"].get_ref()
        if node==null or not node.is_inside_tree() or node==self or is_a_parent_of(node):
            bootstrap_stack.remove(i)
            continue
        if int(frame["next"])==-2:
            indexed_world_nodes+=1
            _track_surface(node)
            frame["next"]=node.get_child_count()-1
        var next=min(int(frame["next"]),node.get_child_count()-1)
        if next<0:
            bootstrap_stack.remove(i)
            continue
        frame["next"]=next-1
        bootstrap_stack[i]=frame
        bootstrap_stack.append({"ref":weakref(node.get_child(next)),"next":-2})
    index_ready=bootstrap_stack.empty()

func _scan():
    var scene=get_tree().get_current_scene()
    var id=scene.get_instance_id() if scene!=null else 0
    if scene_id!=id:
        scene_id=id
        walk.clear()
        cursor=0
        for s in queued:
            discovered.erase(s)
        for s in urgent:
            discovered.erase(s)
        queued.clear()
        urgent.clear()
    if walk.empty() or cursor>=walk.size():
        walk=surface_index.values()
        cursor=0
        scan_proposed.clear()
        scan_revealing.clear()
        scan_completed.clear()
    var budget=96
    var item_budget=128
    while cursor<walk.size() and budget>0:
        var node=walk[cursor].get_ref()
        cursor+=1
        budget-=1
        if node==null or node==self or not node.is_inside_tree():
            continue
        if is_a_parent_of(node):
            continue
        if not node is Control or not node.is_visible_in_tree() or not node.can_translate_messages():
            continue
        if node is RichTextLabel:
            _visit_rich(node)
        elif node is Label:
            var source=node.get_text()
            var own=str(catalog.get_message(source))
            if own.empty() and str(TranslationServer.translate(source))==source:
                if not original_counts.has(source) and original_counts.size()>=16384:
                    original_counts.erase(original_counts.keys()[0])
                original_counts[source]=node.get_total_character_count()
            elif not own.empty() and str(TranslationServer.translate(source))==own and original_counts.has(source):
                var old_count=int(original_counts[source])
                var visible=node.get_visible_characters()
                if old_count>0 and visible>0 and (visible==old_count or visible==source.length()) and node.get_percent_visible()<0.999999 and node.get_total_character_count()>visible:
                    node.set_percent_visible(1.0)
            var full=node.get_visible_characters()<0 or node.get_percent_visible()>=0.999999
            _consider(source,full,node.get_visible_characters()>=0 or source.length()>=45,scan_proposed,scan_revealing)
            if full and scan_proposed.has(source):
                if not scan_completed.has(source):
                    scan_completed[source]=[]
                scan_completed[source].append(weakref(node))
        elif node is OptionButton or node is PopupMenu or node is ItemList:
            var count=min(node.get_item_count(),min(64,item_budget))
            for i in range(count):
                if node.has_method("is_item_separator") and node.call("is_item_separator",i):
                    continue
                _consider(node.get_item_text(i),true,true,scan_proposed,scan_revealing)
            item_budget-=count
        elif node.is_class("Tabs") or node.is_class("TabContainer"):
            var tab_count=min(int(node.call("get_tab_count")),min(64,item_budget))
            for i in range(tab_count):
                _consider(str(node.call("get_tab_title",i)),true,true,scan_proposed,scan_revealing)
            item_budget-=tab_count
        elif node is Button or node.is_class("LinkButton"):
            _consider(node.get_text(),true,true,scan_proposed,scan_revealing)
    if cursor>=walk.size():
        var changed=false
        for source in scan_proposed:
            if scan_revealing.has(source) or str(TranslationServer.translate(source))!=source:
                continue
            if str(catalog.get_message(source)).empty():
                for handle in _value(scan_completed,source,[]):
                    var label=handle.get_ref()
                    if label!=null and label.is_inside_tree() and label.is_visible_in_tree() and label.can_translate_messages() and label.get_text()==source and label.get_visible_characters()>=0 and label.get_percent_visible()>=0.999999:
                        label.set_percent_visible(1.0)
                catalog.add_message(source,scan_proposed[source])
                applied+=1
                changed=true
        if changed:
            get_tree().get_root().propagate_notification(Node.NOTIFICATION_TRANSLATION_CHANGED)

func _process(delta):
    if not index_ready:
        _index_step()
    elapsed+=delta
    if elapsed<0.06:
        return
    elapsed=0.0
    _poll_verifier()
    if worker_pid>0 and session.empty():
        var d=_read_json(side.plus_file("session-"+nonce+".json"),4096)
        if _value(d,"schema","")==SCHEMA and _value(d,"nonce","")==nonce and int(_value(d,"parent",0))==OS.get_process_id():
            var token=_value(d,"token","")
            var port=int(_value(d,"port",0))
            if typeof(token)==TYPE_STRING and token.length()==64 and port>1023 and port<65536:
                session=d
                phase="Traduciendo"
                print("IA_GODOT_CLASSIC_SESSION_READY")
        if session.empty() and OS.get_ticks_msec()-started_at>180000:
            worker_pid=-1
            phase="Motor no disponible"
    if locale!=TranslationServer.get_locale():
        _reset_catalog()
    if not current.empty() and OS.get_ticks_msec()-request_started>90000:
        request.cancel_request()
        discovered.erase(current)
        _reject(current)
        current=""
        failed+=1
        phase="Motor sin respuesta"
    _scan()
    if loading_warm and OS.get_ticks_msec()-request_started>90000:
        request.cancel_request()
        loading_warm=false
        failed+=1
    if not session.empty() and current.empty() and not loading_warm and not warm_requested:
        warm_requested=true
        var f=File.new()
        var prepared=f.file_exists(side.plus_file("prepared-v1.json"))
        if prepared or f.file_exists(side.plus_file("auto-prepare-v5.json")) or f.file_exists(side.plus_file("auto-prepare-v4.json")) or f.file_exists(side.plus_file("auto-prepare-v3.json")) or f.file_exists(side.plus_file("auto-prepare-v2.json")) or f.file_exists(side.plus_file("auto-prepare-v1.json")):
            loading_warm=true
            current_locale=locale
            request_started=OS.get_ticks_msec()
            var route="/prepared" if prepared else "/warm"
            var warm_code=request.request("http://127.0.0.1:"+str(int(session.port))+route,
                PoolStringArray(["Authorization: Bearer "+str(session.token),"Content-Type: application/json"]),true,HTTPClient.METHOD_POST,"{}")
            if warm_code!=OK:
                loading_warm=false
                failed+=1
    if not session.empty() and current.empty() and not loading_warm and (not urgent.empty() or not queued.empty()):
        current=urgent.pop_front() if not urgent.empty() else queued.pop_front()
        if resolved.has(current) or rejected.has(current):
            discovered.erase(current)
            current=""
            _update_hud()
            return
        current_locale=locale
        request_started=OS.get_ticks_msec()
        var code=request.request("http://127.0.0.1:"+str(int(session.port))+"/translate",
            PoolStringArray(["Authorization: Bearer "+str(session.token),"Content-Type: application/json"]),true,HTTPClient.METHOD_POST,to_json({"source":current,"diagnostic":true}))
        if code!=OK:
            failed+=1
            discovered.erase(current)
            _reject(current)
            current=""
    _update_hud()

func _received(result,code,_headers,body):
    if loading_warm:
        loading_warm=false
        if current_locale!=locale:
            return
        if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
            failed+=1
            return
        var snapshot=parse_json(body.get_string_from_utf8())
        var pairs=_value(snapshot,"pairs",{})
        if _value(snapshot,"schema","")!="ia-godot-prepared-cache-v1" or typeof(pairs)!=TYPE_DICTIONARY or pairs.size()>4096:
            failed+=1
            return
        for source in pairs:
            var t=pairs[source]
            if typeof(source)==TYPE_STRING and typeof(t)==TYPE_STRING and _plain(source) and _target_plain(source,t) and source!=t and _digits(source)==_digits(t):
                resolved[source]=t
                prepared_count+=1
        return
    var source=current
    current=""
    discovered.erase(source)
    if source.empty() or current_locale!=locale:
        return
    if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
        failed+=1
        phase="Motor sin respuesta"
        _reject(source)
        print("IA_GODOT_CLASSIC_HTTP_FAILURE ",result," ",code)
        return
    var d=parse_json(body.get_string_from_utf8())
    if typeof(d)!=TYPE_DICTIONARY or _value(d,"source","")!=source or typeof(_value(d,"text",""))!=TYPE_STRING:
        failed+=1
        return
    var target=d.text
    if target!=source and _target_plain(source,target) and _digits(target)==_digits(source):
        if resolved.size()>=16384 and not resolved.has(source):
            resolved.erase(resolved.keys()[0])
        resolved[source]=target
        accepted+=1
    else:
        if _value(d,"reason","")=="filter_input":
            rejected_filter+=1
        else:
            rejected_model+=1
        _reject(source)
    phase="Cola al dia" if queued.empty() and urgent.empty() else "Traduciendo"

func _build_hud():
    var layer=CanvasLayer.new()
    layer.layer=100
    add_child(layer)
    var host=Control.new()
    host.mouse_filter=Control.MOUSE_FILTER_IGNORE
    layer.add_child(host)
    host.set_anchors_and_margins_preset(Control.PRESET_TOP_WIDE)
    host.margin_left=8
    host.margin_right=-8
    host.margin_top=8
    var horizontal=HBoxContainer.new()
    horizontal.mouse_filter=Control.MOUSE_FILTER_IGNORE
    host.add_child(horizontal)
    horizontal.set_anchors_and_margins_preset(Control.PRESET_TOP_WIDE)
    var spacer=Control.new()
    spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    spacer.mouse_filter=Control.MOUSE_FILTER_IGNORE
    horizontal.add_child(spacer)
    var panel=PanelContainer.new()
    panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    var style=StyleBoxFlat.new()
    style.bg_color=Color(0.06,0.10,0.16,0.92)
    style.set_default_margin(MARGIN_LEFT,8)
    style.set_default_margin(MARGIN_RIGHT,8)
    style.set_default_margin(MARGIN_TOP,5)
    style.set_default_margin(MARGIN_BOTTOM,5)
    panel.add_stylebox_override("panel",style)
    horizontal.add_child(panel)
    var column=VBoxContainer.new()
    column.mouse_filter=Control.MOUSE_FILTER_IGNORE
    panel.add_child(column)
    for i in range(5):
        var row=Label.new()
        row.mouse_filter=Control.MOUSE_FILTER_IGNORE
        row.set_message_translation(false)
        column.add_child(row)
        rows.append(row)
    gate_button=Button.new()
    gate_button.text="Jugar ahora (F9)"
    gate_button.focus_mode=Control.FOCUS_NONE
    gate_button.set_message_translation(false)
    column.add_child(gate_button)
    gate_button.connect("pressed",self,"_skip_gate")
    gate_button.hide()
    _update_hud()

func _start_gate():
    var f=File.new()
    if f.file_exists(side.plus_file("startup-nopause-v1.flag")):
        return
    if not (f.file_exists(side.plus_file("auto-prepare-v5.json")) or f.file_exists(side.plus_file("auto-prepare-v4.json")) or f.file_exists(side.plus_file("auto-prepare-v3.json")) or f.file_exists(side.plus_file("auto-prepare-v2.json"))) or f.file_exists(side.plus_file("prepared-v1.json")) or get_tree().is_paused():
        return
    gate_active=true
    get_tree().set_pause(true)

func _release_gate():
    if gate_active:
        gate_active=false
        if get_tree()!=null and get_tree().is_paused():
            get_tree().set_pause(false)
    if gate_button!=null:
        gate_button.hide()

# Manual skip refreshes immediately; automatic release is called inside
# the normal HUD update and must not recursively enter that update.
func _skip_gate():
    _release_gate()
    _update_hud()

func _tick_gate():
    if not gate_active:
        return
    var total=int(_value(auto_progress,"initial_total",0))
    var done=int(_value(auto_progress,"initial_done",0))
    var state=str(_value(auto_progress,"state",""))
    if OS.get_ticks_msec()>=warmup_until or state in ["done","error","stopped"] or (total>0 and done>=total) or phase=="Motor no disponible":
        _release_gate()

func _gate_caption():
    return "Inicio %d/%d | Total %d/%d | %d s" % [int(_value(auto_progress,"initial_done",0)),int(_value(auto_progress,"initial_total",0)),int(_value(auto_progress,"done",0)),int(_value(auto_progress,"total",0)),max(0,int(ceil(float(warmup_until-OS.get_ticks_msec())/1000.0)))]

func _preparation_notice():
    var now=OS.get_ticks_msec()
    if now>=next_progress_read and not nonce.empty():
        next_progress_read=now+250
        var p=_read_json(side.plus_file("auto-progress-v1.json"),4096)
        if _value(p,"schema","")=="ia-godot-auto-progress-v1" and _value(p,"nonce","")==nonce:
            auto_progress=p
    var done=int(_value(auto_progress,"done",0))
    var total=int(_value(auto_progress,"total",0))
    if total>0 and done>=0 and done<=total and _value(auto_progress,"state","")=="working":
        return "Preparando IA: %d/%d | Puedes jugar | F10" % [done,total]
    if checking or (worker_pid>0 and session.empty()):
        return "Preparando IA | Puedes jugar | F10"
    return ""

func _update_hud():
    if rows.empty():
        return
    var notice=_preparation_notice()
    _tick_gate()
    if gate_button!=null:
        gate_button.visible=gate_active
    rows[0].text="IA Traductora - Godot clasico Fix4.7" if expanded else (notice if OS.get_ticks_msec()<warmup_until and not notice.empty() else "IA Traductora | F10")
    if gate_active:
        rows[0].text=_gate_caption()+" | F10"
    rows[1].text=notice if not notice.empty() else phase
    if gate_active:
        rows[1].text="Preparando textos iniciales"
    rows[2].text="Vistos: %d | Listos: %d | Previos: %d" % [observed_count,accepted,prepared_count]
    rows[3].text="Pendientes: %d | Fallos: %d | Rech.: %d" % [queued.size()+urgent.size()+int(not current.empty()),failed,rejected_count]
    rows[4].text="Catalogo: %d | UI: %d | Limite: %d\nFiltro: %d | Calidad: %d | Formato: %d | F10" % [applied,surface_index.size(),index_overflow,rejected_filter,rejected_model,rejected_format]
    for i in range(1,rows.size()):
        rows[i].visible=expanded

func _input(event):
    if gate_active and event is InputEventKey and event.pressed and not event.echo and event.scancode==KEY_F9:
        _skip_gate()
        get_tree().set_input_as_handled()
        return
    if event is InputEventKey and event.pressed and not event.echo and event.scancode==KEY_F10:
        expanded=not expanded
        _update_hud()
        get_tree().set_input_as_handled()

func _exit_tree():
    _release_gate()
    if get_tree()!=null:
        if get_tree().is_connected("node_added",self,"_track_surface"):
            get_tree().disconnect("node_added",self,"_track_surface")
        if get_tree().is_connected("node_removed",self,"_untrack_surface"):
            get_tree().disconnect("node_removed",self,"_untrack_surface")
    if checking:
        verifier.wait_to_finish()
    if catalog!=null:
        TranslationServer.remove_translation(catalog)
