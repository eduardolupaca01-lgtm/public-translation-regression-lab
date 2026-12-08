"""Bounded Japanese dialogue policy for the verified modern Godot inventory.
Only authored speaker fields and explicit kana readings supply identities.
The older model-keyed memory is retained, not deleted.
"""
from __future__ import annotations
import json,re
_JP=re.compile(r"[ぁ-ゖァ-ヶ\u3400-\u9fff々]")
_KANA=re.compile(r"[ぁ-ゖァ-ヶー・]{2,30}\Z")
_NAME=re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ .'\-]{0,63}\Z")
_MARK=re.compile(r"[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?")
_OPEN="(（[［【「『《〈〔"
_CLOSE=")）]］】」』》〉〕"
_ROLES={"ナレーション":"Narración","主人公":"Protagonista","謎の声":"Voz misteriosa"}
_KANA_TABLE={}
for kana,romaji in [
    ("あいうえお","a i u e o"),("かきくけこ","ka ki ku ke ko"),("がぎぐげご","ga gi gu ge go"),
    ("さしすせそ","sa shi su se so"),("ざじずぜぞ","za ji zu ze zo"),("たちつてと","ta chi tsu te to"),
    ("だぢづでど","da ji zu de do"),("なにぬねの","na ni nu ne no"),("はひふへほ","ha hi fu he ho"),
    ("ばびぶべぼ","ba bi bu be bo"),("ぱぴぷぺぽ","pa pi pu pe po"),("まみむめも","ma mi mu me mo"),
    ("やゆよ","ya yu yo"),("らりるれろ","ra ri ru re ro"),("わをんゔ","wa o n vu"),("ぁぃぅぇぉ","a i u e o")]:
    _KANA_TABLE.update(zip(kana,romaji.split()))
_DIGRAPH={}
for k,v in {"き":"ky","ぎ":"gy","し":"sh","じ":"j","ち":"ch","に":"ny","ひ":"hy","び":"by","ぴ":"py","み":"my","り":"ry"}.items():
    for small,vowel in zip("ゃゅょ","auo"):_DIGRAPH[k+small]=v+vowel
_DIGRAPH.update({"ふぁ":"fa","ふぃ":"fi","ふぇ":"fe","ふぉ":"fo","てぃ":"ti","でぃ":"di","とぅ":"tu","どぅ":"du","うぃ":"wi","うぇ":"we","うぉ":"wo","しぇ":"she","じぇ":"je","ちぇ":"che","つぁ":"tsa","つぃ":"tsi","つぇ":"tse","つぉ":"tso","ゔぁ":"va","ゔぃ":"vi","ゔぇ":"ve","ゔぉ":"vo"})
def romanize(raw):
    if not isinstance(raw,str) or not _KANA.fullmatch(raw):return None
    text="".join(chr(ord(c)-0x60) if "ァ"<=c<="ヶ" else c for c in raw)
    out=[];i=0;double=False
    while i<len(text):
        c=text[i]
        if c=="・":out.append(" ");i+=1;continue
        if c=="ー":
            if not out or not out[-1] or out[-1][-1] not in "aiueo":return None
            i+=1;continue
        if c=="っ":double=True;i+=1;continue
        pair=text[i:i+2];v=_DIGRAPH.get(pair)
        if v:i+=2
        else:v=_KANA_TABLE.get(c);i+=1
        if v is None:return None
        if double:
            if v[0] in "aeioun":return None
            v=("t" if v.startswith("ch") else v[0])+v;double=False
        out.append(v)
    if double:return None
    result="".join(out).strip().title()
    return result if _NAME.fullmatch(result) else None
def load_profile(side,ordinary):
    plan=side/"auto-prepare-v6.json";owner=side/"owner-v1.json"
    try:
        if not ordinary(plan) or not ordinary(owner) or plan.stat().st_size>32<<20 or owner.stat().st_size>1048576:return None
        data=json.loads(plan.read_text("utf8"));receipt=json.loads(owner.read_text("utf8"));target=receipt.get("target",{})
        if data.get("schema")!="ia-godot-prepare-v1" or data.get("target_sha256")!=target.get("pack_sha256") or not re.fullmatch("[a-f0-9]{64}",str(data.get("target_sha256",""))):return None
        names=data.get("speaker_names",[])
        if not isinstance(names,list) or len(names)>512 or any(not isinstance(v,str) or not _KANA.fullmatch(v) for v in names):return None
        # Roles are not character identities embedded in prose.
        return {v:r for v in names if v not in _ROLES and (r:=romanize(v))}
    except (OSError,ValueError,TypeError,AttributeError):return None
def explicit_intro(raw):
    if not isinstance(raw,str):return None
    m=re.fullmatch(r"(?:俺|僕|私|わたし|あたし)の名前は\s*([\u3400-\u9fff々]{1,24})[（(]([ぁ-ゖァ-ヶー・]{2,30})[）)](?:です|だ)?[。]?",raw)
    if not m:return None
    name=romanize(m[2])
    return ("Me llamo "+name+".") if name else None
def _fixed(raw,names):return names.get(raw) or _ROLES.get(raw) or explicit_intro(raw)
def _prepare_names(raw,names):
    needed=[]
    if not names:return raw,needed
    rx=re.compile("|".join(re.escape(k) for k in sorted(names,key=len,reverse=True)))
    def replace(m):
        key=m.group()
        if (m.start()>0 and re.match("[ァ-ヶー]",raw[m.start()-1])) or (m.end()<len(raw) and re.match("[ァ-ヶー]",raw[m.end()])):return key
        name=names[key]
        if name not in needed:needed.append(name)
        return " "+name+" "
    return re.sub(r"[ \t]+"," ",rx.sub(replace,raw)).strip(),needed
def _contains(out,name):
    return bool(re.search(r"(?<![A-Za-zÀ-ÖØ-öø-ÿ])"+re.escape(name)+r"(?![A-Za-zÀ-ÖØ-öø-ÿ])",out,re.I))
def reason(base,lang,source,target,names):
    why=base(lang,source,target)
    if lang!="ja":return why
    # The exact parenthesis in a typed self-introduction is a reading
    # annotation, not an outer display delimiter.
    fixed=_fixed(source,names)
    if fixed is not None:
        if target!=fixed:return "IA_GODOT_IDENTITY_OR_READING"
        if explicit_intro(source) is not None and why=="IA_QUALITY_NATIVE_DELIMITERS":why=None
    if why:return why
    if tuple(_MARK.findall(source))!=tuple(_MARK.findall(target)):return "IA_GODOT_ORNAMENTS"
    _,needed=_prepare_names(source,names)
    if any(not _contains(target,n) for n in needed):return "IA_GODOT_IDENTITY"
    stops=len(re.findall(r"[。！？]+",source))
    if stops>=2 and len(re.findall(r"[.!?;]+",target))<stops:return "IA_GODOT_SENTENCE_COVERAGE"
    return None
def recover(neural,source,names,validate):
    if not isinstance(source,str) or not _JP.search(source):return None
    fixed=_fixed(source,names)
    if fixed is not None:return fixed if not validate("ja",source,fixed) else None
    left=len(source)-len(source.lstrip(_OPEN))
    right=len(source.rstrip(_CLOSE))
    prefix,suffix=source[:left],source[right:]
    core=source[left:right]
    if not core.strip():return None
    # Each explicit clause gets accepted separately; decorative characters
    # are restored literally and never left for the model to hallucinate.
    segments=re.findall(r"[^♡♥❤☆★♪♫♬。！？]+[。！？]*|[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?|[。！？]+",core)
    if "".join(segments)!=core or len(segments)>24:return None
    result="";previous_sentence=False
    for raw in segments:
        if _MARK.fullmatch(raw):
            result+=raw;previous_sentence=True;continue
        text=raw.strip()
        if not text:result+=raw;continue
        if not _JP.search(text):
            if not re.fullmatch(r"[\s…‥。、！？!?.,:;~～ー0-9]+",text):return None
            result+=text;continue
        value=_fixed(text,names)
        prepared,needed=_prepare_names(text,names)
        if value is None:
            if needed and not _JP.search(prepared):
                value=prepared.replace("。",".").replace("！","!").replace("？","?")
            else:
                wire="IA_RPG_NAMES_V2:"+json.dumps([prepared,needed],ensure_ascii=False,separators=(",",":")) if needed else prepared
                try:value=neural.translate("ja",wire)
                except (RuntimeError,ValueError,TypeError):return None
        if not isinstance(value,str) or not value.strip() or validate("ja",text,value):return None
        if previous_sentence and result and not result.endswith(" "):result+=" "
        result+=value.strip()
        previous_sentence=bool(re.search("[。！？]$",text))
        if previous_sentence and not re.search(r"[.!?;]$",result):result+="."
    out=prefix+result+suffix
    return out if not validate("ja",source,out) else None
