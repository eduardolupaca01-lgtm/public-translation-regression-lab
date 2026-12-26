extends SceneTree
func _initialize():
    call_deferred("_run")
func _run():
    var b=load("res://bridge.gd").new()
    b.letters.compile("[A-Za-z\\p{Han}\\p{Hiragana}\\p{Katakana}]")
    b.keys.compile("^[A-Z0-9_]+$|^(res|user|https?):")
    b.digits.compile("\\d+(?:[.,]\\d+)*")
    b.color_tag.compile("^color=(red|blue)$")
    b.timing51.compile("^(speed|wait|pause|p)(=-?[0-9]{1,4}([.][0-9]{1,4})?)?$")
    b.effect51.compile("^(wave|shake)( (amp|freq|rate|level|connected)=-?[0-9]{1,4}([.][0-9]{1,4})?){0,5}$")
    b.fontsize51.compile("^font_size=[0-9]{1,3}$")
    b.stretch.compile("([A-Za-z])\\1{3,}")
    b.sentence_break.compile("[!?…]+[ \\t]+|[.]{2,}[ \\t]+")
    var n=load("res://addons/dialogic/Modules/Text/node_dialog_text.gd").new()
    root.add_child(n)
    n.bbcode_enabled=true
    var source="[shake rate=20.0 level=5 connected=1]Wait here [i]friend[/i]."
    n.text=source
    n.visible_characters=3
    b.cache_ready["Wait here"]="Espera aquí"
    b.cache_ready["friend"]="amigo"
    assert(b._plan(source,true).is_empty())
    assert(not b._plan(source,true,true).is_empty())
    assert(b._visit_dialogic53(n))
    assert(n.visible_characters==3 and n.get_parsed_text()=="Wait here friend.")
    n.visible_characters=-1
    assert(b._visit_dialogic53(n))
    assert(b._visit_dialogic53(n))
    assert(n.get_parsed_text()=="Espera aquí amigo." and n.text==source)
    assert(b.dialogic_applied==1)
    assert(b._visit_dialogic53(n) and b.dialogic_applied==1)
    n.text="The road is clear."
    b.cache_ready[n.text]="El camino está libre."
    assert(b._visit_dialogic53(n))
    assert(b._visit_dialogic53(n))
    assert(n.get_parsed_text()=="El camino está libre." and n.text=="The road is clear.")
    b._dialogic53_release()
    assert(n.get_parsed_text()=="The road is clear.")
    var other=RichTextLabel.new()
    root.add_child(other)
    other.text=source
    assert(not b._visit_dialogic53(other))
    other.free()
    n.free()
    b.free()
    print("GODOT53_DIALOGIC_NATIVE_OK")
    quit()
