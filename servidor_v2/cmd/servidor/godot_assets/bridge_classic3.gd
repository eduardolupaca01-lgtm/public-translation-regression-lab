extends Node
# Godot 3.0-3.6 candidate. This file is NOT installed by the released
# Servidor until native source and actual Windows export tests pass.
const SCHEMA = "ia-servidor-godot-r1"
const CAPACITY = 4096
var root_dir = ""
var side = ""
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
    if key_code!=OK or num_code!=OK:
        phase="Filtro no disponible"
        print("IA_GODOT_CLASSIC_FILTER_ERROR")
        set_process(false)
        set_process_input(false)
        return
    _build_hud()
    set_process_input(true)
    request=HTTPRequest.new()
    request.set_use_threads(true)
    request.set_max_redirects(0)
    request.set_body_size_limit(65536)
    add_child(request)
    request.connect("request_completed",self,"_received")
    _reset_catalog()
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
    queued.clear()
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

func _plain(s):
    if typeof(s)!=TYPE_STRING or s.length()<2 or s.length()>4096 or not _has_letter(s) or keys.search(s.strip_edges())!=null:
        return false
    for c in ["[","]","{","}","%","\\","\n","\r","\t","<",">","/","="]:
        if s.find(c)>=0:
            return false
    return true

func _digits(s):
    var result=[]
    for item in numbers.search_all(s):
        result.append(item.get_string())
    return result

func _surface(node):
    if not node is Control or not node.is_visible_in_tree() or not node.can_translate_messages():
        return ""
    if node is Label and node.get_visible_characters()==-1:
        return node.get_text()
    if node is Button and not node is OptionButton:
        return node.get_text()
    return ""

func _scan():
    var scene=get_tree().get_current_scene()
    if scene==null:
        return
    if scene_id!=scene.get_instance_id() or cursor>=walk.size():
        scene_id=scene.get_instance_id()
        walk=[weakref(scene)]
        cursor=0
    var budget=96
    var changed=false
    while cursor<walk.size() and budget>0:
        var node=walk[cursor].get_ref()
        cursor+=1
        budget-=1
        # Godot 3.0 Windows has no is_instance_valid built-in.
        # WeakRef.get_ref() returns null when its object was freed.
        if node==null or node==self or not node.is_inside_tree():
            continue
        for child in node.get_children():
            if walk.size()<20000:
                walk.append(weakref(child))
        var s=_surface(node)
        if not _plain(s) or str(TranslationServer.translate(s))!=s:
            continue
        if resolved.has(s):
            if str(catalog.get_message(s)).empty():
                catalog.add_message(s,resolved[s])
                applied+=1
                changed=true
        elif not discovered.has(s) and queued.size()<CAPACITY:
            discovered[s]=true
            queued.append(s)
    if changed:
        get_tree().get_root().propagate_notification(Node.NOTIFICATION_TRANSLATION_CHANGED)

func _process(delta):
    elapsed+=delta
    if elapsed<0.15:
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
        current=""
        failed+=1
        phase="Motor sin respuesta"
    _scan()
    if not session.empty() and current.empty() and not queued.empty():
        current=queued.pop_front()
        current_locale=locale
        request_started=OS.get_ticks_msec()
        var code=request.request("http://127.0.0.1:"+str(int(session.port))+"/translate",
            PoolStringArray(["Authorization: Bearer "+str(session.token),"Content-Type: application/json"]),true,HTTPClient.METHOD_POST,to_json({"source":current}))
        if code!=OK:
            failed+=1
            current=""
    _update_hud()

func _received(result,code,_headers,body):
    var source=current
    current=""
    if source.empty() or current_locale!=locale:
        return
    if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
        failed+=1
        phase="Motor sin respuesta"
        print("IA_GODOT_CLASSIC_HTTP_FAILURE ",result," ",code)
        return
    var d=parse_json(body.get_string_from_utf8())
    if typeof(d)!=TYPE_DICTIONARY or _value(d,"source","")!=source or typeof(_value(d,"text",""))!=TYPE_STRING:
        failed+=1
        return
    var target=d.text
    if target!=source and _plain(target) and _digits(target)==_digits(source):
        resolved[source]=target
        accepted+=1
    phase="Cola al dia" if queued.empty() else "Traduciendo"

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
    _update_hud()

func _update_hud():
    if rows.empty():
        return
    rows[0].text="IA Traductora | F10" if not expanded else "IA Traductora - Godot clasico"
    rows[1].text=phase
    rows[2].text="Vistos: %d | Listos: %d" % [discovered.size(),accepted]
    rows[3].text="Pendientes: %d | Fallos: %d" % [queued.size()+int(not current.empty()),failed]
    rows[4].text="Catalogo: %d | F10: cerrar" % applied
    for i in range(1,rows.size()):
        rows[i].visible=expanded

func _input(event):
    if event is InputEventKey and event.pressed and not event.echo and event.scancode==KEY_F10:
        expanded=not expanded
        _update_hud()
        get_tree().set_input_as_handled()

func _exit_tree():
    if checking:
        verifier.wait_to_finish()
    if catalog!=null:
        TranslationServer.remove_translation(catalog)
