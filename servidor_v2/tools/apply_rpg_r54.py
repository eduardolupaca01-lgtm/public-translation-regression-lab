#!/usr/bin/env python3
"""R54 on the approved Fix6 Detector1 assembly; no game assets in sources."""
from pathlib import Path
import hashlib,json
import apply_rpg_r51_hybrid as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r54-source-state.json"
PLUGIN="plugin/IATraductora.js"
MAIN="cmd/servidor/main.go"
WORKER="worker/IATraductora.py"
TEST="tests/test_mv_dialogue.js"
OLD="RPG-MVMZ-R50-JA-FIX2-20261206"
BUILD="RPG-MVMZ-R54-JA-20261207"
OLD_SHA="95c83e6462beb0e70ca6486720ac0966f699b5aa9a378a95520c6e78428da2db"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R54_ANCHOR:"+a[:140])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R54_RECEIPT_CHANGED")
        print("R54_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R54_BASE_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    p=source(PLUGIN)
    if sha(p.encode("utf8"))!=OLD_SHA:raise RuntimeError("R54_BASE_PLUGIN_SHA:"+sha(p.encode("utf8")))
    lex=json.loads((root/"tools/r54_rpg_lexicon.json").read_text("utf8"))
    profiles=json.loads((root/"tools/r54_picture_profiles.json").read_text("utf8"))
    helper=(root/"tools/r54_picture_support.js.src").read_text("utf8").replace("__R54_LEXICON__",json.dumps(lex,ensure_ascii=False,separators=(",",":"))).replace("__R54_PROFILES__",json.dumps(profiles,ensure_ascii=False,separators=(",",":")))
    p=once(p,'var BUILD_ID="'+OLD+'";','var BUILD_ID="'+BUILD+'";')
    p=once(p,'function stableDisplay(text,identity){',helper+'\nfunction stableDisplay(text,identity){')
    p=once(p,'    var r50=r50Fixed(text);if(r50!==null)return r50;',
           '    var r54=!identity&&!actorNames[text]?r54Term(text):null;if(r54!==null)return r54;\n    var r50=r50Fixed(text);if(r50!==null)return r50;')
    p=once(p,'function r50RoleLabel(raw){','function r50RoleLabel(raw){\n    var common=r54Role(raw);if(common!==null)return common;')
    p=once(p,'    var role=roleLabel(name);if(role!==null)return role;',
           '    var role=roleLabel(name);if(role!==null)return role;\n    if(identity){var common=r54Role(name);if(common!==null)return common;}')
    p=once(p,'            if(!entry)return null;\n        entry.prefix=dynamic[1];return entry;' if False else '        if(!entry)return null;\n        entry.prefix=dynamic[1];return entry;',
           '        if(!entry)return r54VariablePicture(raw);\n        entry.prefix=dynamic[1];return entry;')
    p=once(p,'        hookBuiltinNameInputScene();hookNativeSurface();hookR22Commands();hookR24DTextPicture();hookAuthoredMZ();hookRemNative();',
           '        hookBuiltinNameInputScene();hookNativeSurface();hookR22Commands();hookR24DTextPicture();hookAuthoredMZ();r54InstallPictures();hookRemNative();')
    p=once(p,'        r52Stats:r52Stats,r52PlainMessage:r52PlainMessage,','        r54Stats:r54Stats,r54Term:r54Term,r54Role:r54Role,r54Rects:r54PictureRects,r54Paint:r54Paint,r54VerifyGroup:r54VerifyGroup,r54VariablePicture:r54VariablePicture,\n        r52Stats:r52Stats,r52PlainMessage:r52PlainMessage,')
    # Extend the common RPG-only worker vocabulary; do not change native
    # model/validation profiles of WEB, Flash, Unity, Godot or other routes.
    shared=dict(lex["terms"])
    for role,forms in lex["nouns"].items():
        shared[role]=forms[0][0].upper()+forms[0][1:]
        for suffix in ("達","たち"):shared[role+suffix]=forms[1][0].upper()+forms[1][1:]
    w=source(WORKER)
    grammar=r'''
R54_ROLE_NOUNS=__R54_NOUNS__
def r54_role_label(raw):
    if not isinstance(raw,str) or len(raw)>100 or re.search(r"[\r\n\\\x1b<>{}\[\]]",raw):return None
    m=re.fullmatch(r"(若い|年老いた|謎の)?(.+?)(達|たち)?(?:[ \u3000]*([A-ZＡ-Ｚ]))?",raw)
    if not m or m[2] not in R54_ROLE_NOUNS:return None
    value=R54_ROLE_NOUNS[m[2]][bool(m[3])]
    if m[1]=="若い":value+=" jóvenes" if m[3] else " joven"
    if m[1]=="年老いた":value+=" mayores" if m[3] else " mayor"
    if m[1]=="謎の":
        female=m[2].startswith(("女","女性"))
        value+=(" misteriosas" if female else " misteriosos") if m[3] else (" misteriosa" if female else " misterioso")
    if m[4]:value+=" "+unicodedata.normalize("NFKC",m[4])
    return value[0].upper()+value[1:]
'''.replace("__R54_NOUNS__",repr(lex["nouns"]))
    w=once(w,'def r50_playthrough(original):','R50_LEXICON["terms"].update('+repr(shared)+')\n'+grammar+'\ndef r50_playthrough(original):')
    w=once(w,'    if original in R50_LEXICON["terms"]:return R50_LEXICON["terms"][original]',
        '    if original in R50_LEXICON["terms"]:return R50_LEXICON["terms"][original]\n    role=r54_role_label(original)\n    if role is not None:return role')
    main=once(once(source(MAIN),'installerBuildID="'+OLD+'"','installerBuildID="'+BUILD+'"'),
        'packageBuildID="RPG-MVMZ-R51-FIX6-DETECTOR1-MULTIENGINE-20261207"','packageBuildID="RPG-MVMZ-R54-MULTIENGINE-20261207"')
    t=source(TEST)
    t=once(t,'includes("'+OLD+'"),"F10 reports the actual R50 Fix2 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R54 plugin build"')
    t=once(t,'    await testR50Fix2OrdinaryMessage();\n    await testR50Fix1BattlePictureAndOrnaments();','    await testR54PictureAndJapaneseRoles();\n    await testR50Fix2OrdinaryMessage();\n    await testR50Fix1BattlePictureAndOrnaments();')
    t=once(t,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-fix2')",
        (root/"tools/r54_picture_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r54'){await testR54PictureAndJapaneseRoles();return;}\n    if(process.argv.slice(2).join(' ')==='--r50-fix2')")
    # The hybrid owner marker carries the packaged MV/MZ plugin hash,
    # although that plugin is not installed there. Allow only the known
    # previous marker while updating its own verified worker transaction.
    upgrade="cmd/servidor/rpg_hybrid_upgrade.go"
    u=source(upgrade)
    u=once(u,'owner.PluginSHA!=pkg.manifest.Files["IATraductora.js"]{return hybridErr("PROPIEDAD_NO_VERIFICADA")}',
        '(owner.PluginSHA!=pkg.manifest.Files["IATraductora.js"]&&owner.PluginSHA!="'+OLD_SHA+'"){return hybridErr("PROPIEDAD_NO_VERIFICADA")}')
    u=once(u,' if owner.WorkerSHA!=t.To.Worker{\n  old,e:=hybridRead(ownerFile,4096);',
        ' if owner.WorkerSHA!=t.To.Worker||owner.PluginSHA!=pkg.manifest.Files["IATraductora.js"]{\n  old,e:=hybridRead(ownerFile,4096);')
    u=once(u,'  owner.WorkerSHA=t.To.Worker;next,_:=json.MarshalIndent(owner,"","  ")','  owner.WorkerSHA=t.To.Worker;owner.PluginSHA=pkg.manifest.Files["IATraductora.js"];next,_:=json.MarshalIndent(owner,"","  ")')
    ht="cmd/servidor/rpg_hybrid_r51_test.go"
    htcode=source(ht)
    htcode=once(htcode,'owner.WorkerSHA=hash(previousWorker);marker,_:=json.Marshal(owner);',
        'owner.WorkerSHA=hash(previousWorker);owner.PluginSHA="'+OLD_SHA+'";marker,_:=json.Marshal(owner);')
    htcode=once(htcode,' if hashMustRead(hybridWorker(root))!=pkg.manifest.Files["IATraductora.exe"]{t.Fatal("worker not upgraded")}',
        ' if hashMustRead(hybridWorker(root))!=pkg.manifest.Files["IATraductora.exe"]{t.Fatal("worker not upgraded")}\n if current,e:=iaReadOwner(ownerFile);e!=nil||current.PluginSHA!=pkg.manifest.Files["IATraductora.js"]{t.Fatal("prior package plugin marker not upgraded",e)}')
    # Fail at source composition rather than wasting a model/package job.
    compile(w,WORKER,"exec")
    updates={PLUGIN:p,MAIN:main,WORKER:w,TEST:t,upgrade:u,ht:htcode}
    extra={"tools/apply_rpg_r54.py","tools/r54_rpg_lexicon.json","tools/r54_picture_profiles.json","tools/r54_picture_support.js.src","tools/r54_picture_tests.js.src","tests/test_r54_worker.py","tools/probe_r54_picture_canvas.py","tools/probe_rpg_r49_package.py","docs/RPG_R54_JAPANESE.md"}
    for file in extra:
        if not (root/file).is_file():raise RuntimeError("R54_SOURCE_MISSING:"+file)
    for file,value in updates.items():(root/file).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({file:sha((root/file).read_bytes()) for file in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R54_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
