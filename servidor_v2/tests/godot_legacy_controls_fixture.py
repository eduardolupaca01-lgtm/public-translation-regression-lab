"""R13 authored native controls fixture; original game logic is not modified."""
def replace_one(text,old,new):
    if text.count(old)!=1:
        raise RuntimeError("Legacy controls fixture anchor changed: "+old[:100])
    return text.replace(old,new,1)

def controls_game(base):
    base=replace_one(base,"var observed={}\n","""var observed={}
var action=null
var toggle=null
var menu=null
var popup=null
var typewriter=null
var hidden_label=null
var scripted_label=null
var duplicate=null
var action_clicks=0
var menu_id=-1
""")
    base=replace_one(base,"    add_child(button)\n",'''    add_child(button)
    input.set_meta("ia_legacy_display_only",true)
    action=Button.new()
    action.set_text("Continue please")
    action.set_meta("ia_legacy_display_only",true)
    action.set_pos(Vector2(12,220))
    action.set_size(Vector2(300,36))
    action.connect("pressed",self,"action_pressed")
    add_child(action)
    toggle=CheckButton.new()
    toggle.set_text("おはようございます。")
    toggle.set_meta("ia_legacy_display_only",true)
    toggle.set_pos(Vector2(12,260))
    toggle.set_size(Vector2(300,36))
    toggle.set_pressed(true)
    add_child(toggle)
    menu=MenuButton.new()
    menu.set_text("Thank you for your help.")
    menu.set_meta("ia_legacy_display_only",true)
    menu.set_pos(Vector2(12,300))
    menu.set_size(Vector2(300,36))
    add_child(menu)
    popup=menu.get_popup()
    popup.set_meta("ia_legacy_display_only",true)
    popup.add_check_item("Continue please",42,KEY_F6)
    popup.set_item_checked(0,true)
    popup.set_item_metadata(0,"original-item")
    popup.add_item("おはようございます。",17)
    popup.set_item_disabled(1,true)
    popup.add_item("Hello %s",99)
    popup.add_separator()
    popup.set_pos(Vector2(400,220))
    popup.set_size(Vector2(320,180))
    popup.show()
    typewriter=label("Next scene",350,true)
    typewriter.set_percent_visible(0.25)
    hidden_label=label("Continue please",390,true)
    hidden_label.hide()
    scripted_label=label("Continue please",430,true)
    scripted_label.set_script(load("res://original.gd"))
''')
    base=replace_one(base,'or ja.get_text()!="おはようございます。":\n            fail("original changed")','or ja.get_text()!="おはようございます。" or not r13_original():\n            fail("original changed")')
    base=replace_one(base,'or ja.get_text()!="おはようございます。":\n            fail("missing worker changed original")','or ja.get_text()!="おはようございます。" or not r13_original():\n            fail("missing worker changed original")')
    base=replace_one(base,'func layout_ok(n):', '''func action_pressed():
    action_clicks+=1

func item_pressed(id):
    menu_id=id

func r13_state_ok():
    if not toggle.is_pressed() or popup.get_item_count()!=4:
        return false
    if popup.get_item_ID(0)!=42 or popup.get_item_ID(1)!=17 or popup.get_item_ID(2)!=99:
        return false
    if popup.get_item_metadata(0)!="original-item" or popup.get_item_accelerator(0)!=KEY_F6:
        return false
    if not popup.is_item_checkable(0) or not popup.is_item_checked(0) or not popup.is_item_disabled(1) or not popup.is_item_separator(3):
        return false
    if hidden_label.get_text()!="Continue please" or scripted_label.get_text()!="Continue please" or typewriter.get_text()!="Next scene":
        return false
    if typewriter.get_percent_visible()>=1:
        return false
    if str(TranslationServer.translate("Continue please"))!="Continue please" or str(TranslationServer.translate("Thank you for your help."))!="Thank you for your help.":
        return false
    if stage==0 and popup.get_item_text(2)!="Hello %s":
        return false
    return true

func r13_original():
    return r13_state_ok() and action.get_text()=="Continue please" and toggle.get_text()=="おはようございます。" and menu.get_text()=="Thank you for your help." and popup.get_item_text(0)=="Continue please" and popup.get_item_text(1)=="おはようございます。"

func r13_ready():
    if action.get_text()=="Continue please" or toggle.get_text()=="おはようございます。" or menu.get_text()=="Thank you for your help.":
        return false
    return popup.get_item_text(0)==action.get_text() and popup.get_item_text(1)==ja.get_text() and menu.get_text()==en.get_text() and toggle.get_text()==ja.get_text()

func layout_ok(n):''')
    base=replace_one(base,'    if OS.get_environment("IA_GODOT_R9_MODE")=="missing":','''    if not r13_state_ok():
        fail("R13 protected state or global catalogue changed")
        return
    if OS.get_environment("IA_GODOT_R9_MODE")=="missing":''')
    base=replace_one(base,'        if en.get_text()=="Thank you for your help." or ja.get_text()=="おはようございます。":','        if en.get_text()=="Thank you for your help." or ja.get_text()=="おはようございます。" or not r13_ready():')
    base=replace_one(base,'        observed["Thank you for your help."]=en.get_text()','''        if action_clicks!=0 or menu_id!=-1:
            fail("R13 unexpected signal")
            return
        action.emit_signal("pressed")
        popup.connect("item_pressed",self,"item_pressed")
        popup.emit_signal("item_pressed",42)
        if action_clicks!=1 or menu_id!=42:
            fail("R13 original control signal")
            return
        duplicate=label("Continue please",470,false)
        if duplicate.get_text()!="Continue please":
            fail("R13 duplicate unmarked source changed")
            return
        observed["Continue please"]=action.get_text()
        observed["Thank you for your help."]=en.get_text()''')
    base=replace_one(base,'        en.set_text("Next scene")\n        stage=1','        en.set_text("Next scene")\n        popup.set_item_text(2,"Next scene")\n        stage=1')
    base=replace_one(base,'        if en.get_text()=="Next scene":','        if en.get_text()=="Next scene" or popup.get_item_text(2)!=en.get_text():')
    base=replace_one(base,'        if bridge.accepted!=3 or bridge.applied<3:','        if bridge.accepted!=4 or bridge.applied<9:')
    # The frozen GUI worker launches the original game without a reliable
    # inherited console. Bind the QA evidence to the game's own receipt,
    # written only after all of the actual native assertions have passed.
    base=replace_one(base,'        receipt(observed.to_json())','''        if not r13_state_ok() or duplicate==null or duplicate.get_text()!="Continue please":
            fail("R13 final protected state")
            return
        if action_clicks!=1 or menu_id!=42 or clicks!=1:
            fail("R13 final original signals")
            return
        if action.get_text()!=observed["Continue please"] or popup.get_item_text(0)!=action.get_text():
            fail("R13 final button captions")
            return
        if menu.get_text()!=observed["Thank you for your help."] or toggle.get_text()!=ja.get_text() or popup.get_item_text(1)!=ja.get_text():
            fail("R13 final menu captions")
            return
        var proof={}
        proof["accepted"]=bridge.accepted
        proof["applied"]=bridge.applied
        proof["button_clicks"]=clicks
        proof["action_clicks"]=action_clicks
        proof["menu_id"]=menu_id
        proof["action_text"]=action.get_text()
        proof["toggle_text"]=toggle.get_text()
        proof["menu_text"]=menu.get_text()
        proof["popup_action"]=popup.get_item_text(0)
        proof["popup_greeting"]=popup.get_item_text(1)
        proof["popup_next"]=popup.get_item_text(2)
        proof["unmarked_duplicate"]=duplicate.get_text()
        proof["typewriter_text"]=typewriter.get_text()
        proof["protected_state"]="unchanged"
        var evidence={}
        evidence["schema"]="ia-godot-r13-native-controls-v1"
        evidence["translations"]=observed
        evidence["proof"]=proof
        receipt(evidence.to_json())
        print("GODOT_R13_NATIVE_CONTROLS_PASS")''')
    # R14 runs a game-owned binary save through the actual original File
    # API. All paths and progress values belong to this authored QA game.
    # The bridge and installer never receive the save path as an argument.
    base=replace_one(base,'func _ready():','''func r14_save_path():
    return OS.get_environment("IA_GODOT_R14_SAVE_PATH")

func r14_check_save(progress):
    var file=File.new()
    if file.open(r14_save_path(),File.READ)!=OK:
        return false
    if file.get_len()!=12:
        file.close()
        return false
    var signature=file.get_32()
    var saved_progress=file.get_32()
    var saved_choice=file.get_32()
    file.close()
    return signature==305419896 and saved_progress==progress and saved_choice==42

func r14_write_save(progress):
    var file=File.new()
    if file.open(r14_save_path(),File.WRITE)!=OK:
        return false
    file.store_32(305419896)
    file.store_32(progress)
    file.store_32(42)
    file.close()
    return r14_check_save(progress)

func r14_start_save():
    if r14_save_path().empty():
        return true
    var expected=int(OS.get_environment("IA_GODOT_R14_EXPECT_SAVE"))
    if expected==0:
        var file=File.new()
        if file.file_exists(r14_save_path()):
            return false
        return r14_write_save(7)
    return r14_check_save(expected)

func r14_finish_save():
    if r14_save_path().empty():
        return true
    var expected=int(OS.get_environment("IA_GODOT_R14_EXPECT_SAVE"))
    if not r14_check_save(expected):
        return false
    if OS.get_environment("IA_GODOT_R14_ADVANCE_SAVE")=="1":
        if expected!=7:
            return false
        return r14_write_save(8)
    return true

func _ready():
    if not r14_start_save():
        fail("R14 original game save load")
        return''')
    base=replace_one(base,'        receipt(evidence.to_json())','''        if not r14_finish_save():
            fail("R14 original game save write")
            return
        receipt(evidence.to_json())''')
    return base
