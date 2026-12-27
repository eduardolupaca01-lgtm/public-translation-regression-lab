"""Read-only extraction of proven display-label tables. Never execute or rewrite scripts."""
import re,unicodedata
from kag import candidate
ARRAY=re.compile(r'\bvar\s+([A-Za-z_]\w*)\s*=\s*\[([^\[\]]{1,32000})\]\s*;',re.S)
TOKEN=re.compile(r'''\s*(?://[^\r\n]*|/\*.*?\*/|("(?:[^"\\\r\n]|\\["\\])*"|'(?:[^'\\\r\n]|\\['\\])*'|[0-9]+)|(,))''',re.S)

def display_tables(text):
    if 'drawText' not in text:return {}
    out={}
    for m in ARRAY.finditer(text):
        name,body=m.groups()
        # Only a table directly read by a drawText call, not database keys,
        # filenames or values used by control-flow comparisons.
        if not re.search(r'\bdrawText\s*\([^,\r\n]+,[^,\r\n]+,\s*'+re.escape(name)+r'\s*\[',text):continue
        fields=[];need_value=True;pos=0
        while pos<len(body):
            if not body[pos:].strip():break
            t=TOKEN.match(body,pos)
            if not t:fields=[];break
            pos=t.end();value,comma=t.groups()
            if value is not None:
                if not need_value:fields=[];break
                if value[0] in '"\'':value=value[1:-1].replace('\\'+value[0],value[0]).replace('\\\\','\\')
                fields.append(value);need_value=False
            elif comma:
                if need_value:fields=[];break
                need_value=True
        if len(fields)<4:continue
        for offset in (0,1):
            pairs=fields[offset:]
            if len(pairs)<4 or len(pairs)%2:continue
            ids=pairs[::2];labels=pairs[1::2]
            if labels and labels[-1]=='' and ids[-1].isdigit():ids=ids[:-1];labels=labels[:-1]
            if len(labels)<2:continue
            if not all(re.fullmatch(r'\d{1,5}',v) for v in ids) or len(set(ids))!=len(ids):continue
            if not all(len(v)<=200 and candidate(v,True) for v in labels):continue
            out[name]=set(labels);break
    return out

def labels_from_display_tables(text):
    return {label for labels in display_tables(text).values() for label in labels}

def display_spans(text):
    """Only wrap the indexed value at a proven drawText call INSIDE iscript.
    No table cells, callbacks, comparisons, file names or action IDs change."""
    tables=display_tables(text)
    result=[]
    blocks=re.finditer(r'(?ims)^\s*(?:@iscript|\[iscript\])[^\r\n]*\r?\n(.*?)^\s*(?:@endscript|\[endscript\])',text)
    for block in blocks:
        body=block.group(1)
        for name,labels in tables.items():
            pattern=r'(?m)^\s*(?:[A-Za-z_]\w*\.)?drawText\s*\(\s*\d+\s*,\s*\d+\s*,\s*('+re.escape(name)+r'\s*\[\s*[A-Za-z_]\w*\s*\+\s*1\s*\])\s*,'
            for m in re.finditer(pattern,body):
                result.append((block.start(1)+m.start(1),block.start(1)+m.end(1),labels))
    return sorted(result,key=lambda v:v[0])

def option_key(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum() or c.isspace()).split())
