"""Dice profile: actual catalog and scenario resources, plus read-only typed census."""
from pathlib import Path
from struct import unpack_from
from collections import Counter
from hashlib import sha256
import re, json
from catalogs import decode_locres,encode_locres,Scenario,Reader,FormatError
from container_index import PakIndex,IoIndex
from zen_profile import script_classes,package_exports
from pak_patch import build_patch
from translate import visible,fragments
from dialogues import DialogueIndex,scene_order

CULTURE="en"
PROFILE={"GoblinSlayerNF.exe":"d5eeba21c8695fee2372766d769fe9dc9b353d5d79645722ff549641660b45cd","pakchunk0-Windows.pak":"1889f77eb9d35aec4140c4d26da1bdedfc7c84a91e6d479f01dc118980f25f9d","pakchunk1-Windows.pak":"63380b76518b14d5bf3fb8cc5caf70a360280a0897b948efda47d97620880a74","pakchunk1-Windows.utoc":"48748fdec27371bbebf790ae90b6c7ae7af7b81191d712cb3def8565dba8c1fe","global.utoc":"5a9eab75a25e446a1c59101a97801ff38fe7a40f8d30ea34a36d84cf9455bdd2"}
def digest(p):
    with Path(p).open("rb") as f:return __import__("hashlib").file_digest(f,"sha256").hexdigest()
def check(exe):
    exe=Path(exe)
    if exe.name.lower()!="goblinslayernf.exe" or exe.parent.name.lower()!="win64" or exe.parent.parent.name.lower()!="binaries" or exe.parent.parent.parent.name.lower()!="dice":raise FormatError("PROFILE_PATH")
    paks=exe.parent.parent.parent/"Content"/"Paks"
    for n,h in PROFILE.items():
        path=exe if n.endswith(".exe") else paks/n
        if not path.is_file() or path.is_symlink() or digest(path)!=h:raise FormatError("PROFILE_HASH_"+n)
    if not all((paks/n).is_file() for n in ["global.ucas","pakchunk1-Windows.ucas"]):raise FormatError("IOSTORE_MISSING")
    return paks

class Resources:
    def __init__(self,paks,decoder):
        self.paks=Path(paks);self.decoder=decoder;self.catalogs={};self.scenes={};self.plain={};self.failures=[];self.counts=Counter();self.static_paths={}
        for i in (0,1):
            p=PakIndex(self.paks/f"pakchunk{i}-Windows.pak",decoder)
            for path in p.resources:
                if not path.startswith("../../../Dice/Content/"):continue
                if path.endswith("/Game.locres"):
                    self.catalogs[path]=decode_locres(p.read(path))
                elif path.endswith(".tab"):
                    raw=p.read(path)
                    if "/Scenario/" in path:self.scenes[path]=Scenario.read(raw)
                    else:
                        bom=raw.startswith(b"\xef\xbb\xbf");self.plain[path]=(bom,raw.decode("utf-8-sig"))
                elif path.endswith(".sc"):self.counts["scripts"]+=1
        self.counts.update({"catalogs":len(self.catalogs),"catalog_entries":sum(len(c.entries) for c in self.catalogs.values()),"scenes":len(self.scenes),"dialog_slots":sum(s.nonempty for s in self.scenes.values()),"other_tables":len(self.plain)})
        if self.counts["catalogs"]!=2 or self.counts["scenes"]!=39 or self.counts["scripts"]!=20:raise FormatError("PROFILE_RESOURCE_COUNTS")
        self.dialogues=DialogueIndex(self.scenes)
        self.en=next(c for p,c in self.catalogs.items() if "/en/" in p)
        self.en_by={(e.namespace,e.key,e.source_hash):e.text for e in self.en.entries}
    def add(self,work):
        for path,c in self.catalogs.items():
            for e in c.entries:work.add(self.en_by.get((e.namespace,e.key,e.source_hash),e.text),path,True)
        # Initial scene and English before later scenes; Japanese-only file also queued, no fake counterpart.
        for path,(bom,text) in sorted(self.plain.items(),key=lambda a:("_en.tab" not in a[0],a[0])):
            for part in re.split(r"[,\r\n]",text):work.add(part,path,True)
        for path,s in self.dialogues.ordered:
            for slot in s.slots:work.add(slot,path, "scenario01_en.tab" in path.lower())
        self.dialogues.prioritize_opening(work)
    def patch(self,work):
        entries={};counts=Counter()
        for path,c in self.catalogs.items():
            rep={}
            for e in c.entries:
                source=self.en_by.get((e.namespace,e.key,e.source_hash),e.text)
                # If English is still pending, retain actual language instead of English fallback.
                dst=work.translated(source)
                if dst!=source:rep[(e.namespace,e.key)]=dst
            if rep:
                new=encode_locres(c,rep);check=decode_locres(new)
                if len(check.entries)!=len(c.entries):raise FormatError("CATALOG_WRITE_VERIFY")
                entries[path]=new;counts["catalog_applied"]+=len(rep)
        for path,s in self.scenes.items():
            rep={}
            for idx,slot in enumerate(s.slots):
                dst=work.complete(slot)
                if dst!=slot:rep[idx]=dst
            if rep:
                raw=s.write(rep);assert len(Scenario.read(raw).slots)==len(s.slots)
                entries[path]=raw;counts["dialog_applied"]+=len(rep)
        for path,(bom,text) in self.plain.items():
            parts=re.split(r"(,|\r\n|\r|\n)",text)
            for i in range(0,len(parts),2):
                dst=work.translated(parts[i])
                if dst!=parts[i] and "," not in dst:parts[i]=dst;counts["other_applied"]+=1
            result="".join(parts)
            if result!=text:entries[path]=(b"\xef\xbb\xbf" if bom else b"")+result.encode("utf8")
        return build_patch(entries) if entries else None,dict(counts),entries

def fstrings(data):
    # Read-only prefetch: bounded FString with proper terminator; identifiers rejected.
    pattern=re.compile(rb"(?=(?:[\x00-\xff][\x00-\x08]\x00\x00|[\x00-\xff][\xf8-\xff]\xff\xff))")
    end=0
    for m in pattern.finditer(data):
        i=m.start()
        if i<end:continue
        n=unpack_from("<i",data,i)[0]
        if not (-2048<=n<=-2 or 5<=n<=2048):continue
        try:r=Reader(data);r.pos=i;s=r.string()
        except (ValueError,UnicodeError):continue
        if not all(c.isprintable() or c in "\r\n\t" for c in s) or not visible(s):continue
        # For gameplay cache only; require phrase or Japanese, not internal asset name.
        if not (" " in s or any("\u3040"<=x<="\u9fff" for x in s)):continue
        end=r.pos;yield s

def prefetch(paks,decoder,work,stop):
    result={"data_tables":0,"string_tables":0,"widgets":0,"named_paths":0,"packages":0,"candidates":0,"errors":[]}
    try:
        for p in sorted(Path(paks).glob("pakchunk*.utoc")):
            if stop.is_set():break
            i=IoIndex(p,decoder);result["named_paths"]+=len(i.resources)
        classes=script_classes(IoIndex(Path(paks)/"global.utoc",decoder))
        i=IoIndex(Path(paks)/"pakchunk1-Windows.utoc",decoder)
        for path in i.resources:
            if stop.is_set():break
            if not path.endswith(".uasset"):continue
            try:
                flags,exports=package_exports(i,path,classes);result["packages"]+=1
                for e in exports:
                    if e.class_name=="DataTable":result["data_tables"]+=1
                    elif e.class_name=="StringTable":result["string_tables"]+=1
                    elif e.class_name=="TextBlock":result["widgets"]+=1
                    # Only typed data and widget exports; no modifications to IoStore.
                    if "/data/" in path and (e.class_name=="DataTable" or e.class_name.endswith("Asset")) and e.size<4*1024*1024 and ("_en.uasset" in path or "/ui/" in path):
                        for s in fstrings(i.read_range(i.resources[path].index,e.offset,e.size)):
                            work.add(s,path,True);result["candidates"]+=1
            except Exception as e:result["errors"].append({"resource":path,"reason":type(e).__name__})
    except Exception as e:result["errors"].append({"resource":"IoStore","reason":type(e).__name__})
    return result
