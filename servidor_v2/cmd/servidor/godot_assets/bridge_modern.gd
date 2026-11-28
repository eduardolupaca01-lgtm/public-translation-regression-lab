extends Node
# Independent Godot 4.3 native presentation bridge; original node text stays untouched.
const SCHEMA = "ia-servidor-godot-r1"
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
var cursor := 0
var scene_id := 0
var letters := RegEx.new()
var keys := RegEx.new()
var digits := RegEx.new()

func _ready():
    process_mode = Node.PROCESS_MODE_ALWAYS
    var version = Engine.get_version_info()
    if version.major != 4 or version.minor < 0 or version.minor > 7 or version.minor == 3:
        set_process(false)
        set_process_input(false)
        return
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
    _hud()
    set_process_input(true)
    req = HTTPRequest.new()
    req.use_threads = true
    req.timeout = 90
    req.max_redirects = 0
    req.body_size_limit = 65536
    add_child(req)
    req.request_completed.connect(_response)
    _catalog()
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
    if catalog != null:
        TranslationServer.remove_translation(catalog)
    locale = TranslationServer.get_locale()
    catalog = Translation.new()
    catalog.locale = locale
    TranslationServer.add_translation(catalog)
    seen.clear()
    pending.clear()
    cache_ready.clear()
    walk.clear()
    scene_id = 0

func _process(delta):
    elapsed += delta
    if elapsed < 0.15:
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
    if not session.is_empty() and current.is_empty() and not pending.is_empty():
        current = pending.pop_front()
        current_locale = locale
        var error = req.request("http://127.0.0.1:"+str(int(session.port))+"/translate",PackedStringArray(["Authorization: Bearer "+str(session.token),"Content-Type: application/json"]),HTTPClient.METHOD_POST,JSON.stringify({"source":current}))
        if error!=OK:
            failed += 1
            current = ""
    _show()

func _plain(s: String) -> bool:
    if s.length()<2 or s.length()>4096 or letters.search(s)==null or keys.search(s.strip_edges())!=null:
        return false
    for c in ["[","]","{","}","%","\\","\n","\r","\t","<",">","/","="]:
        if s.contains(c):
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

func _surface(n: Node) -> String:
    if not n is Control or not n.is_visible_in_tree() or not _auto(n):
        return ""
    if n is Label and n.visible_characters==-1:
        return n.text
    if n is Button and not n is OptionButton:
        return n.text
    if n is RichTextLabel and not n.bbcode_enabled and not n.threaded and n.visible_characters==-1 and n.get_parsed_text()==n.text:
        return n.text
    return ""

func _scan():
    var scene = get_tree().current_scene
    if scene==null:
        return
    if scene_id!=scene.get_instance_id() or cursor>=walk.size():
        scene_id=scene.get_instance_id()
        walk.clear()
        walk.append(weakref(scene))
        cursor=0
    var count := 0
    var changed := false
    while cursor<walk.size() and count<96:
        var n = walk[cursor].get_ref()
        cursor+=1
        count+=1
        if not is_instance_valid(n) or n==self:
            continue
        for child in n.get_children():
            if walk.size()<20000:
                walk.append(weakref(child))
        var s = _surface(n)
        if not _plain(s) or String(TranslationServer.translate(s))!=s:
            continue
        if cache_ready.has(s):
            if String(catalog.get_message(s)).is_empty():
                catalog.add_message(s,cache_ready[s])
                applied+=1
                changed=true
        elif not seen.has(s) and seen.size()<4096:
            seen[s]=true
            pending.append(s)
    if changed:
        get_tree().root.propagate_notification(Node.NOTIFICATION_TRANSLATION_CHANGED)

func _response(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray):
    var s = current
    current=""
    if current_locale!=locale:
        return
    if result!=HTTPRequest.RESULT_SUCCESS or code!=200:
        failed+=1
        phase="Motor sin respuesta"
        return
    var d=JSON.parse_string(body.get_string_from_utf8())
    if not d is Dictionary or d.get("source","")!=s or not d.get("text","") is String:
        failed+=1
        return
    var target: String=d.text
    if target!=s and _plain(target) and _numbers(target)==_numbers(s):
        cache_ready[s]=target
        accepted+=1
    phase="Cola al dia" if pending.is_empty() else "Traduciendo"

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
    _show()

func _show():
    if rows.is_empty():
        return
    rows[0].text="IA Traductora | F10" if not expanded else "IA Traductora - Godot R4"
    rows[1].text=phase
    rows[2].text="Vistos: %d | Listos: %d" % [seen.size(),accepted]
    rows[3].text="Pendientes: %d | Fallos: %d" % [pending.size()+int(not current.is_empty()),failed]
    rows[4].text="Catalogo: %d | F10: cerrar" % applied
    for i in range(1,rows.size()):
        rows[i].visible=expanded

func _input(event):
    if event is InputEventKey and event.pressed and not event.echo and event.keycode==KEY_F10:
        expanded=not expanded
        _show()
        get_viewport().set_input_as_handled()

func _exit_tree():
    if checking:
        verifier.wait_to_finish()
    if catalog!=null:
        TranslationServer.remove_translation(catalog)
