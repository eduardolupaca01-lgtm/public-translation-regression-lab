"""Exact whole-word visual label matching from a native OCR TSV receipt."""
import csv
import io
import re
import unicodedata

def words(value):
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", normalized)

def locate_all(tsv, phrase, width, height, scale=1):
    target = words(phrase)
    if not target or width <= 0 or height <= 0 or scale not in (1, 2):
        raise ValueError("visual-label")
    groups = {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t"):
        if row.get("level") != "5" or not row.get("text"):
            continue
        try:
            if float(row["conf"]) < 35:
                continue
            x,y,w,h = (int(row[k]) for k in ("left","top","width","height"))
        except (ValueError, TypeError, KeyError):
            continue
        if not (w>0 and h>0 and x>=0 and y>=0 and x+w<=width*scale and y+h<=height*scale):
            continue
        line = tuple(row.get(k) for k in ("page_num","block_num","par_num","line_num"))
        for token in words(row["text"]):
            groups.setdefault(line,[]).append((token,x,y,x+w,y+h,row["text"]))
    hits=[]
    for line in groups.values():
        for i in range(len(line)-len(target)+1):
            part=line[i:i+len(target)]
            if [p[0] for p in part]!=target:
                continue
            if any(b[1]-a[3]>max(a[4]-a[2],b[4]-b[2])*3 for a,b in zip(part,part[1:])):
                continue
            box=[min(p[1] for p in part)//scale,min(p[2] for p in part)//scale,
                 (max(p[3] for p in part)+scale-1)//scale,(max(p[4] for p in part)+scale-1)//scale]
            hits.append({"text":" ".join(p[5] for p in part),"bounds":box})
    return hits

def locate(tsv, phrase, width, height, scale=1):
    hits=locate_all(tsv,phrase,width,height,scale)
    return hits[0] if len(hits)==1 else None
