"""Generate native optimized translation catalogues via the official SDK.
Only authored QA sentences. No user game assets or private strings.
"""
import json
from pathlib import Path
from godot_exported_probe import run,replace_once

def catalogue_fixture(editor,work,script,english,japanese):
    project=work/"native-catalogue-generator"
    project.mkdir()
    (project/"project.godot").write_text('config_version=5\n[application]\nconfig/name="Native catalogue QA"\n',encoding="utf8")
    source='''extends SceneTree
func make_catalogue(locale: String, pairs: Dictionary, path: String) -> bool:
    var plain=Translation.new()
    plain.locale=locale
    for key in pairs:
        plain.add_message(key,pairs[key])
    var compressed=OptimizedTranslation.new()
    compressed.generate(plain)
    return compressed.locale==locale and ResourceSaver.save(compressed,path)==OK
func _initialize():
    if not make_catalogue("en",@@EN@@,"res://qa.en.translation"):
        quit(1)
        return
    if not make_catalogue("ja",@@JA@@,"res://qa.ja.translation"):
        quit(1)
        return
    if not make_catalogue("ru",{"QA_FOREIGN":"This foreign catalogue must not enter English preparation."},"res://qa.ru.translation"):
        quit(1)
        return
    print("GODOT_FIX3_NATIVE_CATALOGUES_GENERATED")
    quit()
'''
    source=source.replace("@@EN@@",json.dumps(english,ensure_ascii=False)).replace("@@JA@@",json.dumps(japanese,ensure_ascii=False))
    (project/"generate.gd").write_text(source,encoding="utf8")
    output=run([editor,"--headless","--path",project,"--script","res://generate.gd"],timeout=90)
    if "GODOT_FIX3_NATIVE_CATALOGUES_GENERATED" not in output or "SCRIPT ERROR" in output or "Parse Error" in output:
        raise RuntimeError("Official optimized catalogue generation failed: "+output[-8000:])
    resources={}
    for locale in ("en","ja","ru"):
        name=f"qa.{locale}.translation"
        raw=(project/name).read_bytes()
        if not raw.startswith(b"RSRC") or len(raw)>2*1024*1024:
            raise RuntimeError("Unexpected original optimized resource")
        resources[name]=raw
    # No JSON text resource: the preparation must actually read the
    # official optimized binary catalogue, not an alternate test path.
    script=replace_once(script,'''    var data=JSON.parse_string(FileAccess.get_file_as_string("res://dialogue.json"))
    if not check(data is Dictionary and data.dialogues.size()==7,"original text resource"):return''','''    var native=load("res://qa.en.translation")
    if not check(native is OptimizedTranslation,"original optimized catalogue"):return
    TranslationServer.add_translation(native)
    if not check(String(TranslationServer.translate("QA_DIALOGUE"))==DIALOGUE,"original native key resolved"):return''')
    script=replace_once(script,'''    # Deliberately outside current_scene, like an autoload dialogue manager.
    var host=Control.new()''','''    # An inert world with 100,000 ordinary nodes, created before a
    # deeply nested dialogue. No proprietary game or visual assets.
    var world=Node.new()
    get_tree().root.add_child(world)
    for group in range(400):
        var branch=Node.new()
        world.add_child(branch)
        for index in range(250):
            branch.add_child(Node.new())
    if not check(get_tree().get_node_count()>100000,"large world did not exist"):return
    var holder=Node.new()
    get_tree().root.add_child(holder)
    for level in range(5):
        var inner=Node.new()
        holder.add_child(inner)
        holder=inner
    var host=Control.new()''')
    script=replace_once(script,"    get_tree().root.add_child(host)\n    var dialogue=make_label(host,DIALOGUE,10)",'''    holder.add_child(host)
    var dialogue=make_label(host,String(TranslationServer.translate("QA_DIALOGUE")),10)''')
    script=replace_once(script,'''    deadline=Time.get_ticks_msec()+180000''','''    if not check(bridge.surface_index.has(dialogue.get_instance_id()) and bridge.surface_index.has(a.get_instance_id()) and bridge.surface_index.has(rich.get_instance_id()),"native UI index missed deep dialogue"):return
    var temporary=Label.new()
    host.add_child(temporary)
    var removed_id=temporary.get_instance_id()
    if not check(bridge.surface_index.has(removed_id),"dynamic control not indexed"):return
    temporary.free()
    if not check(not bridge.surface_index.has(removed_id),"removed control still indexed"):return
    if not check(bridge.surface_index.size()<100 and bridge.MAX_INDEXED_SURFACES==100000,"world objects incorrectly indexed as text"):return
    bridge._begin_index()
    deadline=Time.get_ticks_msec()+180000''')
    script=replace_once(script,'''    observed[DYNAMIC]=translated(DYNAMIC)''','''    if not check(String(TranslationServer.translate("QA_DIALOGUE"))==DIALOGUE,"native original catalogue changed"):return
    while not bridge.index_ready and Time.get_ticks_msec()<deadline:
        await get_tree().create_timer(0.05).timeout
    if not check(bridge.index_ready and bridge.indexed_world_nodes>=100000 and bridge.last_omitted["limit"]==0 and bridge.index_overflow==0 and bridge.surface_index.has(dialogue.get_instance_id()),"world traversal still loses dialogue"):return
    observed[DYNAMIC]=translated(DYNAMIC)
    print("GODOT_FIX31_100000_WORLD_NATIVE_CATALOGUE_PASS")''')
    return script,resources
