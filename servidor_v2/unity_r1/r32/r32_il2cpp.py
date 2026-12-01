"""Verified local contextual installer, separate durable journal, no game launch."""
import contextlib,os,subprocess,sys,tempfile
from pathlib import Path
import r32_approval as a
import r32_transaction as t
import r29_il2cpp as old
import r30_translate as trans
import r32_memory as memory
from player import ordinary,inside,digest
from r32_errors import parser_code
from installer import sidecar,operation_lock
from closed_game import ensure_closed

def approval_sha(doc):return a.labels.sha(a.labels.encode(doc))

def verify_model_identity(package_hash,file_hash,doc):
    """The R15 identity hashes the whole 16-file manifest; R27/R30 pin
    the English model.bin. Both independent checks are mandatory."""
    if package_hash!=old.pilot.MODEL_PIN:
        raise ValueError("UNITY_R32_MODEL_PACKAGE_PIN")
    baseline=doc["base"]["plan"]["model_sha256"]
    contextual=doc["plan"]["model_sha256"]
    if baseline!=contextual:
        raise ValueError("UNITY_R32_MODEL_PLAN_PIN")
    if file_hash!=baseline:
        raise ValueError("UNITY_R32_MODEL_FILE_PIN")
    # Preserve the old R29 persistent queue identity, not a new namespace.
    return "r15-file-"+package_hash

@contextlib.contextmanager
def verified_context_client(source,doc,extract=None,factory=None):
    if extract is None:extract=old.pilot.extract_models
    if factory is None:factory=old.translate_labels.NeuralClient
    with tempfile.TemporaryDirectory(prefix="unity-r32-opus-") as d:
        engine=Path(d)/"engine"
        try:
            package_hash=extract(Path(source),engine,None,payload_pin=old.pilot.PAYLOAD_PIN)
        except Exception:
            raise ValueError("UNITY_R32_MODEL_EXTRACT") from None
        try:
            file_hash=digest(inside(engine,"models/opus_en_es/model.bin"))
        except (OSError,ValueError):
            raise ValueError("UNITY_R32_MODEL_FILE_PIN") from None
        model=verify_model_identity(package_hash,file_hash,doc)
        try:
            client=factory(engine)
        except Exception:
            raise ValueError("UNITY_R32_MODEL_CLIENT") from None
        yield client,model

def select_context_memory(doc,live):
    # Exact historical native approval, not a replacement plan supplied by
    # an arbitrary game or a freshly generated variant.
    try:
        a.validate(doc)
        if a.PLAN_PIN!=memory.PLAN_PIN:raise ValueError("r32-memory-plan-pin")
        return memory.compare(doc["plan"]["rows"],live,a.extended.check_answer)
    except (ValueError,TypeError,KeyError):
        raise ValueError("UNITY_R32_CONTEXT_NEURAL_OUTPUT") from None

def classify(actual,base,prior_owned,current_owned):
    if prior_owned:
        try:prior=old.t.state_hashes(actual,base["inventory"],a.previous.TARGETS,True)
        except ValueError:prior=None
        if prior in ("installed","pending"):return "legacy"
    return t.state_hashes(actual,base["inventory"],a.TARGETS,current_owned)

def status(exe,doc):
    root=old.registered(exe,doc["base"])
    side=old.pilot.owned_side(root)
    prior_owned=side is not None and t.present(side/old.t.CACHE)
    owned=side is not None and t.present(side/t.CACHE)
    if prior_owned:old.t.check_cache(side/old.t.CACHE,a.previous.TARGETS,old.approval_sha(doc["base"]))
    if owned:
        receipt=t.check_cache(side/t.CACHE,a.TARGETS,approval_sha(doc))
        if "context_memory" in receipt:
            memory.validate(receipt["context_memory"],doc["plan"]["rows"])
    return classify(t.inventory(root),doc["base"],prior_owned,owned)

def prepare_local(exe,out,doc):
    root=old.registered(exe,doc["base"])
    if t.inventory(root)!=doc["base"]["inventory"] or not ordinary(out,True) or list(out.iterdir()):
        raise ValueError("r32-candidate-preflight")
    base=out/"baseline";base.mkdir();old.prepare_local(exe,base,doc["base"])
    ext=out/"extended";ext.mkdir()
    a.extended.build(exe,ext,doc["discovery"],doc["plan"],doc["base"]["plan"],
                     (base/"02-new.bin").read_bytes())
    if a.labels.read(inside(ext,"proof.json"))!=a.PROOF:raise ValueError("r32-local-proof")
    sources=[ext/"00.bundle",base/"01-new.bin",ext/"catalog.json"]
    for i,((_,(_,pin)),p) in enumerate(zip(a.TARGETS.items(),sources,strict=True)):
        raw=t.file(p).read_bytes()
        if t.sha(raw)!=pin:raise ValueError("r32-candidate-pin")
        with (out/("%02d-new.bin"%i)).open("xb") as stream:stream.write(raw)

def prepare_child(exe,out):
    args=([sys.executable] if getattr(sys,"frozen",False)
          else [sys.executable,str(Path(__file__).with_name("entry.py"))])
    args+=["--r32-build","--exe",str(exe),"--out",str(out)]
    kw={"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {}
    # The same frozen worker owns this parser child. Its only public error
    # is a fixed marker. Retain no raw stderr or private file paths.
    with tempfile.TemporaryFile() as diagnostic:
        try:
            result=subprocess.run(args,check=False,timeout=600,stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL,stderr=diagnostic,**kw)
        except subprocess.TimeoutExpired:
            raise RuntimeError("UNITY_R32_PARSER_TIMEOUT") from None
        except OSError:
            raise RuntimeError("UNITY_R32_PARSER_EXIT") from None
        if result.returncode:
            diagnostic.seek(0)
            raise RuntimeError(parser_code(diagnostic.read(16384).decode("utf8",errors="replace")))

def install(exe,source,doc,closed=ensure_closed,client_factory=verified_context_client,build=prepare_child):
    exe=Path(exe).absolute();root=old.registered(exe,doc["base"]);closed(exe)
    if status(exe,doc) not in ("available","installed","pending","restored"):raise ValueError("r32-restore-legacy-first")
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe);current=status(exe,doc);cache=side/t.CACHE
        if current not in ("available","installed","pending","restored"):raise ValueError("r32-profile-held")
        if current=="available":
            with client_factory(source,doc) as (client,model):
                # The context factory already validated the individual
                # model.bin hash. Here the identifier is the aggregate pin.
                if model!="r15-file-"+old.pilot.MODEL_PIN:
                    raise ValueError("UNITY_R32_MODEL_PACKAGE_PIN")
                counted=old.translate_labels.Counted(client)
                try:
                    rows=old.translate_labels.prepare(root,doc["base"]["discovery"],counted,"r29-il2cpp-"+model)
                except Exception:
                    raise ValueError("UNITY_R32_BASELINE_INFERENCE") from None
                if rows!=doc["base"]["plan"]["rows"]:raise ValueError("UNITY_R32_BASELINE_NEURAL_OUTPUT")
                try:
                    new,_=trans.prepare(root,doc["discovery"],counted,"r30-surfaces-"+doc["plan"]["model_sha256"])
                except Exception:
                    raise ValueError("UNITY_R32_CONTEXT_INFERENCE") from None
                # Fresh inference must still return all valid rows. The
                # exact R30 native-approved memory determines installed bytes;
                # differing fresh answers remain audit evidence, not installs.
                audit=select_context_memory(doc,new)
                calls=counted.calls
            closed(exe)
            with tempfile.TemporaryDirectory(prefix="r32-parser-") as d:
                out=Path(d);build(exe,out);closed(exe)
                if t.inventory(root)!=doc["base"]["inventory"]:raise ValueError("UNITY_R32_PREPUBLISH_DRIFT")
                try:t.publish_cache(root,side,a.TARGETS,out,approval_sha(doc),calls,audit)
                except Exception:raise RuntimeError("UNITY_R32_JOURNAL") from None
        try:
            return t.transition(root,cache,doc["base"]["inventory"],a.TARGETS,approval_sha(doc),True,lambda:closed(exe))
        except Exception as exc:
            if str(exc)=="UNITY_R15_CLOSE_GAME_FIRST":raise
            raise RuntimeError("UNITY_R32_TRANSITION") from None

def restore(exe,doc,closed=ensure_closed):
    exe=Path(exe).absolute();root=old.registered(exe,doc["base"]);closed(exe)
    if status(exe,doc)=="legacy":
        old.restore(exe,doc["base"],closed=closed)
        result=status(exe,doc)
        if result not in ("available","restored"):raise ValueError("r32-legacy-restore-drift")
        return result
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe,doc) not in ("installed","pending","restored"):raise ValueError("r32-restore-held")
        return t.transition(root,side/t.CACHE,doc["base"]["inventory"],a.TARGETS,approval_sha(doc),False,lambda:closed(exe))
