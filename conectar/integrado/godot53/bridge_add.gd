# Verified Dialogic Text module: preserve the game's raw text property, all
# effects, timing state and dialogue progression. Only render an owned,
# fully revealed, matching native presentation; never patch game scripts.
func _dialogic53(n: RichTextLabel) -> bool:
    var script = n.get_script()
    if script==null:
        return false
    var path=String(script.resource_path).to_lower()
    return path in ["res://addons/dialogic/modules/text/node_dialog_text.gd","res://addons/dialogic/modules/text/node_dialog_text.gdc"]

func _dialogic53_restore(n: RichTextLabel):
    var id=n.get_instance_id()
    if dialogic_owned.has(id):
        var old=dialogic_owned[id]
        if n.text==old.source and n.get_parsed_text()==old.parsed and n.bbcode_enabled==old.rich and _is_full(n) and not n.threaded:
            _legacy_rich_render(n,old.source)
        dialogic_owned.erase(id)

func _dialogic53_release():
    for id in dialogic_owned.keys():
        var n=dialogic_owned[id].ref.get_ref()
        if is_instance_valid(n):
            _dialogic53_restore(n)
        else:
            dialogic_owned.erase(id)
    dialogic_stable.clear()

func _visit_dialogic53(n: RichTextLabel) -> bool:
    if not _dialogic53(n):
        return false
    dialogic_seen=true
    var id=n.get_instance_id()
    var source=n.text
    var rich=n.bbcode_enabled
    if n.threaded or n.is_selection_enabled() or source.is_empty():
        return false
    var parsed=n.get_parsed_text()
    var full=_is_full(n)
    if dialogic_owned.has(id):
        var old=dialogic_owned[id]
        if source==old.source and rich==old.rich and parsed==old.parsed:
            return true
        dialogic_owned.erase(id)
    var plan=_plan(source,rich,true)
    if plan.is_empty() or parsed.replace("\r\n","\n")!=String(plan["parsed"]).replace("\r\n","\n"):
        if not source.is_empty():
            dialogic_format+=1
        dialogic_stable.erase(id)
        return true
    dialogic_captured+=1
    var result=_resolve_plan(plan,true)
    if not full:
        dialogic_stable.erase(id)
        return true
    if not result.ready:
        return true
    var target=String(result.text)
    if target==source or _numbers(target)!=_numbers(source):
        return true
    var translated=_plan(target,rich,true)
    if translated.is_empty():
        return true
    if dialogic_stable.get(id,"")!=source:
        dialogic_stable[id]=source
        return true
    if n.text!=source or n.get_parsed_text()!=parsed or not _is_full(n) or not n.is_visible_in_tree():
        return true
    _legacy_rich_render(n,target)
    if n.text==source and n.get_parsed_text().replace("\r\n","\n")==String(translated["parsed"]).replace("\r\n","\n"):
        dialogic_owned[id]={"source":source,"parsed":n.get_parsed_text(),"rich":rich,"ref":weakref(n)}
        dialogic_stable.erase(id)
        dialogic_applied+=1
    elif n.text==source:
        _legacy_rich_render(n,source)
        dialogic_stable.erase(id)
        dialogic_format+=1
    return true

