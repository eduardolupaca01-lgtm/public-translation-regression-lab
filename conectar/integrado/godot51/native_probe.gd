extends SceneTree
var bridge
func _initialize():
    call_deferred("test")
func test():
    bridge=load("res://bridge.gd").new()
    bridge.letters.compile("[A-Za-z\\p{Han}\\p{Hiragana}\\p{Katakana}]")
    bridge.keys.compile("^[A-Z0-9_]+$|^(res|user|https?):")
    bridge.digits.compile("\\d+(?:[.,]\\d+)*")
    bridge.color_tag.compile("^color=(red|blue)$")
    bridge.stretch.compile("([A-Za-z])\\1{3,}")
    bridge.sentence_break.compile("[!?…]+[ \\t]+|[.]{2,}[ \\t]+")
    bridge.timing51.compile("^(speed|wait|pause|p)(=-?[0-9]{1,4}([.][0-9]{1,4})?)?$")
    bridge.effect51.compile("^(wave|shake)( (amp|freq|rate|level|connected)=-?[0-9]{1,4}([.][0-9]{1,4})?){0,5}$")
    bridge.fontsize51.compile("^font_size=[0-9]{1,3}$")
    var label=Label.new()
    root.add_child(label)
    label.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
    label.text="Follow the road."
    bridge.cache_ready[label.text]="Sigue el camino."
    assert(bridge._local_display(label))
    assert(label.text=="Follow the road.")
    assert(bridge._local_display(label))
    assert(label.text=="Sigue el camino.")
    label.text="Return to the village."
    bridge.cache_ready[label.text]="Regresa al pueblo."
    assert(bridge._local_display(label))
    assert(bridge._local_display(label))
    assert(label.text=="Regresa al pueblo.")
    bridge._release_local(label,true)
    assert(label.text=="Return to the village.")
    var rich=RichTextLabel.new()
    root.add_child(rich)
    rich.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
    rich.bbcode_enabled=true
    rich.text="<<[i]Take it easy.[/i] We can do this.>>"
    bridge.cache_ready["Take it easy."]="Tranquilo."
    bridge.cache_ready["We can do this."]="Podemos hacerlo."
    assert(bridge._local_display(rich))
    assert(bridge._local_display(rich))
    assert(rich.text=="<<[i]Tranquilo.[/i] Podemos hacerlo.>>", rich.text)
    assert(rich.get_parsed_text()=="<<Tranquilo. Podemos hacerlo.>>",rich.get_parsed_text())
    bridge._release_local(rich,true)
    assert(rich.text=="<<[i]Take it easy.[/i] We can do this.>>")
    print("GODOT51_NATIVE_DISPLAY_OK")
    bridge.free()
    quit()
