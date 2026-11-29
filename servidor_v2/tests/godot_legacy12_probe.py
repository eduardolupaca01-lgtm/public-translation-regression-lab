"""Native Godot 1.x/2.x pilot with authenticated local file mailbox.

No installation in actual games and no release builds. The earliest native
Label setter stores translated text, unlike 3.x. This fixture explicitly
marks display-only labels and uses the existing GodotService memory logic.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"worker"))
from godot_runtime import GodotService
from godot_legacy_runtime import LegacyMailbox

BRIDGE=BASE/"cmd/servidor/godot_assets/bridge_legacy12.gd"
ASSETS={
    "1.0":("Godot_v1.0_stable_x11.64.zip",9340129,"f5d52f0123bf9aa6d62cd2e1fcf140abe1495f2346be83c23b3309b8bff46c0c"),
    "1.1":("Godot_v1.1_stable_x11_portable.64.zip",9914211,"d617a52219af4df5510c4957e94a3243afc31ca0895a17f25a8f5a11061eda59"),
    "2.0":("Godot_v2.0_stable_x11.64.zip",12427183,None),
    "2.1.6":("Godot_v2.1.6-stable_x11.64.zip",17646255,None),
}
SCHEMA="ia-godot-legacy-mailbox-v1"
SIDE="IA Traductora Godot"
PAIRS={
    "Thank you for your help.":"Gracias por tu ayuda.",
    "おはようございます。":"Buenos días.",
    "Next scene":"Siguiente escena",
}
SCRIPT='''extends SceneTree

var bridge=null
var en=null
var ja=null
var protected_text=null
var untouched=null
var existing=null
var input=null
var button=null
var original_catalog=null
var stage=0
var deadline=0
var clicks=0

# Godot 1.0 uses MainLoop.init/idle, later releases use underscored
# callbacks. Both entrypoints delegate to the same guarded fixture.
func init():
    _start_fixture()

func _initialize():
    _start_fixture()

func iteration(delta):
    return false

func _iteration(delta):
    return false

func idle(delta):
    return _advance()

func _idle(delta):
    return _advance()

func finish():
    pass

func _finalize():
    pass

func make_label(s,y,marked):
    var n=Label.new()
    n.set_text(s)
    n.set_pos(Vector2(10,y))
    n.set_size(Vector2(500,30))
    if marked:
        n.set_meta("ia_legacy_display_only",true)
    get_root().add_child(n)
    return n

func receipt(value):
    var f=File.new()
    if f.open(OS.get_environment("IA_GODOT_LEGACY_RECEIPT"),File.WRITE)==OK:
        f.store_string(value)
        f.close()

func fail(reason):
    print("GODOT_LEGACY_FAILURE "+reason)
    receipt("FAIL:"+reason)
    stage=99
    quit()

func _start_fixture():
    if bridge!=null:
        return
    print("GODOT_LEGACY_START_FIXTURE")
    TranslationServer.set_locale("en")
    original_catalog=Translation.new()
    original_catalog.set_locale("en")
    original_catalog.add_message("Already localized","Texto ya traducido")
    TranslationServer.add_translation(original_catalog)
    en=make_label("Thank you for your help.",20,true)
    ja=make_label("おはようございます。",50,true)
    protected_text=make_label("Hello %s",80,true)
    untouched=make_label("Unmarked display",110,false)
    existing=make_label("Already localized",140,false)
    input=LineEdit.new()
    input.set_text("Player name")
    get_root().add_child(input)
    button=Button.new()
    button.set_text("Continue please")
    button.connect("pressed",self,"button_pressed")
    get_root().add_child(button)
    print("GODOT_LEGACY_ORIGINAL_CONTROLS_READY")
    print("GODOT_LEGACY_BRIDGE_LOAD_BEGIN")
    var adapter=load("res://bridge.gd")
    if adapter==null:
        fail("bridge resource missing")
        return
    print("GODOT_LEGACY_BRIDGE_LOAD_RETURNED")
    if not adapter.can_instance():
        fail("bridge script cannot instance")
        return
    bridge=adapter.new()
    if bridge==null:
        fail("bridge instance missing")
        return
    print("GODOT_LEGACY_BRIDGE_INSTANCE_READY")
    get_root().add_child(bridge)
    deadline=OS.get_ticks_msec()+20000
    print("GODOT_LEGACY_FIXTURE_READY")

func button_pressed():
    clicks+=1

func native_layout(n,s):
    var ref=Label.new()
    ref.set_message_translation(false)
    ref.set_text(s)
    get_root().add_child(ref)
    ref.hide()
    var count=ref.get_total_character_count()
    ref.queue_free()
    return n.get_total_character_count()==count

func request_f10(value):
    # A real window-system key press/release is injected by the isolated
    # Xvfb harness. Viewport.input() alone does not reset the old tree's
    # input_handled flag and cannot prove that a second physical F10 works.
    var f=File.new()
    if f.open(OS.get_environment("IA_GODOT_LEGACY_KEYS"),File.WRITE)!=OK:
        fail("key request could not be written")
        return
    f.store_string(value)
    f.close()

func _advance():
    if bridge==null or stage==99:
        return false
    if OS.get_ticks_msec()>deadline:
        fail("deadline phase="+bridge.phase+" accepted="+str(bridge.accepted)+" applied="+str(bridge.applied))
        return false
    if OS.get_environment("IA_GODOT_LEGACY_MISSING")=="1":
        if bridge.connected or bridge.phase!="Motor no disponible" or en.get_text()!="Thank you for your help." or ja.get_text()!="おはようございます。":
            fail("missing worker changed original")
        else:
            receipt("GODOT_LEGACY_MISSING_PASS")
            print("GODOT_LEGACY_MISSING_PASS")
            stage=99
            quit()
        return false
    if stage==0:
        if en.get_text()!="Gracias por tu ayuda." or ja.get_text()!="Buenos días.":
            return false
        if not native_layout(en,"Gracias por tu ayuda.") or not native_layout(ja,"Buenos días."):
            fail("native layout")
            return false
        if existing.get_text()!="Texto ya traducido" or protected_text.get_text()!="Hello %s" or untouched.get_text()!="Unmarked display" or input.get_text()!="Player name" or button.get_text()!="Continue please":
            fail("protected controls or existing translation")
            return false
        button.emit_signal("pressed")
        if clicks!=1:
            fail("original button signal")
            return false
        # Exercise a stale ID in the real production scan, not a mock
        # dictionary. A removed entry must not interrupt the next item.
        bridge.ui_walk=[-1,en.get_instance_ID()]
        bridge.ui_cursor=0
        bridge._scan()
        if bridge.ui_cursor!=2 or en.get_text()!="Gracias por tu ayuda.":
            fail("stale surface index interrupted scanning")
            return false
        print("GODOT_FIX33_STALE_INDEX_PASS")
        en.set_text("Next scene")
        stage=1
        return false
    if stage==1:
        if en.get_text()!="Siguiente escena":
            return false
        if not native_layout(en,"Siguiente escena"):
            fail("dynamic native layout")
            return false
        request_f10("open")
        stage=2
        return false
    if stage==2:
        if not bridge.expanded:
            return false
        if bridge.rows.size()!=5:
            fail("F10 expansion")
            return false
        for i in range(1,5):
            if not bridge.rows[i].is_visible() or bridge.rows[i].get_pos().y<=bridge.rows[i-1].get_pos().y:
                fail("F10 vertical layout")
                return false
        request_f10("close")
        stage=3
        return false
    if stage==3:
        if bridge.expanded:
            return false
        if bridge.rows[1].is_visible():
            fail("F10 collapse")
            return false
        receipt("GODOT_LEGACY_NATIVE_PASS")
        print("GODOT_LEGACY_NATIVE_PASS")
        stage=99
        quit()
    return false
'''

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def download(version,work):
    name,size,pin=ASSETS[version]
    archive=work/name
    url="https://github.com/godotengine/godot-builds/releases/download/"+version+"-stable/"+name
    subprocess.run(["curl","--fail","-LsS","--retry","2","--max-time","180",url,"-o",str(archive)],check=True)
    if archive.stat().st_size!=size or (pin and sha(archive)!=pin):
        raise RuntimeError("Official legacy asset size/hash differs")
    print("GODOT_LEGACY_SDK",version,sha(archive),"upstream SHA256" if pin else "official HTTPS asset, no upstream digest",flush=True)
    binary=work/"godot-legacy"
    with zipfile.ZipFile(archive) as z:
        choices=[x for x in z.infolist() if not x.is_dir() and "x11" in Path(x.filename).name.lower() and "64" in Path(x.filename).name and Path(x.filename).suffix!=".txt"]
        if len(choices)!=1:raise RuntimeError("Original X11 archive layout differs: "+repr([x.filename for x in choices]))
        with z.open(choices[0]) as src,binary.open("xb") as dst:shutil.copyfileobj(src,dst)
    binary.chmod(0o700)
    deps=subprocess.run(["ldd",str(binary)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=15)
    missing=[line.strip() for line in deps.stdout.splitlines() if "=> not found" in line]
    if deps.returncode or missing:
        raise RuntimeError("Official legacy runtime missing shared libraries: "+repr(missing))
    # 1.x --version is not universal. Official asset identity is verified
    # by exact URL/size (and checksum if published); log engine help.
    import re
    identity=re.compile(r"\bGodot(?: Engine)?\s+v?"+re.escape(version)+r"\.stable(?:\b|\.)",re.I)
    for option in ("-h","-help"):
        probe=subprocess.run([str(binary),option],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
        help_text=probe.stdout.decode("utf8","replace")
        print("GODOT_LEGACY_ENGINE_HELP",option,"exit",probe.returncode,help_text[:4000],flush=True)
        if identity.search(help_text) and "-script" in help_text:
            return binary
    deps=subprocess.run(["ldd",str(binary)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=15)
    print("GODOT_LEGACY_SHARED_LIBRARIES",deps.stdout[:4000],flush=True)
    raise RuntimeError("Original legacy engine identity differs or required libraries are unavailable")

class FixtureModel:
    def __init__(self):self.calls=[]
    def translate(self,lang,source):
        self.calls.append((lang,source))
        return PAIRS.get(source,source)

def atomic_json(path,data):
    tmp=path.with_suffix(".tmp")
    with tmp.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)

def run_case(binary,root,work,tag,cold=False,missing=False,invalid_session=None,stress=False):
    if invalid_session is not None and not missing:
        raise ValueError("Invalid-session test must expect fail-open")
    side=root/SIDE
    side.mkdir(exist_ok=True)
    mailbox=side/("session-"+secrets.token_hex(16))
    token=secrets.token_hex(32)
    receipt=work/(tag+".receipt")
    log=work/(tag+".log")
    keys=work/(tag+".keys")
    key_count=0
    fmodel=FixtureModel()
    service=protocol=None
    seq=0
    if not missing:
        service=GodotService(side,"legacy-qa-model",fmodel,lambda *args:None)
        protocol=LegacyMailbox(side,service)
        mailbox,token=protocol.folder,protocol.token
        if (mailbox/"session.json").read_bytes().endswith(b"\n"):
            raise RuntimeError("Legacy EOF regression needs an unterminated JSON line")
    elif invalid_session is not None:
        mailbox.mkdir()
        (mailbox/"session.json").write_bytes(invalid_session)
    has_mailbox=not missing or invalid_session is not None
    env=dict(os.environ,IA_GODOT_LEGACY_MAILBOX=str(mailbox) if has_mailbox else "",IA_GODOT_LEGACY_TOKEN=token if has_mailbox else "",
             IA_GODOT_LEGACY_RECEIPT=str(receipt),IA_GODOT_LEGACY_MISSING="1" if missing else "0",
             IA_GODOT_LEGACY_KEYS=str(keys),IA_GODOT_FIX31_STRESS="1" if stress else "0",LIBGL_ALWAYS_SOFTWARE="1",GALLIUM_DRIVER="llvmpipe",LP_NUM_THREADS="2")
    command=[str(binary),"-path",str(root),"-lang","en","-v","-w","-r","1024x576","-script","res://probe.gd"]
    try:
        with log.open("wb") as out:
            proc=subprocess.Popen(["stdbuf","-oL","-eL"]+command,cwd=root,env=env,stdout=out,stderr=subprocess.STDOUT)
            try:
                end=time.monotonic()+(180 if stress else 40)
                while proc.poll() is None and time.monotonic()<end:
                    if keys.is_file():
                        key=keys.read_text("utf8")
                        if key in ("open","close"):
                            expected="open" if key_count==0 else "close" if key_count==1 else ""
                            if missing or key!=expected:
                                raise RuntimeError("Unexpected physical F10 request")
                            window=subprocess.run(["xdotool","search","--onlyvisible","--pid",str(proc.pid)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=5)
                            if window.returncode!=0:
                                window=subprocess.run(["xdotool","search","--onlyvisible","--name","Legacy source laboratory"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=5)
                            ids=window.stdout.split()
                            if len(ids)!=1 or not ids[0].isdigit():
                                raise RuntimeError("Cannot uniquely identify original legacy game window")
                            subprocess.run(["xdotool","windowfocus","--sync",ids[0]],check=True,timeout=5)
                            keys.unlink()
                            subprocess.run(["xdotool","key","--clearmodifiers","F10"],check=True,timeout=5)
                            key_count+=1
                            print("GODOT_LEGACY_PHYSICAL_F10",key,flush=True)
                    if protocol is not None:
                        protocol.serve_one(allowed=PAIRS)
                        seq=protocol.seq
                    time.sleep(.025)
                if proc.poll() is None:
                    raise RuntimeError("legacy native deadline")
                code=proc.returncode
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
        if code==-11 and seq==0 and not receipt.exists():
            # Reproduce only a pre-request native crash. This diagnostic
            # never replaces the failed original run or marks it green.
            print("GODOT_LEGACY_NATIVE_CRASH_BACKTRACE_BEGIN",flush=True)
            try:
                debug=subprocess.run(["gdb","--batch","--return-child-result","-ex","set pagination off","-ex","set disable-randomization off","-ex","run","-ex","thread apply all bt 18","--args"]+command,cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
                print(debug.stdout.decode("utf8","replace")[-18000:],flush=True)
            except subprocess.TimeoutExpired as error:
                print((error.stdout or b"").decode("utf8","replace")[-18000:],flush=True)
                print("GODOT_LEGACY_BACKTRACE_TIMEOUT",flush=True)
            print("GODOT_LEGACY_NATIVE_CRASH_BACKTRACE_END",flush=True)
    finally:
        if service is not None:
            stats=service.stats()
            service.close()
        print(log.read_text("utf8",errors="replace")[-10000:],flush=True)
        if protocol is not None:protocol.close()
        elif mailbox.exists():shutil.rmtree(mailbox)
    wanted="GODOT_LEGACY_MISSING_PASS" if missing else "GODOT_LEGACY_NATIVE_PASS"
    result=receipt.read_text("utf8") if receipt.is_file() else ""
    output=log.read_text("utf8",errors="replace")
    # Early Godot 1.x prints invalid calls as ERROR rather than SCRIPT ERROR.
    if code!=0 or result!=wanted or "SCRIPT ERROR" in output or "Parse Error" in output or "GODOT_LEGACY_FAILURE" in output or "Invalid call." in output:
        raise RuntimeError(f"{tag} exit={code} receipt={result}")
    if stress and "GODOT_FIX31_100000_LEGACY_NATIVE_PASS" not in output:
        raise RuntimeError("Missing actual 100000-node legacy regression")
    if not missing:
        if "GODOT_FIX33_STALE_INDEX_PASS" not in output:
            raise RuntimeError("Missing legacy stale-index regression")
        calls={"en":2,"ja":1} if cold else {"en":0,"ja":0}
        if stats["model_calls"]!=calls or stats["cache_hits"]!=(0 if cold else 3) or seq!=3 or key_count!=2:
            raise RuntimeError("legacy model/cache counts differ: "+repr(stats))
        db=side/"memory-v1.sqlite3"
        if any((side/(db.name+s)).exists() for s in ("-wal","-shm","-journal")):raise RuntimeError("legacy memory not portable")
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
            if dict(conn.execute("SELECT source,target FROM memory"))!=PAIRS:raise RuntimeError("legacy exact cache differs")
    print(tag,wanted,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=ASSETS,required=True)
    p.add_argument("--catalogue-dir",type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="godot-legacy12-native-") as temp:
        work=Path(temp)
        binary=download(a.version,work)
        root=work/"project";root.mkdir()
        (root/"engine.cfg").write_text('[application]\nname="Legacy source laboratory"\n[display]\nwidth=1024\nheight=576\n[locale]\ntest="en"\n',encoding="utf8")
        script=SCRIPT
        if a.catalogue_dir is not None:
            from godot_fix31_old_stress import legacy_script
            script=legacy_script(SCRIPT)
            (root/"qa-catalogues").mkdir()
        (root/"probe.gd").write_text(script,encoding="utf8")
        shutil.copyfile(BRIDGE,root/"bridge.gd")
        hashes={p.name:sha(p) for p in root.iterdir() if p.is_file()}
        run_case(binary,root,work,"cold",cold=True,stress=a.catalogue_dir is not None)
        if a.catalogue_dir is not None:
            from godot_fix31_old_stress import copy_catalogues
            copy_catalogues(root,a.catalogue_dir,extension=".xl")
        run_case(binary,root,work,"warm")
        db=root/SIDE/"memory-v1.sqlite3"
        before=sha(db)
        moved=work/"moved";shutil.copytree(root,moved)
        if sha(moved/SIDE/db.name)!=before:raise RuntimeError("legacy memory relocation mismatch")
        run_case(binary,moved,work,"relocated")
        run_case(binary,root,work,"missing",missing=True)
        # Exercise the original 1.0 empty-JSON crash and reject damaged
        # session data without attempting inference or modifying memory.
        run_case(binary,root,work,"empty-session",missing=True,invalid_session=b"")
        run_case(binary,root,work,"truncated-session",missing=True,invalid_session=b'{"schema":')
        if sha(db)!=before:raise RuntimeError("missing or invalid session changed memory")
        for folder in (root,moved):
            if any(sha(folder/n)!=h for n,h in hashes.items()):raise RuntimeError("original legacy source changed")
        print("GODOT_LEGACY12_NATIVE_PILOT_PASS",a.version,flush=True)
if __name__=="__main__":main()
