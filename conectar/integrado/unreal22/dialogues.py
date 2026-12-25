"""Dice ADV presentation sources. No game text is embedded in this module."""
import re
from pathlib import PurePosixPath
from translate import CONTROL,fragments,key,replace

# Exact signatures verified from the supplied PE's reflection metadata and the
# cooked Blueprint imports. The hooks use reflected FString/TArray properties,
# never fixed addresses, raw object offsets or executable changes.
HOOKS={
 "talk":"/Script/KinoshitaLib.AdventureBase:TalkStart",              # int32 StartRow
 "row":"/Script/KinoshitaLib.AdventureBase:SetTextRow",               # FString SourceText
}
SPEAKER_VOICE=re.compile(r"#[NV]\([^\r\n)]*\)",re.I)
SCENE_FILE=re.compile(r"^(?:scenario\d{2}|battle(?:_ev_\d+)?)(?:_en)?\.tab$",re.I)

def scene_name(path):
    name=PurePosixPath(path.replace("\\","/")).name.lower()
    if name.endswith(".sc"):name=name[:-3]+".tab"
    return name if SCENE_FILE.fullmatch(name) else None

def scene_order(path):
    name=scene_name(path) or ""
    # Opening story before other events, language EN first (first launch);
    # active scene hook later prioritizes whichever resource game uses.
    return (not name.startswith("scenario01"),not name.endswith("_en.tab"),name)

def normalized(text):return text.replace("\r\n","\n").replace("\r","\n")

def variants(source,target):
    """Exact variants for native full slot and its parsed visible body."""
    out={}
    pairs=[(source,target),(normalized(source),normalized(target))]
    for a,b in list(pairs):
        pairs.append((SPEAKER_VOICE.sub("",a),SPEAKER_VOICE.sub("",b)))
    for a,b in list(pairs):
        pairs.append((a.strip(),b.strip()))
        pairs.append((normalized(a).strip(),normalized(b).strip()))
    for a,b in pairs:
        if a and a!=b and list(fragments(a)) and len(a.encode("utf8"))<=28000 and len(b.encode("utf8"))<=28000:
            out[a]=b
    return out

class DialogueIndex:
    def __init__(self,scenes):
        self.scenes={scene_name(p):(p,s) for p,s in scenes.items() if scene_name(p)}
        self.ordered=sorted(scenes.items(),key=lambda x:scene_order(x[0]))
        self.startup=[]
        for name in ("scenario01_en.tab","scenario01.tab"):
            if name in self.scenes:
                p,s=self.scenes[name]
                self.startup.extend((p,slot) for slot in [v for v in s.slots if list(fragments(v))][:24])
        self.surfaces=tuple(dict.fromkeys(slot for _,s in self.ordered for slot in s.slots if list(fragments(slot))))
        # Original text stays local. Hash keys let the publisher test readiness
        # cheaply, without re-running OPUS or splitting all slots every pulse.
        self.dependencies={s:tuple(key(f) for f in fragments(s)) for s in self.surfaces}
        self.source_locations={}
        for p,s in self.ordered:
            for idx,slot in enumerate(s.slots):
                if slot in self.dependencies:
                    self.source_locations.setdefault(slot,(p,idx))
                    self.source_locations.setdefault(normalized(slot),(p,idx))
                    self.source_locations.setdefault(SPEAKER_VOICE.sub("",normalized(slot)).strip(),(p,idx))
    def prioritize_opening(self,work):
        for p,s in reversed(self.startup):work.add(s,p,True,urgent=True)
    def prioritize_scene(self,work,filename,offset=0,window=40):
        name=scene_name(filename)
        if filename.lower().endswith(".sc") and name:
            english=name[:-4]+"_en.tab"
            if english in self.scenes:
                self.prioritize_scene(work,name,offset,window)
                name=english
        pair=self.scenes.get(name)
        if not pair:return None
        p,s=pair;start=max(0,min(int(offset),len(s.slots)))
        for slot in reversed(s.slots[start:start+window]):work.add(slot,p,True,urgent=True)
        return p
    def prioritize_after(self,work,s):
        loc=self.source_locations.get(s) or self.source_locations.get(normalized(s))
        if not loc:return None
        p,i=loc;self.prioritize_scene(work,p,i+1,20);return p
    def opening_status(self,work):
        with work.lock:
            needed=[s for _,s in self.startup]
            ready=sum(all(k in work.mem for k in self.dependencies[s]) for s in needed)
        return ready,len(needed)
