"""R32 exact public-fixture memory selection and independent inference audit.

Fresh model results are not automatically native-approved translations.
The installer reconstructs only the previously approved R30 plan. This
module records exact per-row differences without publishing game text.
"""
import hashlib,re
PLAN_PIN="77c809add9c5b0ca84cb93741f967749c6633ff3c0adc04b86ee0b1888654fb7"
ROLES=("warning","pause-title","pause-message","back","back-title","back-warning",
       "customization","ingredients","recipes")
SHA=re.compile(r"[0-9a-f]{64}\Z")

def hash_answer(value):
    if not isinstance(value,str) or not value.strip() or len(value)>600:
        raise ValueError("r32-memory-answer")
    return hashlib.sha256(value.encode("utf8")).hexdigest()

def role_order(rows):
    if not isinstance(rows,list) or len(rows)!=len(ROLES) or not all(isinstance(r,dict) for r in rows):
        raise ValueError("r32-memory-rows")
    if tuple(r.get("role") for r in rows)!=ROLES:raise ValueError("r32-memory-roles")
    return rows

def validate(value,approved_rows=None):
    fields={"schema","approved_plan_sha256","selection","mode","rows",
            "matching_rows","different_rows","divergent_answers_installed"}
    if not isinstance(value,dict) or set(value)!=fields:
        raise ValueError("r32-memory-receipt")
    if (value["schema"],value["approved_plan_sha256"],value["selection"])!=(
            "unity-r32-context-memory-v1",PLAN_PIN,"previous-native-verified-r30-plan"):
        raise ValueError("r32-memory-provenance")
    if value["divergent_answers_installed"] is not False:
        raise ValueError("r32-memory-unapproved-install")
    rows=role_order(value["rows"])
    if approved_rows is not None:role_order(approved_rows)
    different=[]
    for index,row in enumerate(rows):
        if set(row)!={"role","approved_sha256","live_sha256","equal"}:
            raise ValueError("r32-memory-audit-row")
        before,after=row["approved_sha256"],row["live_sha256"]
        if not all(isinstance(s,str) and SHA.fullmatch(s) for s in (before,after)):
            raise ValueError("r32-memory-audit-hash")
        if approved_rows is not None and before!=hash_answer(approved_rows[index]["answer"]):
            raise ValueError("r32-memory-approved-hash")
        equal=before==after
        if row["equal"] is not equal:raise ValueError("r32-memory-equality")
        if not equal:different.append(row["role"])
    if value["different_rows"]!=different or type(value["matching_rows"])!=int or value["matching_rows"]!=len(ROLES)-len(different):
        raise ValueError("r32-memory-counts")
    mode="approved-memory-on-difference" if different else "exact-match"
    if value["mode"]!=mode:raise ValueError("r32-memory-mode")
    return value

def compare(approved_rows,live_rows,check_answer):
    # The caller has independently verified the exact R30 plan hash and
    # publisher inventory. Do not accept changed row identities or sources.
    role_order(approved_rows);role_order(live_rows)
    audit=[]
    for approved,live in zip(approved_rows,live_rows,strict=True):
        if "answer" not in approved or "answer" not in live or {
                k:v for k,v in approved.items() if k!="answer"}!={
                k:v for k,v in live.items() if k!="answer"}:
            raise ValueError("r32-memory-row-identity")
        check_answer(approved,approved["answer"])
        check_answer(live,live["answer"])
        a,b=hash_answer(approved["answer"]),hash_answer(live["answer"])
        audit.append({"role":approved["role"],"approved_sha256":a,"live_sha256":b,"equal":a==b})
    different=[r["role"] for r in audit if not r["equal"]]
    return validate({"schema":"unity-r32-context-memory-v1",
        "approved_plan_sha256":PLAN_PIN,"selection":"previous-native-verified-r30-plan",
        "mode":"approved-memory-on-difference" if different else "exact-match",
        "rows":audit,"matching_rows":len(ROLES)-len(different),"different_rows":different,
        "divergent_answers_installed":False},approved_rows)
