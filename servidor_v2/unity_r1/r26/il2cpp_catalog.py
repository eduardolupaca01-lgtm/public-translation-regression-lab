"""Read-only official IL2CPP localization candidate, never run the archive.

Chop Chop 0.8-alpha source specifies Unity 2020.3.12f1, IL2CPP and
Localization 1.0.0-pre.9 with Addressables 1.18.9. Confirm actual player
metadata and inspect the shipped localization catalog and UnityFS headers.
There is no publisher SHA256; measure the bytes, do not authenticate them.
"""
import argparse,base64,hashlib,json,re,stat,struct,sys,tempfile,urllib.parse,urllib.request,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r19"))
import real_matrix as r19
from player import relative_parts,digest
URL="https://github.com/UnityTechnologies/open-project-1/releases/download/0.8-alpha/UOP1_ChopChop_08alpha_Win.zip"
SIZE=511089711
RELEASE_ID=44906661
ASSET_ID=38868798
VERSION="2020.3.12f1"
SOURCE="https://raw.githubusercontent.com/UnityTechnologies/open-project-1/0.8-alpha/UOP1_Project/Assets/AddressableAssetsData/AssetGroups/"
GROUPS={
    "Localization-String-Tables-English (en).asset":"910c5177769bd3303ec75f0dca86a613c5724a50",
    "Localization-String-Tables-English.asset":"c8625b28e7920d83c9796cb93dce870250d5a954",
}
EXPECTED={"Inventory Item Description_en","Actors_en","Scene Names_en","Questline Dialogue_en",
    "Critters_en","Inventory Item Name_en","Buttons_en","InventoryMisc_en","UI Misc_en","Interactions_en"}
MAX_CATALOG=16*1024*1024

def download(path):
    h=hashlib.sha256();size=0
    with urllib.request.urlopen(urllib.request.Request(URL,headers={"User-Agent":"Servidor-R26-readonly-QA"}),timeout=120) as src,path.open("xb") as out:
        for block in iter(lambda:src.read(1024*1024),b""):
            size+=len(block)
            if size>SIZE:raise ValueError("publisher-size")
            h.update(block);out.write(block)
    if size!=SIZE:raise ValueError("publisher-size")
    return h.hexdigest()

def source_addresses():
    result=set()
    for name,pin in GROUPS.items():
        with urllib.request.urlopen(SOURCE+urllib.parse.quote(name),timeout=60) as f:raw=f.read(65537)
        if len(raw)>65536 or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=pin:
            raise ValueError("source-group-pin")
        result.update(re.findall(r"^\s*m_Address:\s*(.+?)\s*$",raw.decode("utf8"),re.M))
    if result!=EXPECTED:raise ValueError("source-addresses")
    return result

def catalog_evidence(raw,addresses):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_CATALOG:raise ValueError("catalog-size")
    doc=json.loads(raw.decode("utf-8-sig"))
    if not isinstance(doc,dict) or not isinstance(doc.get("m_InternalIds"),list) or not isinstance(doc.get("m_KeyDataString"),str):
        raise ValueError("unsupported-addressables-catalog")
    ids=doc["m_InternalIds"]
    if not 0<len(ids)<=100000 or any(not isinstance(i,str) or len(i)>4096 for i in ids):
        raise ValueError("catalog-internal-id-bounds")
    keys=base64.b64decode(doc["m_KeyDataString"],validate=True)
    if not 0<len(keys)<=MAX_CATALOG:raise ValueError("catalog-keys")
    # Exact length-prefixed address byte sequences, not arbitrary substring
    # matches. This establishes catalog presence, not entry-to-bundle links.
    observed=[]
    for address in sorted(addresses):
        variants=[address.encode("utf8"),address.encode("utf-16-le")]
        if any(struct.pack("<I",len(v))+v in keys for v in variants):
            observed.append(address)
    bundles=sorted({i.replace("\\","/").rsplit("/",1)[-1] for i in ids
        if "localization-string-tables" in i.casefold() and i.casefold().endswith(".bundle")})
    if any(not re.fullmatch(r"[A-Za-z0-9_.() -]{1,240}\.bundle",name,re.I) for name in bundles):
        raise ValueError("bundle-name")
    return {"key_bytes":len(keys),"internal_ids":len(ids),"source_addresses_observed":observed,
        "localization_bundle_ids":bundles,"catalog_sha256":hashlib.sha256(raw).hexdigest()}

def bundle_header(raw,size):
    if not raw.startswith(b"UnityFS\0") or len(raw)<36:raise ValueError("unityfs-signature")
    version=struct.unpack_from(">I",raw,8)[0];p=12
    revisions=[]
    for _ in range(2):
        q=raw.find(b"\0",p)
        if q<p or q-p>80:raise ValueError("unityfs-version")
        revisions.append(raw[p:q].decode("ascii"));p=q+1
    if version not in (6,7,8) or p+20>len(raw):raise ValueError("unityfs-header")
    reported,compressed,uncompressed,flags=struct.unpack_from(">QIII",raw,p)
    if reported!=size or not 0<compressed<size or not 0<uncompressed<=64*1024*1024:
        raise ValueError("unityfs-bounds")
    return {"format":version,"engine_revision":revisions[1],"declared_size":reported,
        "metadata_compressed_bytes":compressed,"metadata_uncompressed_bytes":uncompressed}

def inspect_catalog(path,addresses):
    with zipfile.ZipFile(path) as z:
        items={};seen=set()
        if len(z.infolist())>40000:raise ValueError("zip-count")
        for info in z.infolist():
            name=info.filename.rstrip("/");relative_parts(name)
            if name.casefold() in seen or stat.S_ISLNK(info.external_attr>>16) or info.flag_bits&1:
                raise ValueError("zip-entry")
            seen.add(name.casefold())
            if not info.is_dir():items[name.casefold()]=info
        catalogs=[i for name,i in items.items() if re.search(r"_data/streamingassets/aa/(?:[^/]+/)*catalog(?:_[^/]+)?\.json$",name)]
        if len(catalogs)!=1 or not 0<catalogs[0].file_size<=MAX_CATALOG:raise ValueError("catalog-identity")
        result=catalog_evidence(z.read(catalogs[0]),addresses)
        prefix=catalogs[0].filename.casefold().split("/streamingassets/aa/")[0]+"/streamingassets/aa/"
        bundles={}
        for name in result["localization_bundle_ids"]:
            choices=[i for key,i in items.items() if key.startswith(prefix) and key.rsplit("/",1)[-1]==name.casefold()]
            if len(choices)!=1:raise ValueError("localization-bundle-identity:"+name)
            entry=choices[0]
            if not 0<entry.file_size<=64*1024*1024:raise ValueError("localization-bundle-size")
            h=hashlib.sha256()
            with z.open(entry) as f:
                raw=f.read(256);info=bundle_header(raw,entry.file_size);h.update(raw)
                for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
            bundles[name]={**info,"sha256":h.hexdigest()}
        result["bundles"]=bundles
        return result

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",required=True,type=Path);v=a.parse_args()
    result={"schema":"unity-r26-il2cpp-catalog-discovery-v1","pass":False,"release_id":RELEASE_ID,
        "asset_id":ASSET_ID,"publisher_sha256_available":False,"executed":False,"native_translation_certified":False}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r26-chop-") as d:
            root=Path(d);path=root/"publisher.zip";pin=download(path)
            result["measured_archive_sha256"]=pin
            row={"version":VERSION,"variant":"official-demo","arch":"x64","backend":"il2cpp","size":SIZE,"sha256":pin}
            detection=r19.examine(path,root/"metadata",row)
            result["player"]=detection
            if not detection["pass"]:raise RuntimeError("official-il2cpp-identity")
            addresses=source_addresses()
            result["catalog"]=inspect_catalog(path,addresses)
            result["pass"]=(set(result["catalog"]["source_addresses_observed"])==addresses and bool(result["catalog"]["bundles"]))
            if not result["pass"]:raise RuntimeError("official-localization-catalog-hold")
    except Exception as e:
        result["failure"]=type(e).__name__+":"+str(e)[:180];raise
    finally:
        v.out.write_text(json.dumps(result,indent=2),encoding="utf8")
        print("UNITY_R26_IL2CPP_CATALOG "+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
