"""R42 strict TSV/YAML/gettext readers and static template analysis."""
import ast, csv, hashlib, io, json, re
from collections import Counter
from structured import MAX_DOCUMENT_BYTES, MAX_ROWS, MAX_TEXT_CHARS, _make_entries, parse_structured_text

SCHEMA = "ia-unity-r42-extended-readers-and-template-analysis-v1"
TSV_SCHEMA = "unity-ia-tsv-v1"
YAML_SCHEMA = "unity-ia-yaml-v1"
GETTEXT_SCHEMA = "gnu-gettext-po-v1"
TSV_MARKER = "#unity-ia-tsv-v1"
HEADERS = (("key", "context", "en", "ja"), ("key", "context", "context_group", "en", "ja"))
EXTENDED_STRUCTURED_EXTENSIONS = {".json", ".csv", ".tsv", ".xml", ".yaml", ".yml", ".po", ".pot"}
PO_FIELD = re.compile(r'^(msgctxt|msgid_plural|msgid|msgstr(?:\[[0-9]+\])?)[ ]+(".*")$')
YAML_FIELD = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:[ ]+(.*))?$")
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*|[0-9]+)\}")
MARKUP = re.compile(r"<[^<>\r\n]{1,128}>")
PRINTF = re.compile(r"%(?:[1-9][0-9]*\$)?[-+#0 ]*(?:[0-9]+|\*)?(?:\.(?:[0-9]+|\*))?[hlLzjt]*[diuoxXfFeEgGaAcsp]")
ESCAPED_PERCENT = re.compile(r"%%")
SEMANTIC = {"text","message","title","description","caption","subtitle","notification","tooltip","placeholder","hint","help","dialogue","dialog","prompt","choice","option","label","content","localized","localization","string","display"}
TECHNICAL = {"id","ids","key","keys","guid","hash","path","name","script","code","type","style","color","colour","font","size","alignment","align","material","object","component","asset","resource","count","index","length","width","height","speed","timer","duration","mode","enum","state","mesh","value"}

class ExtendedError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code

def _result(state, fmt, schema, entries=None, code=None, path=""):
    return {"state":state,"format":fmt,"schema":schema,"entries":entries or [],
            "issues":[{"code":code,"path":path}] if code else []}

def _check_text(text):
    if not isinstance(text,str) or len(text)>MAX_DOCUMENT_BYTES or "\x00" in text:
        raise ExtendedError("UNITY_R42_DOCUMENT_SIZE_OR_NUL")
    if any(0xD800<=ord(c)<=0xDFFF for c in text):
        raise ExtendedError("UNITY_R42_DOCUMENT_SURROGATE")
    if len(text.encode("utf-8","strict"))>MAX_DOCUMENT_BYTES:
        raise ExtendedError("UNITY_R42_DOCUMENT_SIZE")

def _parse_table(text, fmt, path, delimiter, marker, schema):
    lines=text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n")!=marker:
        raise ExtendedError("UNITY_R42_"+fmt.upper()+"_SCHEMA_PENDING")
    try:
        reader=csv.reader(io.StringIO("".join(lines[1:]),newline=""),delimiter=delimiter,strict=True)
        header=next(reader,None)
        if tuple(header or ()) not in HEADERS:
            raise ExtendedError("UNITY_R42_"+fmt.upper()+"_HEADER")
        rows=[]
        for values in reader:
            if not values: continue
            if len(rows)>=MAX_ROWS: raise ExtendedError("UNITY_R42_ROW_COUNT")
            if len(values)!=len(header): raise ExtendedError("UNITY_R42_"+fmt.upper()+"_COLUMN_COUNT")
            rows.append(dict(zip(header,values)))
    except ExtendedError: raise
    except (csv.Error,StopIteration,UnicodeError):
        raise ExtendedError("UNITY_R42_"+fmt.upper()+"_PARSE_FAILED") from None
    if not rows: raise ExtendedError("UNITY_R42_"+fmt.upper()+"_EMPTY")
    try: return _make_entries(rows,fmt,path,schema)
    except ValueError as error:
        code=str(error)
        if code.startswith("UNITY_R41_"): code="UNITY_R42_"+code[10:]
        raise ExtendedError(code) from None

def _yaml_scalar(raw):
    if raw is None or raw=="": return ""
    value=raw.strip()
    if not value: return ""
    if value.startswith('"'):
        try: result=json.loads(value)
        except ValueError: raise ExtendedError("UNITY_R42_YAML_QUOTED_SCALAR_INVALID") from None
        if not isinstance(result,str): raise ExtendedError("UNITY_R42_YAML_SCALAR_NOT_STRING")
        return result
    if value.startswith("'"):
        if len(value)<2 or not value.endswith("'"): raise ExtendedError("UNITY_R42_YAML_SINGLE_QUOTE_INVALID")
        return value[1:-1].replace("''","'")
    if value[0] in "&*!{}[]|>@?": raise ExtendedError("UNITY_R42_YAML_UNSUPPORTED_NODE")
    if ": " in value: raise ExtendedError("UNITY_R42_YAML_PLAIN_COLON_REQUIRES_QUOTES")
    value=re.sub(r"\s+#.*$","",value).strip()
    if value in ("null","Null","NULL","~","true","false","True","False"):
        raise ExtendedError("UNITY_R42_YAML_AMBIGUOUS_PLAIN_SCALAR")
    return value

def _yaml_block(lines, start, field_indent):
    content_indent=None; content=[]; i=start
    while i<len(lines):
        line=lines[i]
        if "\t" in line: raise ExtendedError("UNITY_R42_YAML_TABS_FORBIDDEN")
        if not line.strip():
            if content_indent is not None: content.append("")
            i+=1; continue
        indent=len(line)-len(line.lstrip(" "))
        if indent<=field_indent: break
        if content_indent is None: content_indent=indent
        if indent<content_indent: break
        content.append(line[content_indent:]); i+=1
    return (("\n".join(content)+"\n") if content_indent is not None else ""),i

def _parse_yaml(text,path):
    lines=text.splitlines(); schema=None; marker=False; i=0
    while i<len(lines):
        line=lines[i]; i+=1
        if "\t" in line: raise ExtendedError("UNITY_R42_YAML_TABS_FORBIDDEN")
        if not line.strip() or line.lstrip().startswith("#"): continue
        if line.startswith("schema:"):
            if schema is not None: raise ExtendedError("UNITY_R42_YAML_DUPLICATE_ROOT_FIELD")
            schema=_yaml_scalar(line[7:].strip())
        elif line=="entries:":
            if marker: raise ExtendedError("UNITY_R42_YAML_DUPLICATE_ROOT_FIELD")
            marker=True; break
        else: raise ExtendedError("UNITY_R42_YAML_ROOT_FIELD")
    if schema!=YAML_SCHEMA: raise ExtendedError("UNITY_R42_YAML_SCHEMA_PENDING")
    if not marker: raise ExtendedError("UNITY_R42_YAML_ENTRIES_MISSING")
    rows=[]
    while i<len(lines):
        line=lines[i]
        if "\t" in line: raise ExtendedError("UNITY_R42_YAML_TABS_FORBIDDEN")
        if not line.strip() or line.lstrip().startswith("#"): i+=1; continue
        if len(line)-len(line.lstrip(" "))!=2 or not line.startswith("  - "):
            raise ExtendedError("UNITY_R42_YAML_ROW_INDENT")
        row={}; match=YAML_FIELD.match(line[4:])
        if not match: raise ExtendedError("UNITY_R42_YAML_ROW_FIELD")
        key,raw=match.group(1),match.group(2); i+=1
        if raw in ("|","|-"):
            value,i=_yaml_block(lines,i,4)
            if raw=="|-": value=value.rstrip("\n")
        else: value=_yaml_scalar(raw)
        row[key]=value
        while i<len(lines):
            nxt=lines[i]
            if "\t" in nxt: raise ExtendedError("UNITY_R42_YAML_TABS_FORBIDDEN")
            if not nxt.strip() or nxt.lstrip().startswith("#"): i+=1; continue
            indent=len(nxt)-len(nxt.lstrip(" "))
            if indent==2 and nxt.startswith("  - "): break
            if indent!=4: raise ExtendedError("UNITY_R42_YAML_ROW_INDENT")
            field=YAML_FIELD.match(nxt.strip())
            if not field: raise ExtendedError("UNITY_R42_YAML_ROW_FIELD")
            k,v=field.group(1),field.group(2)
            if k in row: raise ExtendedError("UNITY_R42_YAML_DUPLICATE_FIELD")
            i+=1
            if v in ("|","|-"):
                value,i=_yaml_block(lines,i,4)
                if v=="|-": value=value.rstrip("\n")
            else: value=_yaml_scalar(v)
            row[k]=value
        rows.append(row)
        if len(rows)>MAX_ROWS: raise ExtendedError("UNITY_R42_ROW_COUNT")
    try: return _make_entries(rows,"yaml",path,YAML_SCHEMA)
    except ValueError as error:
        code=str(error)
        if code.startswith("UNITY_R41_"): code="UNITY_R42_"+code[10:]
        raise ExtendedError(code) from None

def _po_string(raw):
    try: value=ast.literal_eval(raw)
    except (ValueError,SyntaxError,TypeError,MemoryError,RecursionError):
        raise ExtendedError("UNITY_R42_PO_STRING_INVALID") from None
    if not isinstance(value,str) or len(value)>MAX_TEXT_CHARS or "\x00" in value:
        raise ExtendedError("UNITY_R42_PO_STRING_NOT_TEXT_OR_SIZE")
    if any(0xD800<=ord(c)<=0xDFFF for c in value):
        raise ExtendedError("UNITY_R42_PO_STRING_SURROGATE")
    return value

def _parse_po(text,path):
    lines=text.splitlines()
    if len(lines)>100000: raise ExtendedError("UNITY_R42_PO_LINE_LIMIT")
    entries=[]; seen=set(); current={}; active=None; rownum=0; catalog_language=None
    def finish():
        nonlocal current,active,rownum,catalog_language
        if not current: active=None; return
        rownum+=1
        if "msgid" not in current: raise ExtendedError("UNITY_R42_PO_MSGID_MISSING")
        if not any(k=="msgstr" or k.startswith("msgstr[") for k in current):
            raise ExtendedError("UNITY_R42_PO_MSGSTR_MISSING")
        msgid=current["msgid"]; ctx=current.get("msgctxt","")
        if msgid=="" and not ctx and "msgstr" in current:
            m=re.search(r"(?im)^Language:\s*([A-Za-z0-9_-]+)\s*$",current["msgstr"])
            if m: catalog_language=m.group(1)
        elif msgid.strip():
            identity=(ctx,msgid)
            if identity in seen: raise ExtendedError("UNITY_R42_PO_DUPLICATE_ENTRY")
            seen.add(identity); context="gettext/"+(ctx or "default")
            entries.append({"source_kind":"unity_structured_gettext_po","format":"po","schema":GETTEXT_SCHEMA,
                "source_language":"und","key":msgid,"context":context,"context_group":context,
                "source_location":path,"row":rownum,"plural_role":"singular" if "msgid_plural" in current else "message","text":msgid})
            plural=current.get("msgid_plural")
            if plural and plural.strip():
                entries.append({"source_kind":"unity_structured_gettext_po","format":"po","schema":GETTEXT_SCHEMA,
                    "source_language":"und","key":msgid+"#plural","context":context,"context_group":context,
                    "source_location":path,"row":rownum,"plural_role":"plural","text":plural})
            if len(entries)>40000: raise ExtendedError("UNITY_R42_PO_ENTRY_LIMIT")
        current={}; active=None
    for line in lines:
        if len(line)>100000: raise ExtendedError("UNITY_R42_PO_LINE_SIZE")
        s=line.strip()
        if not s: finish(); continue
        if s.startswith("#"): continue
        if s.startswith('"'):
            if active is None: raise ExtendedError("UNITY_R42_PO_CONTINUATION_WITHOUT_FIELD")
            current[active]+=_po_string(s); continue
        m=PO_FIELD.match(s)
        if not m: raise ExtendedError("UNITY_R42_PO_SYNTAX")
        field=m.group(1)
        if field in current: raise ExtendedError("UNITY_R42_PO_DUPLICATE_FIELD")
        current[field]=_po_string(m.group(2)); active=field
    finish()
    if not entries and not catalog_language: raise ExtendedError("UNITY_R42_PO_EMPTY")
    return entries,catalog_language

def parse_extended_structured_text(text,extension="",base_location=""):
    suffix=extension.casefold() if isinstance(extension,str) else ""
    try:
        _check_text(text)
        if suffix==".tsv":
            rows=_parse_table(text,"tsv",base_location,"\t",TSV_MARKER,TSV_SCHEMA)
            return _result("parsed","tsv",TSV_SCHEMA,rows)
        if suffix in (".yaml",".yml"):
            return _result("parsed","yaml",YAML_SCHEMA,_parse_yaml(text,base_location))
        if suffix in (".po",".pot"):
            rows,language=_parse_po(text,base_location)
            result=_result("parsed","po",GETTEXT_SCHEMA,rows); result["catalog_language"]=language
            return result
    except ExtendedError as error:
        pending=error.code.endswith("SCHEMA_PENDING")
        return _result("pending" if pending else "failed",suffix.lstrip("."),None,code=error.code,path=base_location)
    except ValueError as error:
        code=str(error) or "UNITY_R42_SCHEMA_REJECTED"
        if code.startswith("UNITY_R41_"): code="UNITY_R42_"+code[10:]
        return _result("failed",suffix.lstrip("."),None,code=code,path=base_location)
    return parse_structured_text(text,suffix,base_location)

def parse_extended_structured_bytes(raw,extension="",base_location=""):
    if not isinstance(raw,(bytes,bytearray,memoryview)):
        return _result("failed",None,None,code="UNITY_R42_DOCUMENT_NOT_BYTES",path=base_location)
    raw=bytes(raw)
    if not raw or len(raw)>MAX_DOCUMENT_BYTES:
        return _result("failed",str(extension).lstrip("."),None,code="UNITY_R42_DOCUMENT_SIZE",path=base_location)
    try:
        text=raw.decode("utf-16","strict") if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else raw.decode("utf-8-sig","strict")
    except UnicodeError:
        return _result("failed",str(extension).lstrip("."),None,code="UNITY_R42_DOCUMENT_ENCODING",path=base_location)
    return parse_extended_structured_text(text,extension,base_location)

def is_player_facing_field(field_name):
    if not isinstance(field_name,str) or not field_name or len(field_name)>128: return False
    split=re.sub(r"([a-z0-9])([A-Z])",r"\1_\2",field_name).casefold()
    words=set(re.findall(r"[a-z0-9]+",split))
    if not words: return False
    if words.intersection(TECHNICAL):
        if "format" in words and words.intersection({"message","dialogue","subtitle","notification","prompt","title"}):
            words.discard("format")
        else: return False
    return bool(words.intersection(SEMANTIC))

def analyze_dynamic_template(text):
    if not isinstance(text,str) or not text or len(text)>MAX_TEXT_CHARS or "\x00" in text:
        return {"state":"needs_review","reason":["invalid-or-oversize-text"],"tokens":[]}
    matches=[]
    for pattern,kind in ((PLACEHOLDER,"placeholder"),(PRINTF,"printf"),(ESCAPED_PERCENT,"escaped_percent"),(MARKUP,"markup")):
        matches.extend((m.start(),m.end(),kind,m.group()) for m in pattern.finditer(text))
    matches.sort(key=lambda x:(x[0],x[1],x[2]))
    clean=[]; last=-1
    for item in matches:
        if item[0]>=last: clean.append(item); last=item[1]
    masked=list(text)
    for start,end,kind,value in clean:
        for pos in range(start,end): masked[pos]=" "
    rest="".join(masked); reasons=[]
    if "{" in rest or "}" in rest: reasons.append("unrecognized-brace-token")
    if "<" in rest or ">" in rest: reasons.append("unrecognized-markup-token")
    if re.search(r"%(?:[0-9]+\$)?[A-Za-z]",rest): reasons.append("unrecognized-percent-token")
    tokens=[{"kind":kind,"value":value} for _,_,kind,value in clean]
    ph=[v for _,_,kind,v in clean if kind in ("placeholder","printf")]
    markup=[v for _,_,kind,v in clean if kind=="markup"]
    if len(clean)>64 or len(ph)>32: reasons.append("token-count-limit")
    if reasons: return {"state":"needs_review","reason":sorted(set(reasons)),"tokens":tokens,
                        "placeholder_count":len(ph),"markup_count":len(markup)}
    if not ph: return {"state":"literal","tokens":tokens,"placeholder_count":0,"markup_count":len(markup)}
    canonical=json.dumps(tokens,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    return {"state":"template","tokens":tokens,"placeholder_count":len(ph),"markup_count":len(markup),
            "template_signature":hashlib.sha256(canonical).hexdigest(),
            "template_sha256":hashlib.sha256(text.encode("utf-8")).hexdigest()}

def validate_template_translation(source,translated):
    a=analyze_dynamic_template(source); b=analyze_dynamic_template(translated)
    if a["state"]!="template": return {"valid":False,"code":"UNITY_R42_SOURCE_NOT_TEMPLATE"}
    if b["state"]!="template": return {"valid":False,"code":"UNITY_R42_TRANSLATION_TEMPLATE_UNREADABLE"}
    def count(obj,kinds): return Counter(t["value"] for t in obj["tokens"] if t["kind"] in kinds)
    if count(a,{"placeholder","printf"})!=count(b,{"placeholder","printf"}):
        return {"valid":False,"code":"UNITY_R42_TEMPLATE_PLACEHOLDER_DRIFT"}
    if count(a,{"markup"})!=count(b,{"markup"}):
        return {"valid":False,"code":"UNITY_R42_TEMPLATE_MARKUP_DRIFT"}
    if count(a,{"escaped_percent"})!=count(b,{"escaped_percent"}):
        return {"valid":False,"code":"UNITY_R42_TEMPLATE_ESCAPE_DRIFT"}
    return {"valid":True,"code":None}

def build_dynamic_template_inventory(entries):
    groups={}; issues=[]
    for entry in entries:
        if not isinstance(entry,dict) or not isinstance(entry.get("text"),str): continue
        analysis=analyze_dynamic_template(entry["text"])
        if analysis["state"]=="needs_review":
            issues.append({"code":"UNITY_R42_TEMPLATE_STRUCTURE_REVIEW",
                "path":entry.get("source_location") or entry.get("context") or ".","reason":analysis.get("reason")})
            continue
        if analysis["state"]!="template": continue
        language=entry.get("source_language","und"); context=entry.get("context","unknown")
        group=entry.get("context_group") or context
        groups.setdefault((language,group,entry["text"]),[]).append({
            "context":context,"key":entry.get("key"),"source_location":entry.get("source_location"),
            "source_kind":entry.get("source_kind"),"field":entry.get("field"),"row":entry.get("row")})
    templates=[]
    for (language,group,text),occurrences in groups.items():
        occurrences.sort(key=lambda x:(str(x.get("source_location") or ""),str(x.get("context") or ""),str(x.get("key") or "")))
        analysis=analyze_dynamic_template(text)
        identity=json.dumps([language,group,text],ensure_ascii=False,separators=(",",":")).encode("utf-8")
        templates.append({"template_id":hashlib.sha256(identity).hexdigest(),"source_language":language,
            "context_group":group,"text":text,"template_signature":analysis["template_signature"],
            "tokens":analysis["tokens"],"placeholder_count":analysis["placeholder_count"],
            "markup_count":analysis["markup_count"],"occurrence_count":len(occurrences),
            "contexts":sorted({x["context"] for x in occurrences if x.get("context")}),
            "occurrences":occurrences,"runtime_values_read":False,"translation_performed":False})
    templates.sort(key=lambda x:(x["source_language"],x["context_group"],x["template_id"]))
    issues.sort(key=lambda x:(str(x.get("path","")).casefold(),x["code"]))
    return templates,issues
