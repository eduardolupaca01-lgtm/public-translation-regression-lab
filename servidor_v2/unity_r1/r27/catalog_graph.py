"""Bounded Addressables 1.18.9 catalog reader. No assembly loads.

Follow the publisher's bucket/entry index format, including dependency sets.
Only local published StringTable assets and their local bundle dependencies
are admitted; arbitrary text searches are not an installation proof.
"""
import base64,json,re,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r8"))
from player import relative_parts
MAX=16*1024*1024
LIMIT=100000
LOCAL="{UnityEngine.AddressableAssets.Addressables.RuntimePath}/"

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("duplicate-json-key")
        out[k]=v
    return out

def json_bytes(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX:raise ValueError("catalog-size")
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)

def block(doc,key):
    s=doc[key]
    if not isinstance(s,str) or len(s)>MAX*2:raise ValueError("catalog-b64")
    raw=base64.b64decode(s,validate=True)
    if len(raw)>MAX:raise ValueError("catalog-block-size")
    return raw

class Cursor:
    def __init__(self,data,pos=0):
        self.data=data;self.pos=pos
        if not 0<=pos<=len(data):raise ValueError("catalog-offset")
    def take(self,n):
        if type(n)!=int or n<0 or self.pos+n>len(self.data):raise ValueError("catalog-truncated")
        p=self.pos;self.pos+=n
        return self.data[p:self.pos]
    def integer(self):
        return struct.unpack("<i",self.take(4))[0]
    def byte(self):
        return self.take(1)[0]
    def count(self,limit=LIMIT):
        n=self.integer()
        if not 0<=n<=limit:raise ValueError("catalog-count")
        return n
    def ascii8(self):
        return self.take(self.byte()).decode("ascii")

def object_at(data,offset):
    c=Cursor(data,offset);tag=c.byte()
    if tag in (0,1):
        val=c.take(c.count(MAX)).decode("ascii" if tag==0 else "utf-16-le")
    elif tag in (2,3,4):
        fmt={2:"<H",3:"<I",4:"<i"}[tag]
        val=struct.unpack(fmt,c.take(struct.calcsize(fmt)))[0]
    elif tag in (5,6):
        val=c.ascii8()
    elif tag==7:
        assembly=c.ascii8();cls=c.ascii8();raw=c.take(c.count(MAX))
        val={"assembly":assembly,"class":cls,"json":json.loads(raw.decode("utf-16-le"),object_pairs_hook=unique)}
    else:raise ValueError("catalog-object-tag:"+str(tag))
    return tag,val,c.pos

def expand_id(value,prefixes):
    if not isinstance(value,str) or not 0<len(value)<=4096:raise ValueError("internal-id")
    if prefixes and "#" in value:
        a,b=value.rsplit("#",1)
        if a.isdecimal():
            i=int(a)
            if i>=len(prefixes):raise ValueError("internal-prefix")
            value=prefixes[i]+b
    return value

def local_bundle(value):
    if not value.startswith(LOCAL):raise ValueError("nonlocal-bundle")
    # Addressables was built on Windows, where a serialized internal ID
    # can contain backslashes; the ZIP always uses forward slashes.
    # The same strict Windows-safe validator as R8/R26 protects extraction.
    tail=value[len(LOCAL):].replace("\\","/")
    try:
        parts=relative_parts(tail)
        if not tail.casefold().endswith(".bundle") or any("%" in p or "{" in p or "}" in p for p in parts):
            raise ValueError("unsafe-relative-path")
    except ValueError as error:
        # All IDs come from the SHA-pinned public fixture. Log bounded,
        # escaped path only; no credentials, host paths or raw catalog.
        raise ValueError("local-bundle-path:"+repr(tail[:200])) from error
    return "/".join(parts)

class Catalog:
    def __init__(self,raw):
        self.doc=json_bytes(raw);d=self.doc
        self.ids=[expand_id(v,d.get("m_InternalIdPrefixes") or []) for v in d["m_InternalIds"]]
        self.providers=d["m_ProviderIds"];self.types=d["m_resourceTypes"]
        if not 0<len(self.ids)<=LIMIT or not 0<len(self.providers)<=LIMIT or not 0<len(self.types)<=LIMIT:raise ValueError("catalog-array")
        self.keys_raw=block(d,"m_KeyDataString");self.entries_raw=block(d,"m_EntryDataString")
        self.extra=block(d,"m_ExtraDataString")
        buckets=Cursor(block(d,"m_BucketDataString"));count=buckets.count()
        if Cursor(self.keys_raw).count()!=count or not count:raise ValueError("key-bucket-count")
        self.buckets=[];self.keys=[];offsets=[]
        for _ in range(count):
            offset=buckets.integer()
            n=buckets.count()
            items=[buckets.integer() for _ in range(n)]
            if offset<4:raise ValueError("key-offset")
            offsets.append(offset);self.buckets.append(items)
            self.keys.append(object_at(self.keys_raw,offset))
        if buckets.pos!=len(buckets.data) or len(set(offsets))!=count:raise ValueError("bucket-bounds")
        spans=sorted((p,k[2]) for p,k in zip(offsets,self.keys))
        if spans[0][0]!=4 or spans[-1][1]!=len(self.keys_raw) or any(a[1]!=b[0] for a,b in zip(spans,spans[1:])):
            raise ValueError("key-record-bounds")
        e=Cursor(self.entries_raw);n=e.count()
        if len(e.data)!=4+28*n:raise ValueError("entry-bounds")
        self.entries=[struct.unpack("<7i",e.take(28)) for _ in range(n)]
        for ii,pi,di,dh,xi,ki,ti in self.entries:
            if not (0<=ii<len(self.ids) and 0<=pi<len(self.providers) and -1<=di<count and
                    -1<=xi<len(self.extra) and 0<=ki<count and 0<=ti<len(self.types)):
                raise ValueError("entry-index")
        if any(not 0<=x<n for bucket in self.buckets for x in bucket):raise ValueError("bucket-entry")
        self.string_keys={}
        for i,(tag,val,_) in enumerate(self.keys):
            if tag in (0,1):
                if val in self.string_keys:raise ValueError("duplicate-string-key")
                self.string_keys[val]=i
    def location(self,index):
        ii,pi,di,dh,xi,ki,ti=self.entries[index]
        typ=self.types[ti]
        return {"entry":index,"internal_id":self.ids[ii],"provider":self.providers[pi],
            "type":typ.get("m_ClassName","") if isinstance(typ,dict) else str(typ),"dependency":di,"extra":xi}
    def dependencies(self,index):
        seen={index};pending=[index];result=[]
        while pending:
            j=pending.pop();dep=self.entries[j][2]
            if dep<0:continue
            for k in self.buckets[dep]:
                if k in seen:continue
                seen.add(k);pending.append(k);result.append(self.location(k))
                if len(seen)>512:raise ValueError("dependency-limit")
        return result
    def options(self,index):
        loc=self.location(index);offset=loc["extra"]
        if offset<0:raise ValueError("bundle-options-absent")
        tag,value,end=object_at(self.extra,offset)
        if tag!=7 or not value["class"].endswith(".AssetBundleRequestOptions") or not isinstance(value["json"],dict):
            raise ValueError("bundle-options-type")
        options=value["json"]
        crc=options.get("m_Crc",options.get("m_crc"))
        size=options.get("m_BundleSize")
        if type(crc)!=int or not 0<=crc<=0xffffffff or type(size)!=int or size<=0:
            raise ValueError("bundle-options-values")
        return {"offset":offset,"end":end,"crc":crc,"size":size,
                "use_web_for_local":bool(options.get("m_UseUWRForLocalBundles",False)),
                "hash":options.get("m_Hash",options.get("m_hash",""))}
    def table(self,address):
        if address not in self.string_keys:raise ValueError("missing-table-key:"+address)
        locs=[self.location(i) for i in self.buckets[self.string_keys[address]]]
        matches=[x for x in locs if x["type"].split(".")[-1]=="StringTable"]
        if len(matches)!=1:raise ValueError("stringtable-location:"+address)
        loc=matches[0];dependencies=[]
        for dep in self.dependencies(loc["entry"]):
            if dep["internal_id"].endswith(".bundle"):
                dependencies.append({**dep,"relative":local_bundle(dep["internal_id"])})
        english=[x for x in dependencies if x["relative"].rsplit("/",1)[-1] in (
            "localization-string-tables-english(en)_assets_all.bundle",
            "localization-string-tables-english_assets_all.bundle")]
        if len(english)!=1:raise ValueError("english-table-bundle:"+address+":"+repr([x["relative"] for x in dependencies])[:250])
        return {"address":address,**loc,"bundle":english[0]["relative"],"bundle_entry":english[0]["entry"],
                "dependencies":sorted({x["relative"] for x in dependencies}),"options":self.options(english[0]["entry"])}

def updated_local_catalog(raw,replacements):
    """Rebuild only the known local bundle options, keeping dependency keys,
    paths, provider types and all unrelated serialized extra-data records.
    Called only after original CRCs have been independently matched.
    """
    old=Catalog(raw);edits={}
    for index,(new_size,new_crc) in replacements.items():
        o=old.options(index)
        if o["use_web_for_local"] or not o["crc"] or not 0<new_crc<=0xffffffff or new_size<=0:
            raise ValueError("bundle-integrity-hold")
        tag,value,end=object_at(old.extra,o["offset"])
        j=dict(value["json"]);key="m_Crc" if "m_Crc" in j else "m_crc"
        j[key]=new_crc;j["m_BundleSize"]=new_size
        body=json.dumps(j,ensure_ascii=True,separators=(",",":")).encode("utf-16-le")
        assembly=value["assembly"].encode("ascii");cls=value["class"].encode("ascii")
        data=bytes((7,len(assembly)))+assembly+bytes((len(cls),))+cls+struct.pack("<i",len(body))+body
        prev=edits.setdefault(o["offset"],(end,data))
        if prev!=(end,data):raise ValueError("shared-options-conflict")
    if not edits:raise ValueError("no-catalog-edits")
    extra=bytearray();cursor=0;new_offsets={}
    for start,(end,data) in sorted(edits.items()):
        if start<cursor:raise ValueError("overlap-extra")
        extra.extend(old.extra[cursor:start]);new_offsets[start]=len(extra);extra.extend(data);cursor=end
    extra.extend(old.extra[cursor:])
    def relocate(offset):
        if offset<0:return offset
        if offset in new_offsets:return new_offsets[offset]
        if any(a<offset<z for a,(z,_) in edits.items()):raise ValueError("interior-extra-pointer")
        return offset+sum(len(v)-(z-a) for a,(z,v) in edits.items() if z<=offset)
    entry=bytearray(old.entries_raw)
    for i,e in enumerate(old.entries):struct.pack_into("<i",entry,4+28*i+16,relocate(e[4]))
    doc=dict(old.doc);doc["m_ExtraDataString"]=base64.b64encode(extra).decode("ascii");doc["m_EntryDataString"]=base64.b64encode(entry).decode("ascii")
    result=json.dumps(doc,ensure_ascii=True,separators=(",",":")).encode("utf8")
    new=Catalog(result)
    if old.ids!=new.ids or old.providers!=new.providers or old.types!=new.types or old.keys!=new.keys or old.buckets!=new.buckets:
        raise ValueError("catalog-graph-drift")
    for i,(a,b) in enumerate(zip(old.entries,new.entries)):
        if a[:4]!=b[:4] or a[5:]!=b[5:]:raise ValueError("catalog-entry-drift")
        if a[4]<0:continue
        _,ov,oe=object_at(old.extra,a[4]);_,nv,ne=object_at(new.extra,b[4])
        if a[4] not in edits:
            if old.extra[a[4]:oe]!=new.extra[b[4]:ne]:raise ValueError("unrelated-extra-drift")
        else:
            orig=ov["json"];after=nv["json"]
            if {k:v for k,v in orig.items() if k not in ("m_Crc","m_crc","m_BundleSize")}!={k:v for k,v in after.items() if k not in ("m_Crc","m_crc","m_BundleSize")}:
                raise ValueError("bundle-option-drift")
    for i,(size,crc) in replacements.items():
        o=new.options(i)
        if (o["size"],o["crc"])!=(size,crc):raise ValueError("catalog-option-postcondition")
    return result
