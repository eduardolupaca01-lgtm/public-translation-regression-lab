"""Expanded original Daggerfall Unity display-only catalogue candidate.
Only a verified, documented release profile is eligible. Never change an
existing translation file, game binary, save, or master catalogue.
"""
import hashlib,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from unity_pipeline import Queue,valid,controls
from segmented_queue import run_slice
from loose_catalog import profile,encode_table,read_table,DEST,_write_new,PUBLISHED_PINS,SELECTED
from installer import sidecar,operation_lock,canonical
from player import inside,ordinary,digest

# Fixed semantic checks, not fixed answers. No original game code imported.
# Unknown strings, proper names, pronoun fragments, game logic, settings values
# and unreviewed macros remain outside this display-only candidate.
RULES={
 "saveGame":("menu",("guard|salv",)),
 "loadGame":("menu",("carg",)),
 "gameSaved":("notification",("guard|salv",)),
 "gameLoaded":("notification",("carg",)),
 "youHaveNoArrows":("notification",("flecha",)),
 "thingJustDied":("notification",("muri|morir|fallec",)),
 "thisHouseHasNothingOfValue":("notification",("casa","valor|valios","objet|art[ií]cul|cosa|pertenenc|bien","(?:no|ning[uú]n|sin)")),
 "rightHandEquipped":("notification",("mano","derecha")),
 "leftHandEquipped":("notification",("mano","izquierda")),
 "usingRightHand":("notification",("arma","derecha")),
 "usingLeftHand":("notification",("arma","izquierda")),
 "cannotCarryGold":("notification",("oro",)),
 "cannotFloat":("notification",("flot",)),
 "theBodyHasNoTreasure":("notification",("tesoro",)),
 "youAreTooFarAway":("notification",("lejos|distancia",)),
 "youSeeADeadPerson":("notification",("muert|fallec",)),
 "youCollectArrows":("notification",("flecha",)),
 "multipleAssignments":("dialogue",("m[uú]ltipl|varias|varios","asign|tarea|encargo|misi")),
 "mustDistributeBonusPoints":("dialogue",("puntos",)),
 "serviceQuests":("option",("misi[oó]n|tarea|encargo|aventura",)),
 "serviceSell":("option",("vend|venta",)),
 "serviceBanking":("option",("banc",)),
 "serviceIdentify":("option",("identific",)),
 "serviceBuySpells":("option",("compr|adquir","hechiz|conjur")),
 "serviceTraining":("option",("entren|formaci|capacit",)),
 "serviceTeleport":("option",("teleport|teletransport",)),
 "serviceMakeSpells":("option",("hechiz|conjur",)),
 "serviceRepairs":("option",("repar",)),
 "serviceCure":("option",("cur|trat","enfermedad")),
 "potionRecipeFor":("dynamic",("receta","poci[oó]n")),
 "potionRecipeWeight":("dynamic",("peso","kilo")),
 "itemHasBroken":("dynamic",("rot|romp|quebr",)),
 "storeClosed":("dynamic",("tienda|comercio","cerrad|clausurad","abiert|abre|abrir|apertura")),
 "guildClosed":("dynamic",("gremio|hermandad|cofrad[ií]a","cerrad|clausurad","abiert|abre|abrir|apertura")),
}
MACRO=re.compile(r"%(?:d[12]:00|kg|po|s|d)(?![A-Za-z0-9_])")
TOKEN=re.compile(r"\{ia_dfu_([0-9]+)\}")
PLAN="r19-expanded-plan.json"
RECEIPT="r19-expanded-receipt.json"
SCHEMA="ia-unity-r19-expanded-catalog-v1"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def normalize(source):
    if not isinstance(source,str) or not source.strip() or len(source)>100000 or any(c in source for c in "{}\0"):
        raise ValueError("source-shape")
    markers=[]
    def sub(m):
        token="{ia_dfu_"+str(len(markers))+"}";markers.append(m.group());return token
    masked=MACRO.sub(sub,source)
    if "%" in masked:raise ValueError("unknown-dfu-macro")
    return masked,tuple(markers)
# Source-only disambiguation for exact, pinned authored sentences. These are
# English context hints, never prewritten Spanish answers. The original
# game macros, source bytes and control contract remain authoritative.
SOURCE_HINTS={
 "thisHouseHasNothingOfValue":("This house has nothing of value.","There are no valuable objects in this house."),
 "serviceQuests":("Get Quest","Request a mission"),
 "storeClosed":("Store is closed. Open from %d1:00 to %d2:00.","The shop is closed. Opening hours are from %d1:00 to %d2:00."),
 "guildClosed":("Guild is closed. Open from %d1:00 to %d2:00.","The guild is closed. Opening hours are from %d1:00 to %d2:00."),
}
def source_hint(key,source):
    if key not in SOURCE_HINTS:return source
    original,hint=SOURCE_HINTS[key]
    if source!=original:raise ValueError("source-context-mismatch:"+key)
    a,am=normalize(source);b,bm=normalize(hint)
    if am!=bm or controls(a)!=controls(b):raise ValueError("context-control-drift")
    return hint

def source_parts(key,source):
    hint=source_hint(key,source)
    if key!="guildClosed":return (hint,)
    # The first genuine rerun omitted the opening-hours clause when both
    # sentences were submitted in a single prose fragment. Keep both complete
    # authored sentences in separately durable jobs, then reconstruct once.
    first,sep,last=hint.partition(". ")
    if not sep or not last:raise ValueError("schedule-sentence-shape")
    parts=(first+".",last)
    whole,markers=normalize(hint)
    joined,jmarkers=normalize(" ".join(parts))
    if whole!=joined or markers!=jmarkers or normalize(parts[0])[1]:
        raise ValueError("schedule-context-drift")
    return parts

def restore_markers(source,answer):
    masked,markers=normalize(source)
    if not isinstance(answer,str) or "%" in answer or not valid(masked,answer):raise ValueError("structure")
    seen=[]
    def sub(m):
        i=int(m.group(1))
        if i>=len(markers) or i!=len(seen):raise ValueError("macro-order")
        seen.append(i);return markers[i]
    restored=TOKEN.sub(sub,answer)
    if len(seen)!=len(markers) or normalize(restored)!=(answer,markers):raise ValueError("macro-reconstruction")
    return restored
def validate(key,source,answer):
    normalized,markers=normalize(answer)
    if normalize(source)[1]!=markers or restore_markers(source,normalized)!=answer:raise ValueError("macro-invariant")
    if not all(re.search(pattern,answer,re.I) for pattern in RULES[key][1]):raise ValueError("semantic-anchor")
    return answer

def prepare(exe,pins,client,model,on_candidate=None):
    root,source=profile(exe,pins);q=Queue(root);jobs={}
    try:
        for key in RULES:
            if key not in source:raise ValueError("missing-display-key:"+key)
            text=source[key];parts=source_parts(key,text)
            ids=[]
            for index,part in enumerate(parts):
                masked,_=normalize(part)
                context=["dfu-r19-display",key,sha(text.encode("utf8"))]
                if len(parts)>1:context+=["sentence",index]
                ids.append(q.enqueue(json.dumps(context,separators=(",",":")),"en",masked,model=model,priority=0))
            jobs[key]=ids
        for _ in range(3000):
            if run_slice(q,client,model=model)=="idle":break
        answers={};failures={}
        for key,ids in jobs.items():
            try:
                answers_for_parts=[q.get(job) for job in ids]
                if any(x is None for x in answers_for_parts):raise ValueError("translation-incomplete")
                candidate=restore_markers(source[key]," ".join(answers_for_parts))
                if on_candidate is not None:on_candidate(key,candidate)
                answers[key]=validate(key,source[key],candidate)
            except (ValueError,TypeError,KeyError) as error:
                failures[key]=str(error)
        return answers,failures
    finally:q.close()

def make_plan(exe,pins,answers):
    root,source=profile(exe,pins)
    if set(answers)!=set(RULES):raise ValueError("incomplete-catalog")
    for key,answer in answers.items():validate(key,source[key],answer)
    rows={key:answers[key] for key in RULES}
    return {"schema":SCHEMA,"pins":dict(pins),"rows":rows,"payload_sha256":sha(encode_table(rows))}
def verify_plan(exe,plan):
    if not isinstance(plan,dict) or set(plan)!={"schema","pins","rows","payload_sha256"} or plan["schema"]!=SCHEMA:
        raise ValueError("plan-schema")
    if make_plan(exe,plan["pins"],plan["rows"])!=plan:raise ValueError("plan-drift")
    root,_=profile(exe,plan["pins"])
    target=inside(root,DEST.rsplit("/",1)[0],True)/DEST.rsplit("/",1)[1]
    return root,target,encode_table(plan["rows"])
def present(path):return path.exists() or path.is_symlink()
def receipt(plan):
    return canonical({"schema":"ia-unity-r19-expanded-receipt-v1","pins":plan["pins"],"output":plan["payload_sha256"],"target":DEST})
def publish(exe,plan):
    root,target,raw=verify_plan(exe,plan)
    side=sidecar(root,True)
    with operation_lock(side):
        root,target,raw=verify_plan(exe,plan)
        # This candidate is a separate QA route; never replace R15/R18 ownership.
        if any(present(side/name) for name in ("r14-loose-csv.json","r15-pilot-plan.json","r18-mainmenu-plan.json")):
            raise ValueError("prior-pilot-ownership")
        saved=side/PLAN;rec=side/RECEIPT
        expected=receipt(plan)
        if present(rec):
            if not ordinary(rec) or rec.read_bytes()!=expected:raise ValueError("receipt-conflict")
        elif present(target):raise ValueError("foreign-localization")
        if present(saved):
            if not ordinary(saved) or saved.read_bytes()!=canonical(plan):raise ValueError("plan-conflict")
        else:_write_new(saved,canonical(plan))
        if not present(rec):_write_new(rec,expected)
        if present(target):
            if not ordinary(target) or digest(target)!=plan["payload_sha256"]:raise ValueError("foreign-localization")
            return "already-installed"
        _write_new(target,raw)
        if read_table(target)!=plan["rows"]:raise RuntimeError("catalog-roundtrip")
        return "installed"
def restore(exe,plan):
    root,target,_=verify_plan(exe,plan);side=sidecar(root)
    with operation_lock(side):
        root,target,_=verify_plan(exe,plan)
        rec=side/RECEIPT;saved=side/PLAN
        if not ordinary(rec) or rec.read_bytes()!=receipt(plan) or not ordinary(saved) or saved.read_bytes()!=canonical(plan):raise ValueError("receipt-conflict")
        if not present(target):return "not-installed"
        if not ordinary(target) or digest(target)!=plan["payload_sha256"]:raise ValueError("foreign-localization")
        target.unlink();return "restored"
