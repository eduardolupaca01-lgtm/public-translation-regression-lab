"""R28 Fix3: actual addressable main-menu TMP text, not StringTable aliases.

Only the SHA-pinned public Chop Chop 0.8-alpha fixture is admitted. Source
tag MainMenu_Panel.prefab contains literal NEW GAME, SETTINGS, CONTINUE.
Pause uses the separate R27 StringTable. Never search/replace raw binary
strings, inject code, disable CRC, change a handler, or publish game assets.
"""
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import materialize as m
from catalog_graph import local_bundle

SCENE="Assets/Scenes/Menus/MainMenu.unity"
# Exact dependency observed in the pinned catalog during Fix3 (run 46523222091).
SCENE_BUNDLE="StandaloneWindows64/menuscenes_scenes_assets/scenes/menus/mainmenu.unity_6b35390001874cc7cd930268526981e8.bundle"
SOURCES=("NEW GAME","SETTINGS","CONTINUE")
KEYS=("new game","settings","continue")
MAX=64*1024**2
SOURCE_PROOF={
    "menu_prefab_blob":"dab600075588af92847ca9bbcf5f81bbac31e20e",
    "button_prefab_blob":"dc98c01c2fb96fccecbef56f56b44da10b64e4d1",
    "menu_group_blob":"4fec6f2e2f7be2e99b8758ebe06fbd8ca6caf865",
    "pause_prefab_blob":"bd05b8849263c884154464e2fc46c77614e6a70a",
}
TMP_FIELDS={"m_GameObject","m_Script","m_text","m_fontAsset","m_sharedMaterial",
            "m_fontSize","m_fontSizeMin","m_fontSizeMax","m_enableAutoSizing",
            "m_enableWordWrapping","m_RaycastTarget","m_isRichText"}


def answers(plan):
    # Reuse only the previously approved neural outputs for these exact words.
    by={}
    for row in plan["rows"]:
        key=row["source"].casefold()
        if key not in KEYS:
            continue
        value=m.labels.answer(row,row["answer"])
        if key in by and by[key]!=value:
            raise ValueError("scene-translation-conflict:"+key)
        by[key]=value
    if set(by)!=set(KEYS):
        raise ValueError("scene-required-r27-labels")
    return {source:by[source.casefold()].upper() for source in SOURCES}


def scene_bundle(graph):
    # Addressables location and dependency graph, not ZIP basename guessing.
    matches=[]
    for key in (SCENE,SCENE.lower()):
        if key in graph.string_keys:
            for index in graph.buckets[graph.string_keys[key]]:
                loc=graph.location(index)
                if (loc["internal_id"].replace("\\","/").casefold()==SCENE.casefold()
                    and loc["type"].split(".")[-1]=="SceneInstance"):
                    matches.append(loc)
    unique={x["entry"]:x for x in matches}
    if len(unique)!=1:
        raise ValueError("native-main-menu-location:"+str(list(unique)))
    loc=next(iter(unique.values()))
    dependencies=[]
    for dep in graph.dependencies(loc["entry"]):
        if dep["internal_id"].casefold().endswith(".bundle"):
            rel=local_bundle(dep["internal_id"])
            dependencies.append((dep["entry"],rel))
    # The tagged publisher's dedicated MenuScenes addressable group has one
    # scene. Require the graph to point to its single scene bundle.
    # The group prefix is in a directory component, not the basename.
    # Bind the complete published path; same basenames elsewhere are foreign.
    grouped=[(i,rel) for i,rel in dependencies if rel==SCENE_BUNDLE]
    if len(grouped)!=1:
        raise ValueError("native-menu-bundle-dependency:"+repr(dependencies)[:500])
    index,rel=grouped[0]
    option=graph.options(index)
    if option["use_web_for_local"] or not option["crc"] or option["size"]>MAX:
        raise ValueError("native-menu-bundle-integrity")
    return index,rel,option


def serialized_objects(bundle):
    # Stable identity and exact payload of every serialized object.
    objects={}
    for name,sf in bundle.files.items():
        for ident,obj in getattr(sf,"objects",{}).items():
            key=(str(name),int(ident))
            if key in objects:
                raise ValueError("scene-duplicate-object")
            objects[key]=obj
    if not objects or len(objects)>250000:
        raise ValueError("scene-object-count")
    return objects


def nonserialized_payloads(bundle):
    # Resource streams are not type trees; hash their raw bytes separately.
    result={}
    for name,item in bundle.files.items():
        if getattr(item,"objects",None) is not None:
            continue
        if hasattr(item,"bytes"):
            raw=item.bytes
        elif hasattr(item,"get_bytes"):
            raw=item.get_bytes()
        elif isinstance(item,bytes):
            raw=item
        else:
            raise ValueError("scene-resource-reader:"+type(item).__name__)
        if not isinstance(raw,bytes):
            raise ValueError("scene-resource-bytes")
        result[str(name)]=m.labels.sha(raw)
    return result


def find_targets(trees):
    """Exact, typed TextMeshPro-compatible UI components only."""
    selected={}
    for key,tree in trees.items():
        source=tree.get("m_text")
        if not isinstance(source,str) or source not in SOURCES:
            continue
        if not TMP_FIELDS.issubset(tree):
            raise ValueError("scene-text-not-tmp:"+source)
        for pointer in ("m_GameObject","m_Script","m_fontAsset"):
            value=tree[pointer]
            if not isinstance(value,dict) or type(value.get("m_PathID"))!=int or not value["m_PathID"]:
                raise ValueError("scene-component-pointer:"+source)
        if tree["m_enableAutoSizing"] not in (1,True):
            raise ValueError("scene-native-autosizing-missing:"+source)
        if not 0<float(tree["m_fontSizeMin"])<=float(tree["m_fontSizeMax"])<=200:
            raise ValueError("scene-font-size-range:"+source)
        if source in selected:
            raise ValueError("scene-text-ambiguous:"+source)
        selected[source]=(key,tree)
    if set(selected)!=set(SOURCES):
        raise ValueError("scene-required-native-text:"+repr(sorted(selected)))
    return selected


def load_bundle(raw):
    import UnityPy
    env=UnityPy.load(raw)
    values=[v for v in env.files.values() if hasattr(v,"files") and hasattr(v,"save")]
    if len(values)!=1:
        raise ValueError("scene-unityfs-reader")
    return env,values[0]


def typed_menu(raw,plan):
    env,bundle=load_bundle(raw)
    objects=serialized_objects(bundle)
    before={key:m.labels.sha(obj.get_raw_data()) for key,obj in objects.items()}
    resources=nonserialized_payloads(bundle)
    trees={}
    # Only investigate MonoBehaviour objects whose raw data contains a
    # candidate literal. A string match alone is never an edit authorization.
    hints=[v.encode("utf8") for v in SOURCES]
    with m.legacy_typetrees():
        for key,obj in objects.items():
            if obj.type.name!="MonoBehaviour":
                continue
            data=obj.get_raw_data()
            if not any(h in data for h in hints):
                continue
            tree=obj.read_typetree()
            if isinstance(tree,dict) and isinstance(tree.get("m_text"),str):
                trees[key]=tree
    selected=find_targets(trees)
    approved=answers(plan)
    expected={}
    detail=[]
    for source,(key,tree) in selected.items():
        obj=objects[key]
        # Prove the owner's actual GameObject is a component in this scene.
        owner=tree["m_GameObject"]
        owner_obj=objects.get((key[0],owner["m_PathID"]))
        if owner.get("m_FileID")!=0 or owner_obj is None or owner_obj.type.name!="GameObject":
            raise ValueError("scene-component-owner:"+source)
        with m.legacy_typetrees():
            owner_tree=owner_obj.read_typetree()
        if not isinstance(owner_tree,dict) or not isinstance(owner_tree.get("m_Name"),str):
            raise ValueError("scene-component-owner-name")
        original=obj.get_raw_data()
        after=copy.deepcopy(tree)
        after["m_text"]=approved[source]
        with m.legacy_typetrees():
            if obj.save_typetree(tree)!=original:
                raise ValueError("scene-no-op-roundtrip:"+source)
            obj.save_typetree(after)
        expected[key]=after
        detail.append({"serialized_file":key[0],"path_id":key[1],"owner":owner_tree["m_Name"][:80],
                       "source":source,"answer":approved[source]})
    result=bundle.save(packer="none")
    if not isinstance(result,bytes) or not 0<len(result)<=MAX or result==raw:
        raise ValueError("scene-rebuilt-bundle-size")
    env2,reopened=load_bundle(result)
    after_objects=serialized_objects(reopened)
    if set(before)!=set(after_objects) or nonserialized_payloads(reopened)!=resources:
        raise ValueError("scene-unrelated-resource-drift")
    for key,obj in after_objects.items():
        actual=m.labels.sha(obj.get_raw_data())
        if key not in expected:
            if actual!=before[key]:
                raise ValueError("scene-unrelated-object-drift:"+repr(key))
            continue
        if actual==before[key]:
            raise ValueError("scene-target-unchanged")
        with m.legacy_typetrees():
            value=obj.read_typetree()
        if value!=expected[key]:
            raise ValueError("scene-typed-roundtrip:"+repr(key))
    return result,{"objects":len(objects),"changed_objects":len(expected),
                  "unrelated_objects_unchanged":True,"nonserialized_resources_unchanged":True,
                  "labels":detail,"source_proof":SOURCE_PROOF}


def prepare(root,discovery_path,plan_path,report_path):
    _,plan=m.load_evidence(discovery_path,plan_path,report_path)
    player,changes=m.read_prepared(root)
    _,catalog_raw,catalog_r27=changes[1]
    graph=m.Catalog(catalog_raw)
    index,rel,option=scene_bundle(graph)
    target=changes[1][0].parent.joinpath(*m.relative_parts(rel))
    if target in [x[0] for x in changes] or not m.ordinary(target):
        raise ValueError("scene-resource-scope")
    if not 0<target.stat().st_size<=MAX:
        raise ValueError("scene-original-size")
    raw=target.read_bytes()
    if len(raw)!=option["size"] or m.crc(raw)!=option["crc"]:
        raise ValueError("scene-original-catalog-crc")
    result,proof=typed_menu(raw,plan)
    crc=m.crc(result)
    if not crc:
        raise ValueError("scene-result-crc")
    # Retain the exact R27 localization bundle, and its CRC/size update.
    combined=m.updated_local_catalog(catalog_r27,{index:(len(result),crc)})
    out=root/"scene-candidate"
    out.mkdir()
    for name,data in (("menu.bundle",result),("catalog.json",combined)):
        with (out/name).open("xb") as f:
            f.write(data)
    proof.update({"schema":"unity-r28-scene-v1","bundle":rel,"catalog_entry":index,
                  "original_sha256":m.labels.sha(raw),"translated_sha256":m.labels.sha(result),
                  "original_crc":option["crc"],"translated_crc":crc,
                  "r27_catalog_sha256":m.labels.sha(catalog_r27),
                  "combined_catalog_sha256":m.labels.sha(combined)})
    m.labels.write(out/"receipt.json",proof)
    print("UNITY_R28_SCENE "+json.dumps(proof,ensure_ascii=True),flush=True)


def read_extension(root,changes):
    out=root/"scene-candidate"
    receipt=m.labels.read(m.inside(out,"receipt.json"))
    catalog,old_catalog,r27_catalog=changes[1]
    index,rel,option=scene_bundle(m.Catalog(old_catalog))
    if (receipt.get("schema"),receipt.get("bundle"),receipt.get("catalog_entry"),
        receipt.get("r27_catalog_sha256"),receipt.get("changed_objects"),
        receipt.get("unrelated_objects_unchanged"),receipt.get("nonserialized_resources_unchanged"))!=(
            "unity-r28-scene-v1",rel,index,m.CATALOG_AFTER,3,True,True):
        raise ValueError("scene-receipt")
    target=m.inside(catalog.parent,rel)
    payload=m.inside(out,"menu.bundle")
    candidate_catalog=m.inside(out,"catalog.json")
    if not 0<target.stat().st_size<=MAX or not 0<payload.stat().st_size<=MAX or not 0<candidate_catalog.stat().st_size<=16*1024**2:
        raise ValueError("scene-payload-size")
    old,new=target.read_bytes(),payload.read_bytes()
    combined=candidate_catalog.read_bytes()
    if (len(old),m.crc(old),m.labels.sha(old))!=(option["size"],option["crc"],receipt["original_sha256"]):
        raise ValueError("scene-original-drift")
    if (m.crc(new),m.labels.sha(new))!=(receipt["translated_crc"],receipt["translated_sha256"]):
        raise ValueError("scene-payload-drift")
    if (m.labels.sha(combined)!=receipt["combined_catalog_sha256"]
        or combined!=m.updated_local_catalog(r27_catalog,{index:(len(new),m.crc(new))})):
        raise ValueError("scene-catalog-drift")
    return [changes[0],(target,old,new),(catalog,old_catalog,combined)],receipt


def extend_isolated(root,changes,discovery_path,plan_path,report_path):
    # Parser exit releases file readers before original/translated playback.
    args=[sys.executable,str(Path(__file__).resolve()),str(root.resolve()),
          str(Path(discovery_path).resolve(strict=True)),str(Path(plan_path).resolve(strict=True)),
          str(Path(report_path).resolve(strict=True))]
    subprocess.run(args,check=True,timeout=360,stdin=subprocess.DEVNULL)
    return read_extension(root,changes)


if __name__=="__main__":
    if len(sys.argv)!=5:
        raise SystemExit("scene_route.py ROOT DISCOVERY PLAN REPORT")
    prepare(*(Path(p) for p in sys.argv[1:]))
