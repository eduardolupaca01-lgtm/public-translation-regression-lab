"""Unity R11: resumable, non-published segments, one inference per queue turn.
Only Unity's existing SQLite is changed. No game text/resources are rewritten.
"""
import hashlib,json,re,time
from unity_pipeline import TAGS,controls,chunks,valid
from unity_worker_client import TemporaryError,PermanentError

VERSION="r11-segments-v1"
EDGES={"[":"]","(":")","「":"」","『":"』","【":"】","（":"）","［":"］","“":"”","\"":"\""}
INVARIANTS={"No","no","NO"}
MAX_PROGRESS=2*1024*1024
COUNT_POLICY="ja-count-context-v1"
# Short katakana labels in an explicitly authored count template lack
# disambiguating context when the neural worker sees only the isolated word.
COUNT_LABEL=re.compile(r"(?P<prefix>[ \t]*(?:<[^<>\r\n]+>[ \t]*)*)(?P<label>[\u30a1-\u30fa\u30fc]{2,16})(?P<tail>(?:[ \t]*<[^<>\r\n]+>)*[ \t]*[:：][ \t]*\{count\}[ \t]*)\Z")
def count_label(source,lang):
    if lang!="ja" or not isinstance(source,str):return None
    match=COUNT_LABEL.fullmatch(source)
    if match is None:return None
    return match.group("label")

def count_context(source,lang):
    return COUNT_POLICY if count_label(source,lang) is not None else None

def plan(source,lang):
    """Literal pieces concatenate byte-for-byte to the source. Only display prose is sent."""
    if lang not in ("en","ja"):raise ValueError("language")
    controls(source)
    if count_label(source,lang) is not None:
        match=COUNT_LABEL.fullmatch(source)
        # Keep the colon, markup and placeholder in their original positions,
        # including when the author has not wrapped the label in rich text.
        return [(role,text) for role,text in (
            ("literal",match.group("prefix")),("translate",match.group("label")),
            ("literal",match.group("tail"))) if text]
    pieces=[]
    def literal(s):
        if s:
            if pieces and pieces[-1][0]=="literal":
                pieces[-1]=("literal",pieces[-1][1]+s)
            else:pieces.append(("literal",s))
    def prose(s):
        if not s:return
        m=re.fullmatch(r"(\s*)(.*?)(\s*)",s,re.S)
        left,body,right=m.groups();literal(left)
        if body:
            suffix=[]
            # Only exact, balanced outer delimiters are protected. Don't
            # strip unrelated punctuation or translate control names.
            while len(body)>2 and body[0] in EDGES and body[-1]==EDGES[body[0]]:
                opening,closing=body[0],body[-1]
                middle=body[1:-1]
                if not middle.strip():break
                if opening==closing and opening in middle:break
                if opening!=closing and (opening in middle or closing in middle):break
                literal(opening);suffix.append(closing);body=middle
                m=re.fullmatch(r"(\s*)(.*?)(\s*)",body,re.S)
                a,body,z=m.groups();literal(a)
                if z:suffix.append(z)
            if not any(c.isalpha() for c in body) or (lang=="en" and body in INVARIANTS):
                literal(body)
            else:
                # Sentence boundaries reduce the chance of a decoder silently
                # dropping the final clause on a long paragraph. Short text
                # remains whole to preserve context, and never cut a word.
                if len(body)>160:
                    if lang=="ja":
                        spans=re.split(r"(?<=[。！？])(?=\S)",body)
                    else:
                        spans=re.split(r"(?<=[.!?])(?=\s+[A-Z])",body)
                else:spans=[body]
                for span in spans:
                    for block in chunks(span,400):
                        m=re.fullmatch(r"(\s*)(.*?)(\s*)",block,re.S)
                        a,t,z=m.groups();literal(a)
                        if t:
                            if any(c.isalpha() for c in t):
                                pieces.append(("translate",t))
                            else:literal(t)
                        literal(z)
            for s in reversed(suffix):literal(s)
        literal(right)
    for piece in re.split("("+TAGS.pattern+r"|\r\n|\r|\n"+")",source,flags=re.I):
        if not piece:continue
        if TAGS.fullmatch(piece) or piece in ("\r\n","\r","\n"):literal(piece)
        else:prose(piece)
    if "".join(t for _,t in pieces)!=source or len(pieces)>20000:
        raise ValueError("plan-integrity")
    return pieces

def check_fragment(source,answer):
    if not isinstance(answer,str) or not answer.strip() or answer!=answer.strip() or TAGS.search(answer) or "\r" in answer or "\n" in answer or not valid(source,answer):
        raise ValueError("invalid-fragment")
    return answer

def assemble(pieces,answers,lang):
    output=[];idx=0;previous=None
    for role,original in pieces:
        if role=="literal":output.append(original)
        else:
            answer=check_fragment(original,answers[idx]);idx+=1
            # Japanese sentences can be adjacent without spaces. Preserve
            # the source boundary while keeping the Spanish words readable.
            if lang=="ja" and previous=="translate" and output and not output[-1].endswith((" ","\n","\r")):
                output.append(" ")
            output.append(answer)
        previous=role
    if idx!=len(answers):raise ValueError("fragment-count")
    return "".join(output)

def _table(q):
    q.db.execute("""CREATE TABLE IF NOT EXISTS unity_segment_progress(
        id TEXT PRIMARY KEY,plan TEXT NOT NULL,answers TEXT NOT NULL)""")
    q.db.commit()

def _persist(q,key,lease,plan_id,answers,final=None):
    raw=json.dumps(answers,ensure_ascii=False,separators=(",",":"))
    if len(raw.encode("utf8"))>MAX_PROGRESS:raise ValueError("progress-size")
    now=time.time()
    with q.db:
        if final is None:
            cur=q.db.execute("""UPDATE queue SET state='pending',lease=NULL,expires=NULL,attempts=attempts-1,error=NULL
                WHERE id=? AND state='running' AND lease=? AND expires>? AND attempts>0""",(key,lease,now))
            if cur.rowcount!=1:return False
            q.db.execute("""INSERT INTO unity_segment_progress(id,plan,answers) VALUES(?,?,?)
                ON CONFLICT(id) DO UPDATE SET plan=excluded.plan,answers=excluded.answers""",(key,plan_id,raw))
        else:
            cur=q.db.execute("""UPDATE queue SET state='done',translated=?,lease=NULL,expires=NULL,error=NULL
                WHERE id=? AND state='running' AND lease=? AND expires>?""",(final,key,lease,now))
            if cur.rowcount!=1:return False
            q.db.execute("DELETE FROM unity_segment_progress WHERE id=?",(key,))
    return True

def _fail(q,key,lease,reason,retry=False):
    q.fail(key,lease,reason,retry=retry)
    with q.db:
        q.db.execute("""DELETE FROM unity_segment_progress WHERE id=? AND EXISTS
          (SELECT 1 FROM queue WHERE id=? AND state='rejected')""",(key,key))

def run_slice(q,client,model=None):
    """Return partial only internally; /v1/result never sees a partial translation."""
    _table(q)
    claimed=q.claim(1,lease_seconds=300,model=model)
    if not claimed:return "idle"
    key,lease,lang,source,_=claimed[0]
    try:
        pieces=plan(source,lang)
        tasks=[t for role,t in pieces if role=="translate"]
        if not tasks:raise ValueError("no-translatable-text")
        policy=count_context(source,lang)
        plan_id=hashlib.sha256(json.dumps([VERSION,lang,pieces]+([policy] if policy else []),ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        saved=q.db.execute("SELECT plan,answers FROM unity_segment_progress WHERE id=?",(key,)).fetchone()
        answers=[]
        if saved and saved[0]==plan_id:
            if len(saved[1].encode("utf8"))>MAX_PROGRESS:raise ValueError("progress-size")
            answers=json.loads(saved[1])
            if not isinstance(answers,list) or len(answers)>=len(tasks) or any(not isinstance(a,str) for a in answers):
                raise ValueError("progress-shape")
        index=len(answers);task=tasks[index]
        # Revalidate persisted results before final assembly. Repeated exact
        # segments reuse their accepted answer within this same source only.
        earlier=next((i for i in range(index) if tasks[i]==task),None)
        # The explicit count placeholder supplies the missing grammatical context:
        # ask the same neural model for "number of [label]". No Spanish answer
        # or fixed bilingual dictionary is embedded in this rule.
        neural_input=task+"の数" if policy else task
        answer=answers[earlier] if earlier is not None else client.infer(lang,neural_input)
        answers.append(check_fragment(task,answer))
        if len(answers)<len(tasks):
            return "partial" if _persist(q,key,lease,plan_id,answers) else "not-committed"
        final=assemble(pieces,answers,lang)
        if not valid(source,final):raise ValueError("invalid-reconstruction")
        return "done" if _persist(q,key,lease,plan_id,answers,final) else "not-committed"
    except TemporaryError:
        _fail(q,key,lease,"worker-temporary",retry=True);return "retry"
    except (ValueError,PermanentError):
        _fail(q,key,lease,"invalid-or-incomplete");return "rejected"
