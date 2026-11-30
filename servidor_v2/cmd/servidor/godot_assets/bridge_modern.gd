extends Node
# Godot 4.0–4.7 dynamic presentation and preparation profile. Original node text stays untouched.
const SCHEMA = "ia-servidor-godot-r1"
const MENU_CAPTIONS = ["START","PLAY","CONTINUE","LOAD","SAVE","OPTIONS","SETTINGS","EXIT","QUIT","BACK","RESUME","GALLERY","CREDITS","HELP","MENU","LANGUAGE","CONTROLS","AUDIO","VIDEO","PAUSE","RETURN","NEXT","PREVIOUS","GAMEPLAY","VIDEOS","TUTORIAL","HISTORY","INVENTORY","STATUS","ABOUT","NEWS","UPDATES","GUIDE","RETRY","CONFIRM","CANCEL","YES","NO","SOUND","MUSIC","DISPLAY","GRAPHICS","SURVIVOR","BUILDER","LEADER","FARMER","REST","CLOSE","BUILDING","TASKS","QUESTS","SKILLS","ABILITIES","EQUIPMENT","MAP","JOURNAL","CHARACTERS","SHOP","BUY","SELL","TALK","ATTACK","DEFEND","CRAFT","TRAIN","SELECT","ACCEPT","DECLINE","DIFFICULTY","NEW","NORMAL","EASY","HARD"]
const MAX_PENDING = 512
const MAX_INDEXED_SURFACES = 100000
const MAX_READY = 16384
const MAX_REJECTED = 8192
var side := ""
var root_dir := ""
var nonce := ""
var worker_pid := -1
var verifier: Thread
var checking := false
var session: Dictionary = {}
var req: HTTPRequest
var locale := ""
var catalog: Translation
var pending: Array[String] = []
var urgent: Array[String] = []
var rejected_sources: Dictionary = {}
var observed_count := 0
var rejected_count := 0
var prepared_count := 0
var loading_prepared := false
var prepared_requested := false
var proposed: Dictionary = {}
var revealing: Dictionary = {}
var completed_labels: Dictionary = {}
var rtext_owned: Dictionary = {}
var arrow_owned: Dictionary = {}
var legacy_label_ratio := false
var legacy_rich_refresh := false
var legacy_rich_owned: Dictionary = {}
var display_domains: Dictionary = {}
var warmup_until := 0
var gate_active := false
var gate_button: Button
var auto_progress: Dictionary = {}
var next_progress_read := 0
var omitted: Dictionary = {"auto":0,"format":0,"reveal":0,"limit":0}
var last_omitted: Dictionary = omitted.duplicate()
var color_tag := RegEx.new()
var seen: Dictionary = {}
var cache_ready: Dictionary = {}
var current := ""
var current_locale := ""
var failed := 0
var accepted := 0
var applied := 0
var phase := "Verificando"
var elapsed := 0.0
var expanded := false
var rows: Array[Label] = []
var walk: Array[WeakRef] = []
var surface_index: Dictionary = {}
var index_overflow := 0
var indexed_world_nodes := 0
var bootstrap_stack: Array = []
var index_ready := false
var rejected_filter := 0
var rejected_model := 0
var cursor := 0
var scene_id := 0
var letters := RegEx.new()
var keys := RegEx.new()
var digits := RegEx.new()

func _ready():
    process_mode = Node.PROCESS_MODE_ALWAYS
    var version = Engine.get_version_info()
    if version.major != 4 or version.minor < 0 or version.minor > 7:
        set_process(false)
        set_process_input(false)
        return
    legacy_label_ratio = version.minor < 5
    legacy_rich_refresh = version.minor == 0
    # Export templates can have an empty res:// filesystem root. Resolve
    # the sidecar from the real executable, not the inherited working directory.
    root_dir = ProjectSettings.globalize_path("res://").trim_suffix("/")
    var exported = OS.has_feature("template")
    if exported or not root_dir.is_absolute_path():
        root_dir = OS.get_executable_path().get_base_dir()
    side = root_dir.path_join("IA Traductora Godot")
    if exported and not _owns_export(_json(side.path_join("owner-v1.json"),1048576)):
        set_process(false)
        set_process_input(false)
        return
    letters.compile("[A-Za-z\\p{Han}\\p{Hiragana}\\p{Katakana}]")
    keys.compile("^[A-Z0-9_]+$|^[A-Za-z_][A-Za-z0-9_]*[.][A-Za-z_][A-Za-z0-9_.]*$|^(res|user|https?):")
    digits.compile("\\d+(?:[.,]\\d+)*")
    color_tag.compile("^color=(#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?|black|white|red|green|blue|yellow|orange|purple|pink|cyan|magenta|gray|grey|brown|lime|navy|teal|aqua|gold|silver|violet|coral)$")
    warmup_until=Time.get_ticks_msec()+25000
    _hud()
    _start_gate()
    set_process_input(true)
    req = HTTPRequest.new()
    req.use_threads = true
    req.timeout = 90
    req.max_redirects = 0
    req.body_size_limit = 2097152
    add_child(req)
    req.request_completed.connect(_response)
    _catalog()
    # Register controls as the game creates them, not every map object.
    # The bounded initial traversal handles pre-existing autoloads.
    get_tree().node_added.connect(_track_surface)
    get_tree().node_removed.connect(_untrack_surface)
    _begin_index()
    verifier = Thread.new()
    checking = verifier.start(_verify) == OK
    if not checking:
        phase = "Motor no verificado"

func _json(path: String, cap: int) -> Dictionary:
    var f = FileAccess.open(path,FileAccess.READ)
    if f == null or f.get_length() > cap:
        return {}
    var value = JSON.parse_string(f.get_as_text())
    return value if value is Dictionary else {}

func _owns_export(owner: Dictionary) -> bool:
    var target = owner.get("target",{})
    if owner.get("schema","") != SCHEMA or not target is Dictionary:
        return false
    return target.get("kind","") in ["external-pck","embedded-pck"] and String(target.get("launcher","")).to_lower()==OS.get_executable_path().get_file().to_lower()

func _verify() -> bool:
    var owner = _json(side.path_join("owner-v1.json"),1048576)
    if OS.has_feature("template") and not _owns_export(owner):
        return false
    if owner.get("schema","") != SCHEMA or not owner.get("engine_sha256",{}) is Dictionary:
        return false
    if FileAccess.get_sha256(root_dir.path_join("ia_godot_bridge/bridge.gd")) != owner.get("bridge_sha256",""):
        return false
    if FileAccess.get_sha256(root_dir.path_join("override.cfg")) != owner.get("override_sha256",""):
        return false
    var expected = owner.engine_sha256.get("IATraductora.exe","")
    return expected is String and expected.length()==64 and FileAccess.get_sha256(side.path_join("engine/IATraductora.exe"))==expected

func _catalog():
    _release_display_domains()
    if catalog != null:
        TranslationServer.remove_translation(catalog)
    locale = TranslationServer.get_locale()
    catalog = Translation.new()
    catalog.locale = locale
    TranslationServer.add_translation(catalog)
    seen.clear()
    pending.clear()
    urgent.clear()
    rejected_sources.clear()
    cache_ready.clear()
    proposed.clear()
    revealing.clear()
    completed_labels.clear()
    observed_count = 0
    prepared_count = 0
    rejected_count = 0
    rejected_filter = 0
    rejected_model = 0
    prepared_requested = false
    walk.clear()
    scene_id = 0

func _process(delta):
    if not index_ready:
        _index_step()
    elapsed += delta
    if elapsed < 0.04:
        return
    elapsed = 0.0
    if checking and not verifier.is_alive():
        checking = false
        if verifier.wait_to_finish():
            nonce = Crypto.new().generate_random_bytes(16).hex_encode()
            if nonce.length()==32:
                worker_pid = OS.create_process(side.path_join("engine/IATraductora.exe"),PackedStringArray(["--godot-root",root_dir,"--godot-session",nonce,"--parent-pid",str(OS.get_process_id()),"--diagnostic-file",side.path_join("worker-startup.json")]),false)
        phase = "Conectando" if worker_pid>0 else "Motor no disponible"
    if worker_pid>0 and session.is_empty():
        var d = _json(side.path_join("session-"+nonce+".json"),4096)
        if d.get("schema","")==SCHEMA and d.get("nonce","")==nonce and int(d.get("parent",0))==OS.get_process_id():
            var port = int(d.get("port",0))
            var token = d.get("token","")
            if token is String and token.length()==64 and port>1023 and port<65536:
                session = d
                phase = "Traduciendo"
        if not OS.is_process_running(worker_pid) and session.is_empty():
            phase = "Motor no disponible"
            worker_pid = -1
    if locale!=TranslationServer.get_locale():
        _catalog()
    _scan()
    if not session.is_empty() and current.is_empty() and not loading_prepared:
        if not prepared_requested:
            prepared_requested = true
            # The worker supplies the validated SQLite snapshot only through
            # the existing authenticated loopback session. No global catalogue
            # entry is installed until a native surface is actually observed.
            var prepared = FileAccess.file_exists(side.path_join("prepared-v1.json"))
            if prepared or (FileAccess.file_exists(side.path_join("auto-prepare-v5.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v4.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v3.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v2.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v1.json"))):
                loading_prepared = true
                current_locale = locale
                var error = _request("/prepared" if prepared else "/warm",{})
                if error!=OK:
                    loading_prepared = false
                    failed+=1
        if not loading_prepared:
            _next_request()
    _show()

func _request(route: String, payload: Dictionary) -> int:
    return req.request("http://127.0.0.1:"+str(int(session.port))+route,PackedStringArray(["Authorization: Bearer "+str(session.token),"Content-Type: application/json"]),HTTPClient.METHOD_POST,JSON.stringify(payload))

func _next_request():
    var s := ""
    while not urgent.is_empty() or not pending.is_empty():
        s = urgent.pop_front() if not urgent.is_empty() else pending.pop_front()
        if not cache_ready.has(s) and not rejected_sources.has(s):
            break
        seen.erase(s)
        s = ""
    if s.is_empty():
        phase = "Cola al dia"
        return
    current = s
    current_locale = locale
    phase = "Traduciendo"
    if _request("/translate",{"source":current,"diagnostic":true})!=OK:
        failed+=1
        seen.erase(current)
        _reject(current)
        current = ""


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

func _plain(s: String) -> bool:
    if s.length()<2 or s.length()>4096 or letters.search(s)==null or (keys.search(s.strip_edges())!=null and not s.strip_edges() in MENU_CAPTIONS):
        return false
    for c in ["[","]","{","}","\\","\n","\r","\t","<",">","="]:
        if s.contains(c):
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

func _numbers(s: String) -> Array:
    var out: Array = []
    for m in digits.search_all(s):
        out.append(m.get_string())
    return out

func _auto(n: Node) -> bool:
    # Godot 4.0-4.2 expose Control.auto_translate, later Godot exposes
    # inherited Node.auto_translate_mode. Use the engine's own predicate.
    if n.has_method("can_auto_translate"):
        return bool(n.call("can_auto_translate"))
    if n.has_method("get_auto_translate_mode"):
        var parent = n
        while parent!=null:
            var mode = int(parent.call("get_auto_translate_mode"))
            if mode==2:
                return false
            if mode==1:
                return true
            parent=parent.get_parent()
        return true
    if n.has_method("is_auto_translating"):
        return bool(n.call("is_auto_translating"))
    if n.has_method("can_translate_messages"):
        return bool(n.call("can_translate_messages"))
    return false

func _own_label(n: Label):
    if n.has_method("set_auto_translate"):
        n.call("set_auto_translate",false)
    elif n.has_method("set_auto_translate_mode"):
        n.call("set_auto_translate_mode",2)
    elif n.has_method("set_message_translation"):
        n.call("set_message_translation",false)

# Split only explicit line breaks and a small, balanced, presentation-only
# BBCode subset. Unknown tags, placeholders, paths, links, images and custom
# effects stay untouched. Every translated span is independently validated
# by the same OPUS service and the original numeric/placeholder guards.
func _piece(parts: Array, segment: String) -> bool:
    if segment.is_empty():
        return true
    if segment.contains("\r") or segment.contains("\t"):
        return false
    var core = segment.strip_edges()
    if core.is_empty():
        parts.append({"literal":segment})
        return true
    if not _plain(core):
        if letters.search(core)==null:
            for c in ["[","]","{","}","%","\\","<",">","/","="]:
                if core.contains(c):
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
        parts.append({"literal":segment.substr(end)})
    return true

func _plan(s: String, rich: bool) -> Dictionary:
    if s.length()<2 or s.length()>65536:
        return {}
    if _plain(s):
        return {"parts":[{"source":s}],"parsed":s}
    var parts: Array = []
    var stack: Array[String] = []
    var parsed := ""
    var pos := 0
    var from := 0
    while pos<s.length():
        var c = s.substr(pos,1)
        if c!="[" and c!="]" and c!="\n":
            pos+=1
            continue
        var segment = s.substr(from,pos-from)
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
                from=pos
                if parts.size()>768:
                    return {}
                continue
            if not rich:
                return {}
            if tag.begins_with("/"):
                if stack.is_empty() or stack.back()!=tag.substr(1):
                    return {}
                stack.pop_back()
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
        from=pos
        if parts.size()>768:
            return {}
    # Simple native styles may remain open until the end of the message.
    # The caller still requires exact native parsed-text agreement.
    for style in stack:
        if not style in ["b","i","u","s","color"]:
            return {}
    var tail = s.substr(from)
    if not _piece(parts,tail):
        return {}
    parsed+=tail
    var sources := 0
    for part in parts:
        if part.has("source"):
            sources+=1
    return {"parts":parts,"parsed":parsed} if sources>0 and sources<=256 else {}

func _reject(s: String):
    if rejected_sources.size()>=MAX_REJECTED:
        rejected_sources.erase(rejected_sources.keys()[0])
    rejected_sources[s]=true

func _remember(s: String, t: String):
    if not cache_ready.has(s) and cache_ready.size()>=MAX_READY:
        cache_ready.erase(cache_ready.keys()[0])
    cache_ready[s]=t

func _enqueue(s: String, priority: bool):
    if cache_ready.has(s) or rejected_sources.has(s) or s==current:
        return
    if seen.has(s):
        if priority and seen[s]==false:
            var at = pending.find(s)
            if at>=0:
                pending.remove_at(at)
                urgent.append(s)
                seen[s]=true
        return
    if pending.size()+urgent.size()>=MAX_PENDING:
        if priority and not pending.is_empty():
            seen.erase(pending.pop_back())
        else:
            omitted["limit"]+=1
            return
    seen[s]=priority
    observed_count+=1
    if priority:
        urgent.append(s)
    else:
        pending.append(s)

func _consider(s: String, rich: bool, full: bool, priority: bool, parsed = null):
    if s.is_empty() or String(TranslationServer.translate(s))!=s:
        return
    var plan = _plan(s,rich)
    if plan.is_empty() or (parsed!=null and parsed!=plan["parsed"]):
        omitted["format"]+=1
        return
    var complete := true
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
                _enqueue(source,priority)
    if not full:
        # Prepare the complete source while the game reveals it, but do
        # not publish a catalogue entry until the native reveal completes.
        # Never advance a partial reveal or write animation scripts.
        revealing[s]=true
        omitted["reveal"]+=1
    if complete and target!=s and _numbers(target)==_numbers(s):
        proposed[s]=target

func _is_full(n) -> bool:
    return n.visible_characters<0 or n.visible_ratio>=0.999999

func _canonicalize_completed_label(n: Label, source: String):
    # Official Godot 4.0-4.4 Label.set_visible_characters(-1) stores
    # a negative visible_ratio. Its own set_text / translation notification
    # subsequently multiplies the new length by this negative ratio and
    # can truncate to zero, hiding the next fully-revealed line. 4.5 fixed
    # the native sentinel calculation. Canonicalize ONLY a still-current,
    # explicitly fully revealed (-1) eligible Label that is receiving our
    # own catalogue translation. 1.0 and -1 are the same native full state.
    # Never infer a completed reveal from a zero count or change a partial
    # positive count, hidden/disabled control, RichTextLabel or game script.
    if legacy_label_ratio and is_instance_valid(n) and n.is_inside_tree() and n.is_visible_in_tree() and _auto(n) and n.text==source and n.visible_characters==-1 and n.visible_ratio<0.0:
        n.visible_ratio=1.0

func _prepare_completed_labels(source: String):
    for handle in completed_labels.get(source,[]):
        var node = handle.get_ref()
        if not is_instance_valid(node) or not node.is_inside_tree() or not node.is_visible_in_tree() or not _auto(node) or node.text!=source or not _is_full(node):
            continue
        # A positive native character count at the original full boundary
        # must not cap a longer translated string after the notification.
        if node.visible_characters>=0:
            node.visible_characters=-1
        if node is Label:
            _canonicalize_completed_label(node,source)

func _track_completed(n, source: String):
    if _is_full(n) and proposed.has(source):
        if not completed_labels.has(source):
            completed_labels[source]=[]
        completed_labels[source].append(weakref(n))

# Godot 4.0 RichTextLabel::set_text parses the literal string and
# NOTIFICATION_TRANSLATION_CHANGED only invalidates shaping caches.
# From 4.1 onward the native notification applies the translation itself.
# For 4.0, rebuild ONLY a matching, fully revealed native presentation
# using its existing property source and our verified catalogue entry.
# parse_bbcode/add_text change the displayed stack, not the text property.
func _legacy_rich_render(n: RichTextLabel, value: String):
    var scroll=n.get_v_scroll_bar()
    var old_scroll=scroll.value if scroll!=null else 0.0
    if n.bbcode_enabled:
        n.parse_bbcode(value)
    else:
        n.clear()
        n.add_text(value)
    n.visible_characters=-1
    if scroll!=null:
        scroll.value=old_scroll
    n.queue_redraw()

func _refresh_legacy_rich(n: RichTextLabel):
    if not legacy_rich_refresh or n.threaded or n.is_selection_enabled() or not _is_full(n):
        return
    var source: String=n.text
    var rich: bool=n.bbcode_enabled
    var original=_plan(source,rich)
    if original.is_empty():
        return
    var parsed=n.get_parsed_text()
    var id=n.get_instance_id()
    var own=String(catalog.get_message(source))
    var native=String(TranslationServer.translate(source))
    if legacy_rich_owned.has(id):
        var previous=legacy_rich_owned[id]
        if source!=previous["source"] or rich!=previous["rich"] or parsed!=previous["parsed"]:
            legacy_rich_owned.erase(id)
        elif own==previous["target"] and native==own:
            return
        else:
            # A locale/catalogue change invalidated an owned presentation.
            # Restore only if the game has not changed its source or stack.
            _legacy_rich_render(n,source)
            legacy_rich_owned.erase(id)
            parsed=n.get_parsed_text()
    if own.is_empty() or own==source or native!=own or parsed!=String(original["parsed"]):
        return
    var translated=_plan(own,rich)
    if translated.is_empty() or _numbers(own)!=_numbers(source):
        return
    if not n.is_inside_tree() or not n.is_visible_in_tree() or not _auto(n) or n.text!=source or n.get_parsed_text()!=parsed or not _is_full(n):
        return
    _legacy_rich_render(n,own)
    if n.text==source and n.get_parsed_text()==String(translated["parsed"]):
        legacy_rich_owned[id]={"source":source,"target":own,"parsed":String(translated["parsed"]),"rich":rich}
    else:
        # Unexpected native rendering: do not keep an unverified rewrite.
        _legacy_rich_render(n,source)

func _finish_owned_reveal(n, source: String, rich: bool):
    var own = String(catalog.get_message(source))
    if own.is_empty() or String(TranslationServer.translate(source))!=own:
        return
    # Some dialogue scripts keep assigning the ORIGINAL character count
    # even when the native translated layout is longer. Repair only that
    # exact completed boundary, not 0, partial reveals or intentional skips.
    var original_count=source.length()
    if rich:
        var plan=_plan(source,n.bbcode_enabled)
        var target_plan=_plan(own,n.bbcode_enabled)
        if plan.is_empty() or target_plan.is_empty() or n.get_parsed_text()!=target_plan["parsed"]:
            return
        original_count=String(plan["parsed"]).length()
    if original_count>0 and n.visible_characters==original_count and n.visible_ratio<0.999999 and n.get_total_character_count()>original_count:
        n.visible_ratio=1.0
    if n is Label:
        _canonicalize_completed_label(n,source)

func _items(n, budget: int) -> int:
    if not _auto(n):
        omitted["auto"]+=1
        return budget
    var count = mini(n.get_item_count(),mini(64,budget))
    if n.get_item_count()>count:
        omitted["limit"]+=n.get_item_count()-count
    for i in range(count):
        if n.has_method("is_item_separator") and n.call("is_item_separator",i):
            continue
        if n.has_method("get_item_auto_translate_mode") and int(n.call("get_item_auto_translate_mode",i))==2:
            omitted["auto"]+=1
            continue
        _consider(String(n.get_item_text(i)),false,true,true)
    return budget-count

# Narrow, verified presentation contract for the custom RText control.
# Do not write arbitrary scripted properties or editable controls.
func _is_rtext(n: Node) -> bool:
    if not n is Control:
        return false
    var script = n.get_script()
    if script==null or not script.resource_path in ["res://scripts/ui/rtext.gd","res://scripts/ui/rtext.gdc"]:
        return false
    if script.has_method("get_global_name"):
        var class_id=String(script.call("get_global_name"))
        if not class_id.is_empty() and class_id!="RText":
            return false
    return n.has_method("set_text") and n.has_method("set_visible_chars") and n.has_method("char_total")

func _visit_rtext(n: Control):
    if not n.is_visible_in_tree() or not _auto(n) or n.mouse_filter!=Control.MOUSE_FILTER_IGNORE:
        return
    var source=n.get("text")
    var visible=n.get("visible_chars")
    if not source is String or not visible is int or source.is_empty():
        return
    var count=n.call("char_total")
    if not count is int or count<=0:
        return
    var id=n.get_instance_id()
    if rtext_owned.has(id):
        var own=rtext_owned[id]
        if source==own["target"]:
            # Restore a completed original-length counter, never a partial one.
            if visible>0 and visible==own["count"] and count>visible:
                n.call("set_visible_chars",-1)
            return
        rtext_owned.erase(id)
    var native=String(TranslationServer.translate(source))
    if native!=source and String(catalog.get_message(source))!=native:
        return
    # The custom renderer's bracket language can differ from native BBCode.
    # Only literal key legends, line breaks and otherwise plain text here.
    var plan=_plan(source,false)
    if plan.is_empty():
        omitted["format"]+=1
        return
    var target: String=""
    var ready=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=String(part["literal"])
        else:
            var key: String=part["source"]
            if cache_ready.has(key):
                target+=String(cache_ready[key])
            elif rejected_sources.has(key):
                target+=key
            else:
                _enqueue(key,true)
                ready=false
    if not ready or target==source or _numbers(target)!=_numbers(source):
        return
    if visible>=0 and (visible==0 or visible<count):
        return
    if not n.is_inside_tree() or not n.is_visible_in_tree() or n.get("text")!=source:
        return
    n.call("set_text",target)
    if n.get("text")==target:
        n.call("set_visible_chars",-1)
        rtext_owned[id]={"target":target,"count":count}
        applied+=1

# A documented presentation-only contract: a conversation canvas assigns
# a RichTextLabel source, appends two NBSPs and an animated next-arrow image.
# Do not reconstruct arbitrary manually pushed stacks, images or scripts.
func _conversation_arrow_contract(n: RichTextLabel) -> Dictionary:
    if not n.has_method("update_image") or n.threaded or n.is_selection_enabled():
        return {}
    var parent=n.get_parent()
    for depth in range(8):
        if parent==null:
            break
        var script=parent.get_script()
        if script!=null and script.resource_path in ["res://2_CutsceneSystem/DialogueCanvas.gd","res://2_CutsceneSystem/DialogueCanvas.gdc"]:
            var label_exists=false
            for prop in parent.get_property_list():
                if prop["name"]=="dialogue_label":
                    label_exists=true
                    break
            if not label_exists or parent.get("dialogue_label")!=n or not script.has_method("get_script_constant_map"):
                return {}
            var constants=script.call("get_script_constant_map")
            if not constants is Dictionary:
                return {}
            var arrow=constants.get("NEXT_ARROW")
            var width=constants.get("MAX_WIDTH",0)
            if not arrow is Texture2D or not (width is float or width is int) or width<100 or width>2000:
                return {}
            return {"arrow":arrow,"width":float(width)}
        parent=parent.get_parent()
    return {}

func _visit_conversation_arrow(n: RichTextLabel) -> bool:
    var contract=_conversation_arrow_contract(n)
    if contract.is_empty():
        return false
    var id=n.get_instance_id()
    var source=n.text
    var suffix="\u00a0\u00a0 "
    var parsed=n.get_parsed_text()
    if arrow_owned.has(id):
        var own=arrow_owned[id]
        if source==own["target"] and parsed==own["parsed"]:
            return true
        arrow_owned.erase(id)
    # A native Label may already have published this exact source.
    # RichTextLabel.set_text translates the rendered stack but preserves
    # its original text property. Do not rebuild a correct native stack
    # merely because the source property still contains English.
    var native=String(TranslationServer.translate(source))
    if native!=source:
        var native_plan=_plan(native,n.bbcode_enabled)
        if not native_plan.is_empty() and parsed==String(native_plan["parsed"])+suffix:
            return true
        # Respect the game's own translations, even if the current
        # externally appended stack cannot be reconciled with them.
        if String(catalog.get_message(source))!=native:
            return true
    var plan=_plan(source,n.bbcode_enabled)
    if plan.is_empty() or parsed!=String(plan["parsed"])+suffix:
        # An unrecognized stack is never overwritten.
        return false
    var target=""
    var complete=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=String(part["literal"])
        else:
            var key=String(part["source"])
            if cache_ready.has(key):
                target+=String(cache_ready[key])
            elif rejected_sources.has(key):
                target+=key
            else:
                _enqueue(key,true)
                complete=false
    # Preload during animation; retain the exact source and its original
    # tween until the game itself sets the full-reveal sentinel.
    if not complete or target==source or _numbers(source)!=_numbers(target) or n.visible_characters>=0:
        return true
    var target_plan=_plan(target,n.bbcode_enabled)
    if target_plan.is_empty() or String(TranslationServer.translate(target))!=target or n.text!=source or n.get_parsed_text()!=parsed:
        return true
    n.text=""
    n.text=target
    n.append_text("\u00a0\u00a0")
    # The original game updates this same image key every frame.
    # The call is dynamic because earlier Godot 4.0/4.1 have no keyed API.
    n.call("add_image",contract["arrow"],0,0,Color.WHITE,INLINE_ALIGNMENT_CENTER,Rect2(),"next_arrow")
    n.autowrap_mode=TextServer.AUTOWRAP_OFF
    n.custom_minimum_size.x=0
    if n.get_content_width()>contract["width"]:
        n.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
        n.custom_minimum_size.x=contract["width"]
    n.visible_characters=-1
    arrow_owned[id]={"target":target,"parsed":String(target_plan["parsed"])+suffix}
    applied+=1
    return true

# A native English/Japanese catalogue can resolve a key into visible prose.
# Only an eligible, visible, scriptless native leaf receives a private
# presentation domain. Original catalogues, locale and keys remain untouched.
func _domain_available() -> bool:
    return TranslationServer.has_method("get_or_add_domain") and TranslationServer.has_method("remove_domain") and TranslationServer.has_method("has_domain")

# Godot 4.4 introduced translation domains, but the enabled flag
# arrived in 4.5. In 4.4 domains are intrinsically enabled.
# Do not call a missing method, and keep opt-outs in later versions.
func _domain_usable(domain) -> bool:
    if domain==null:
        return false
    if domain.has_method("is_enabled") and not bool(domain.call("is_enabled")):
        return false
    if domain.has_method("is_pseudolocalization_enabled") and bool(domain.call("is_pseudolocalization_enabled")):
        return false
    return true

func _domain_language(domain) -> String:
    var language=locale
    if domain.has_method("get_locale_override"):
        var custom=String(domain.call("get_locale_override"))
        if not custom.is_empty():
            language=custom
    return language.replace("-","_").split("_")[0].to_lower()

func _release_display_domain(n):
    var id=n.get_instance_id()
    if not display_domains.has(id):
        return
    var own=display_domains[id]
    display_domains.erase(id)
    if String(n.call("get_translation_domain"))==own["name"]:
        var parent=n.get_parent()
        if own["inherit"] and parent!=null and String(parent.call("get_translation_domain"))==own["original"]:
            n.call("set_translation_domain_inherited")
        else:
            n.call("set_translation_domain",own["original"])
        if n.is_inside_tree():
            n.notification(Node.NOTIFICATION_TRANSLATION_CHANGED)
    TranslationServer.call("remove_domain",own["name"])

func _release_display_domains():
    for id in display_domains.keys():
        var own=display_domains[id]
        var n=own["ref"].get_ref()
        if is_instance_valid(n):
            _release_display_domain(n)
        else:
            display_domains.erase(id)
            TranslationServer.call("remove_domain",own["name"])

func _visit_native_domain(n: Control) -> bool:
    if not _domain_available() or not n.has_method("get_translation_domain") or not n.has_method("set_translation_domain_inherited"):
        return false
    var id=n.get_instance_id()
    var cls=n.get_class()
    var eligible_surface=cls in ["Label","Button","CheckBox","CheckButton","LinkButton","RichTextLabel"] and n.get_script()==null and n.get_child_count()==0 and n.tooltip_text.is_empty() and _auto(n)
    if display_domains.has(id):
        var own=display_domains[id]
        if eligible_surface and String(n.call("get_translation_domain"))==own["name"] and n.get("text")==own["source"] and TranslationServer.call("has_domain",own["original"]):
            var original=TranslationServer.call("get_or_add_domain",own["original"])
            if _domain_usable(original) and _domain_language(original)==own["language"] and String(original.call("translate",own["source"]))==own["visible"]:
                return true
        _release_display_domain(n)
    if not eligible_surface:
        return false
    var source=n.get("text")
    if not source is String or source.is_empty():
        return false
    var original_name=String(n.call("get_translation_domain"))
    var original=TranslationServer.call("get_or_add_domain",original_name)
    if not _domain_usable(original):
        return false
    var language=_domain_language(original)
    if not language in ["en","ja"]:
        return false
    var visible=String(n.tr(source))
    if original_name.is_empty() and (visible==source or String(catalog.get_message(source))==visible):
        return false
    if not _plain(visible):
        return false
    if n is RichTextLabel:
        if n.threaded or n.is_selection_enabled() or n.get_parsed_text()!=visible:
            return false
    if not cache_ready.has(visible):
        _enqueue(visible,true)
        return true
    if (n is Label or n is RichTextLabel) and not _is_full(n):
        return true
    var target=String(cache_ready[visible])
    if not _target_plain(visible,target) or _numbers(target)!=_numbers(visible) or target==visible:
        return true
    if display_domains.size()>=4096:
        omitted["limit"]+=1
        return true
    var name="ia.godot.display."+str(get_instance_id())+"."+str(id)
    if TranslationServer.call("has_domain",name):
        return true
    var domain=TranslationServer.call("get_or_add_domain",name)
    var display=Translation.new()
    display.locale=locale
    display.add_message(source,target)
    domain.call("add_translation",display)
    var parent=n.get_parent()
    display_domains[id]={"name":name,"original":original_name,"source":source,"visible":visible,"language":language,"ref":weakref(n),"inherit":parent!=null and String(parent.call("get_translation_domain"))==original_name}
    if n is Label or n is RichTextLabel:
        n.visible_characters=-1
        if n is Label:
            _canonicalize_completed_label(n,source)
    n.call("set_translation_domain",name)
    n.notification(Node.NOTIFICATION_TRANSLATION_CHANGED)
    if String(n.tr(source))!=target or n.get("text")!=source:
        _release_display_domain(n)
        return true
    applied+=1
    return true

func _visit(n: Node, item_budget: int) -> int:
    if n is PopupMenu:
        if n.visible:
            return _items(n,item_budget)
        return item_budget
    if not n is Control or not n.is_visible_in_tree():
        return item_budget
    if _is_rtext(n):
        _visit_rtext(n)
        return item_budget
    if not (n is Label or n is Button or n is LinkButton or n is RichTextLabel or n is ItemList or n.is_class("TabBar") or n.is_class("TabContainer")):
        return item_budget
    if _visit_native_domain(n):
        return item_budget
    if not _auto(n):
        omitted["auto"]+=1
        return item_budget
    if n is OptionButton or n is ItemList:
        return _items(n,item_budget)
    if n.is_class("TabBar") or n.is_class("TabContainer"):
        var tab_count=mini(int(n.call("get_tab_count")),mini(64,item_budget))
        for i in range(tab_count):
            _consider(String(n.call("get_tab_title",i)),false,true,true)
        return item_budget-tab_count
    if n is RichTextLabel:
        if _visit_conversation_arrow(n):
            return item_budget
        # The native translation notification cannot safely reconstruct
        # externally pushed BBCode stacks or concurrently threaded content.
        if n.threaded:
            omitted["format"]+=1
        else:
            if legacy_rich_refresh and n.is_selection_enabled():
                omitted["format"]+=1
                return item_budget
            _refresh_legacy_rich(n)
            _finish_owned_reveal(n,n.text,true)
            _consider(n.text,n.bbcode_enabled,_is_full(n),true,n.get_parsed_text())
            _track_completed(n,n.text)
    elif n is Label:
        var source: String = n.text
        _finish_owned_reveal(n,source,false)
        _consider(source,false,_is_full(n),n.visible_characters>=0 or source.length()>=45)
        _track_completed(n,source)
    elif n is Button or n is LinkButton:
        _consider(n.text,false,true,true)
        if n is MenuButton:
            var popup = n.get_popup()
            if popup!=null and popup.visible:
                item_budget=_items(popup,item_budget)
    return item_budget

# Index only native text surfaces. node_added/node_removed are O(1)
# for the ordinary world nodes, and the initial walk is depth-first with
# bounded work per tick, not a global 20,000-object admission ceiling.
func _track_surface(n: Node):
    if not (n is Label or n is Button or n is LinkButton or n is RichTextLabel or n is ItemList or n is PopupMenu or n.is_class("TabBar") or n.is_class("TabContainer") or _is_rtext(n)):
        return
    if n==self or is_ancestor_of(n):
        return
    var id = n.get_instance_id()
    if not surface_index.has(id) and surface_index.size()>=MAX_INDEXED_SURFACES:
        index_overflow+=1
        return
    surface_index[id]=weakref(n)

func _untrack_surface(n: Node):
    _release_display_domain(n)
    rtext_owned.erase(n.get_instance_id())
    arrow_owned.erase(n.get_instance_id())
    legacy_rich_owned.erase(n.get_instance_id())
    if surface_index.erase(n.get_instance_id()) and index_overflow>0 and index_ready:
        _begin_index()

func _begin_index():
    bootstrap_stack.clear()
    bootstrap_stack.append({"ref":weakref(get_tree().root),"next":-2})
    index_ready=false
    indexed_world_nodes=0
    index_overflow=0

func _index_step():
    # A stack contains one frame per active ancestor, not one entry per
    # sprite. Traverse from the latest root children towards old autoloads.
    # New/reparented nodes are also covered by the scene-tree signals.
    var budget := 1024
    var until = Time.get_ticks_msec()+4
    while budget>0 and not bootstrap_stack.is_empty() and Time.get_ticks_msec()<until:
        budget-=1
        var frame: Dictionary=bootstrap_stack.back()
        var n=frame["ref"].get_ref()
        if not is_instance_valid(n) or not n.is_inside_tree() or n==self or is_ancestor_of(n):
            bootstrap_stack.pop_back()
            continue
        if int(frame["next"])==-2:
            indexed_world_nodes+=1
            _track_surface(n)
            frame["next"]=n.get_child_count(true)-1
        var next=mini(int(frame["next"]),n.get_child_count(true)-1)
        if next<0:
            bootstrap_stack.pop_back()
            continue
        frame["next"]=next-1
        var child=n.get_child(next,true)
        if is_instance_valid(child):
            bootstrap_stack.append({"ref":weakref(child),"next":-2})
    index_ready=bootstrap_stack.is_empty()

func _scan():
    var scene = get_tree().current_scene
    var id = scene.get_instance_id() if scene!=null else 0
    if scene_id!=id:
        scene_id=id
        walk.clear()
        for s in pending:
            seen.erase(s)
        for s in urgent:
            seen.erase(s)
        pending.clear()
        urgent.clear()
        cursor=0
    if walk.is_empty() or cursor>=walk.size():
        # A stable per-pass snapshot of ONLY text controls. Removed nodes
        # are weak refs and ignored. No permanent cap or dropped branch.
        walk.clear()
        for handle in surface_index.values():
            walk.append(handle)
        cursor=0
        proposed.clear()
        revealing.clear()
        completed_labels.clear()
        omitted={"auto":0,"format":0,"reveal":0,"limit":0}
    var count := 0
    var item_budget := 128
    while cursor<walk.size() and count<96:
        var n = walk[cursor].get_ref()
        cursor+=1
        count+=1
        if not is_instance_valid(n) or not n.is_inside_tree() or n==self or is_ancestor_of(n):
            continue
        item_budget=_visit(n,item_budget)
    if cursor>=walk.size():
        var changed := false
        for source in proposed:
            if revealing.has(source) or String(TranslationServer.translate(source))!=source:
                continue
            if String(catalog.get_message(source)).is_empty():
                _prepare_completed_labels(source)
                catalog.add_message(source,proposed[source])
                applied+=1
                changed=true
        last_omitted=omitted.duplicate()
        if changed:
            get_tree().root.propagate_notification(Node.NOTIFICATION_TRANSLATION_CHANGED)

func _response(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray):
    if loading_prepared:
        loading_prepared=false
        if current_locale!=locale:
            return
        if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
            failed+=1
            return
        var snapshot = JSON.parse_string(body.get_string_from_utf8())
        if not snapshot is Dictionary or snapshot.get("schema","")!="ia-godot-prepared-cache-v1" or not snapshot.get("pairs",{}) is Dictionary or snapshot.pairs.size()>4096:
            failed+=1
            return
        for s in snapshot.pairs:
            var t = snapshot.pairs[s]
            if s is String and t is String and _plain(s) and _target_plain(s,t) and t!=s and _numbers(t)==_numbers(s):
                _remember(s,t)
                prepared_count+=1
        return
    var s = current
    current=""
    seen.erase(s)
    if current_locale!=locale:
        return
    if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
        failed+=1
        phase="Motor sin respuesta"
        _reject(s)
        return
    var d=JSON.parse_string(body.get_string_from_utf8())
    if not d is Dictionary or d.get("source","")!=s or not d.get("text","") is String:
        failed+=1
        _reject(s)
        return
    var target: String=d.text
    if target!=s and _target_plain(s,target) and _numbers(target)==_numbers(s):
        _remember(s,target)
        accepted+=1
    else:
        rejected_count+=1
        if d.get("reason","")=="filter_input":
            rejected_filter+=1
        else:
            rejected_model+=1
        _reject(s)
    phase="Cola al dia" if pending.is_empty() and urgent.is_empty() else "Traduciendo"

func _hud():
    var layer=CanvasLayer.new()
    layer.layer=100
    add_child(layer)
    var host=Control.new()
    host.mouse_filter=Control.MOUSE_FILTER_IGNORE
    layer.add_child(host)
    host.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
    host.offset_left=8
    host.offset_right=-8
    host.offset_top=8
    var horizontal=HBoxContainer.new()
    horizontal.mouse_filter=Control.MOUSE_FILTER_IGNORE
    host.add_child(horizontal)
    horizontal.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
    var spacer=Control.new()
    spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    spacer.mouse_filter=Control.MOUSE_FILTER_IGNORE
    horizontal.add_child(spacer)
    var panel=PanelContainer.new()
    panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    var style=StyleBoxFlat.new()
    style.bg_color=Color(0.06,0.10,0.16,0.92)
    style.content_margin_left=8
    style.content_margin_right=8
    style.content_margin_top=5
    style.content_margin_bottom=5
    panel.add_theme_stylebox_override("panel",style)
    horizontal.add_child(panel)
    var column=VBoxContainer.new()
    column.mouse_filter=Control.MOUSE_FILTER_IGNORE
    panel.add_child(column)
    for i in range(5):
        var row=Label.new()
        row.mouse_filter=Control.MOUSE_FILTER_IGNORE
        _own_label(row)
        column.add_child(row)
        rows.append(row)
    gate_button=Button.new()
    gate_button.text="Jugar ahora (F9)"
    gate_button.focus_mode=Control.FOCUS_NONE
    if gate_button.has_method("set_auto_translate"):
        gate_button.call("set_auto_translate",false)
    elif gate_button.has_method("set_auto_translate_mode"):
        gate_button.call("set_auto_translate_mode",2)
    column.add_child(gate_button)
    gate_button.pressed.connect(_skip_gate)
    gate_button.hide()
    _show()

func _start_gate():
    if FileAccess.file_exists(side.path_join("startup-nopause-v1.flag")):
        return
    if not (FileAccess.file_exists(side.path_join("auto-prepare-v5.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v4.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v3.json")) or FileAccess.file_exists(side.path_join("auto-prepare-v2.json"))) or FileAccess.file_exists(side.path_join("prepared-v1.json")):
        return
    if get_tree().paused:
        return
    gate_active=true
    get_tree().paused=true

func _release_gate():
    if gate_active:
        gate_active=false
        if get_tree()!=null and get_tree().paused:
            get_tree().paused=false
    if is_instance_valid(gate_button):
        gate_button.hide()

# Manual skip refreshes immediately; automatic release is called inside
# the normal HUD update and must not recursively enter that update.
func _skip_gate():
    _release_gate()
    _show()

func _tick_gate():
    if not gate_active:
        return
    var total=int(auto_progress.get("initial_total",0))
    var done=int(auto_progress.get("initial_done",0))
    var state=String(auto_progress.get("state",""))
    if Time.get_ticks_msec()>=warmup_until or state in ["done","error","stopped"] or (total>0 and done>=total) or phase in ["Motor no disponible","Motor no verificado"]:
        _release_gate()

func _gate_caption() -> String:
    return "Inicio %d/%d | Total %d/%d | %d s" % [int(auto_progress.get("initial_done",0)),int(auto_progress.get("initial_total",0)),int(auto_progress.get("done",0)),int(auto_progress.get("total",0)),maxi(0,int(ceil(float(warmup_until-Time.get_ticks_msec())/1000.0)))]

func _preparation_notice() -> String:
    var now=Time.get_ticks_msec()
    if now>=next_progress_read and not nonce.is_empty():
        next_progress_read=now+250
        var p=_json(side.path_join("auto-progress-v1.json"),4096)
        if p.get("schema","")=="ia-godot-auto-progress-v1" and p.get("nonce","")==nonce:
            auto_progress=p
    if not auto_progress.is_empty():
        var done=int(auto_progress.get("done",0))
        var total=int(auto_progress.get("total",0))
        if total>0 and done>=0 and done<=total and auto_progress.get("state","")=="working":
            return "Preparando IA: %d/%d | Puedes jugar | F10" % [done,total]
    if checking or (worker_pid>0 and session.is_empty()) or loading_prepared:
        return "Preparando IA | Puedes jugar | F10"
    return ""

func _show():
    if rows.is_empty():
        return
    var notice=_preparation_notice()
    _tick_gate()
    if is_instance_valid(gate_button):
        gate_button.visible=gate_active
    rows[0].text="IA Traductora - Godot 4.x Fix4.7" if expanded else (notice if Time.get_ticks_msec()<warmup_until and not notice.is_empty() else "IA Traductora | F10")
    if gate_active:
        rows[0].text=_gate_caption()+" | F10"
    rows[1].text="Cargando memoria preparada" if loading_prepared else (notice if not notice.is_empty() else phase)
    if gate_active:
        rows[1].text="Preparando textos iniciales"
    rows[2].text="Vistos: %d | Listos: %d | Previos: %d" % [observed_count,accepted,prepared_count]
    rows[3].text="Pendientes: %d | Fallos: %d | Rech.: %d" % [pending.size()+urgent.size()+int(not current.is_empty()),failed,rejected_count]
    rows[4].text="Catalogo: %d | UI: %d%s\nFormato: %d | Revelando: %d | Auto off: %d\nCola/menu: %d | Filtro: %d | Calidad: %d\nF10: cerrar" % [applied,surface_index.size(),"" if index_ready else " (indexando)",last_omitted["format"],last_omitted["reveal"],last_omitted["auto"],last_omitted["limit"]+index_overflow,rejected_filter,rejected_model]
    for i in range(1,rows.size()):
        rows[i].visible=expanded

func _input(event):
    if gate_active and event is InputEventKey and event.pressed and not event.echo and event.keycode==KEY_F9:
        _skip_gate()
        get_viewport().set_input_as_handled()
        return
    if event is InputEventKey and event.pressed and not event.echo and event.keycode==KEY_F10:
        expanded=not expanded
        _show()
        get_viewport().set_input_as_handled()

func _exit_tree():
    _release_gate()
    _release_display_domains()
    if get_tree()!=null:
        if get_tree().node_added.is_connected(_track_surface):
            get_tree().node_added.disconnect(_track_surface)
        if get_tree().node_removed.is_connected(_untrack_surface):
            get_tree().node_removed.disconnect(_untrack_surface)
    if checking:
        verifier.wait_to_finish()
    if catalog!=null:
        TranslationServer.remove_translation(catalog)
