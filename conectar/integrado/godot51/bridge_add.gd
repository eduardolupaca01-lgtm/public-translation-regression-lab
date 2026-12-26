
# Preserve literal dramatic delimiters and speaker markers rather than
# submitting names/markup as translation keys. Unknown markup stays rejected.
func _speaker_marker(s: String, pos: int, end: int, tag: String) -> bool:
    if tag.length()<2 or tag.length()>24:
        return false
    var line_start=s.rfind("\n",pos-1) if pos>0 else -1
    if not s.substr(line_start+1,pos-line_start-1).strip_edges().is_empty():
        return false
    if end+1>=s.length() or not s.substr(end+1,1) in [" ","\n","\r"]:
        return false
    for i in range(tag.length()):
        if not tag.substr(i,1) in "ABCDEFGHIJKLMNOPQRSTUVWXYZ ":
            return false
    return not tag.begins_with(" ") and not tag.ends_with(" ")

func _dramatic_plan(s: String, rich: bool) -> Dictionary:
    var core=s.strip_edges()
    if not core.begins_with("<<") or not core.ends_with(">>") or core.length()<6:
        return {}
    var body=core.substr(2,core.length()-4)
    if body.contains("<") or body.contains(">"):
        return {}
    var inner=_plan(body,rich)
    if inner.is_empty():
        return {}
    var at=s.find(core)
    var prefix=s.substr(0,at)+"<<"
    var suffix=">>"+s.substr(at+core.length())
    var parts: Array=[{"literal":prefix}]
    parts.append_array(inner["parts"])
    parts.append({"literal":suffix})
    return {"parts":parts,"parsed":prefix+String(inner["parsed"])+suffix}

# Only clean, native, scriptless display leaves are eligible for a local
# write when the game opted out of its catalogue. Never touch editable
# controls, custom script setters, external rich-text stacks or partial reveals.
func _release_local(n, restore: bool):
    var id=n.get_instance_id()
    if not local_owned.has(id):
        return
    var own=local_owned[id]
    local_owned.erase(id)
    if restore and is_instance_valid(n) and n.get("text")==own["target"]:
        if not n is RichTextLabel or n.get_parsed_text()==own["parsed"]:
            n.set("text",own["source"])

func _release_local_all():
    for id in local_owned.keys():
        var n=local_owned[id]["ref"].get_ref()
        if is_instance_valid(n):
            _release_local(n,true)
        else:
            local_owned.erase(id)
    local_stable.clear()

func _local_display(n: Control) -> bool:
    var id=n.get_instance_id()
    var eligible=n.get_class() in ["Label","RichTextLabel"] and n.get_script()==null and n.get_child_count()==0 and n.tooltip_text.is_empty() and (n is RichTextLabel or n.mouse_filter==Control.MOUSE_FILTER_IGNORE)
    if not eligible or _auto(n):
        _release_local(n,true)
        local_stable.erase(id)
        return false
    if n is RichTextLabel and (n.threaded or n.is_selection_enabled()):
        return false
    var source: String=n.get("text")
    if local_owned.has(id):
        var own=local_owned[id]
        if source==own["target"] and (not n is RichTextLabel or n.get_parsed_text()==own["parsed"]):
            return true
        local_owned.erase(id)
    var rich=n is RichTextLabel and n.bbcode_enabled
    var plan=_plan(source,rich)
    if plan.is_empty() or (n is RichTextLabel and n.get_parsed_text()!=plan["parsed"]):
        return false
    var result=_resolve_plan(plan,true)
    if not result["ready"] or not _is_full(n):
        return true
    var target: String=result["text"]
    if target==source or _numbers(target)!=_numbers(source):
        return true
    var translated=_plan(target,rich)
    if translated.is_empty():
        return true
    if local_stable.get(id,"")!=source:
        if local_stable.size()<4096:
            local_stable[id]=source
        return true
    if local_owned.size()>=4096 or n.get("text")!=source or not _is_full(n):
        return true
    n.set("text",target)
    if n.get("text")==target:
        n.visible_ratio=1.0
    if n.get("text")==target and (not n is RichTextLabel or n.get_parsed_text()==translated["parsed"]):
        local_owned[id]={"source":source,"target":target,"parsed":translated["parsed"],"ref":weakref(n)}
        local_stable.erase(id)
        local_applied+=1
    elif n.get("text")==target:
        n.set("text",source)
    return true

# Retry visible fragments after an exact model rejection, not for
# protocol failures. Preserve the original punctuation and rejected spans.
func _resolve_source(source: String, priority: bool) -> Dictionary:
    if cache_ready.has(source):
        return {"ready":true,"text":String(cache_ready[source])}
    if not rejected_sources.has(source):
        _enqueue(source,priority)
        return {"ready":false,"text":source}
    var normalized=stretch.sub(source,"$1$1",true)
    if normalized!=source and _plain(normalized) and _numbers(normalized)==_numbers(source):
        if cache_ready.has(normalized):
            return {"ready":true,"text":String(cache_ready[normalized])}
        if not rejected_sources.has(normalized):
            _enqueue(normalized,priority)
            return {"ready":false,"text":source}
    var cuts=sentence_break.search_all(source)
    if cuts.is_empty() or cuts.size()>8:
        return {"ready":true,"text":source}
    var start=0
    var result=""
    var ready=true
    for cut in cuts:
        var piece=source.substr(start,cut.get_start()-start)
        if not piece.is_empty():
            var state=_resolve_simple(piece,priority)
            result+=state["text"]
            ready=ready and state["ready"]
        result+=cut.get_string()
        start=cut.get_end()
    var tail=source.substr(start)
    var state=_resolve_simple(tail,priority)
    return {"ready":ready and state["ready"],"text":result+String(state["text"])}

func _resolve_simple(source: String, priority: bool) -> Dictionary:
    if cache_ready.has(source):
        return {"ready":true,"text":String(cache_ready[source])}
    if _plain(source) and not rejected_sources.has(source):
        _enqueue(source,priority)
        return {"ready":false,"text":source}
    return {"ready":true,"text":source}

func _resolve_plan(plan: Dictionary, priority: bool) -> Dictionary:
    var target=""
    var ready=true
    for part in plan["parts"]:
        if part.has("literal"):
            target+=String(part["literal"])
        else:
            var state=_resolve_source(String(part["source"]),priority)
            target+=String(state["text"])
            ready=ready and state["ready"]
            if rejected_sources.has(String(part["source"])) and state["text"]==part["source"] and (plan.get("ja_literal",false) or _contains_ja51(String(part["source"]))):
                ready=false
    return {"ready":ready,"text":target}

func _contains_ja51(s: String) -> bool:
    for i in range(s.length()):
        var cp=s.unicode_at(i)
        if (cp>=0x3040 and cp<=0x30ff) or (cp>=0x3400 and cp<=0x9fff):
            return true
    return false

func _retry_later(s: String):
    if s.is_empty():
        return
    if retry_after.size()>=MAX_PENDING:
        retry_after.erase(retry_after.keys()[0])
    retry_after[s]=Time.get_ticks_msec()+3000
