extends SceneTree
func _initialize():
    var bridge=load("res://bridge.gd").new()
    bridge.letters.compile("[A-Za-z\\p{Han}\\p{Hiragana}\\p{Katakana}]")
    bridge.keys.compile("^[A-Z0-9_]+$|^(res|user|https?):")
    bridge.digits.compile("\\d+(?:[.,]\\d+)*")
    bridge.color_tag.compile("^color=(red|blue)$")
    bridge.stretch.compile("([A-Za-z])\\1{3,}")
    bridge.sentence_break.compile("[!?…]+[ \\t]+|[.]{2,}[ \\t]+")
    bridge.timing51.compile("^(speed|wait|pause|p)(=-?[0-9]{1,4}([.][0-9]{1,4})?)?$")
    bridge.effect51.compile("^(wave|shake)( (amp|freq|rate|level|connected)=-?[0-9]{1,4}([.][0-9]{1,4})?){0,5}$")
    bridge.fontsize51.compile("^font_size=[0-9]{1,3}$")
    bridge.cache_ready["Follow the road."]="Sigue el camino."
    bridge.cache_ready["Take it easy."]="Tranquilo."
    bridge.cache_ready["We can do this."]="Podemos hacerlo."
    for item in [
        ["[GUIDE]\r\nFollow the road.",false,"[GUIDE]\r\nSigue el camino."],
        ["<<[i]Take it easy.[/i] We can do this.>>",true,"<<[i]Tranquilo.[/i] Podemos hacerlo.>>"],
    ]:
        var plan=bridge._plan(item[0],item[1])
        assert(not plan.is_empty(),item[0])
        var out=bridge._resolve_plan(plan,true)
        assert(out.ready and out.text==item[2],str(out))
    for s in ["[INTERNAL_ID]\nThis is an ID.","[url=https://example.org]Click[/url]","<<broken <code>>"]:
        assert(bridge._plan(s,true).is_empty(),s)
    bridge.rejected_sources["Wooooow!! We can do this."]=true
    bridge.rejected_sources["Woow!! We can do this."]=true
    var resolved=bridge._resolve_source("Wooooow!! We can do this.",true)
    assert(resolved.text.ends_with("Podemos hacerlo."),str(resolved))
    print("GODOT51_PLAN_OK")
    bridge.free()
    quit()
