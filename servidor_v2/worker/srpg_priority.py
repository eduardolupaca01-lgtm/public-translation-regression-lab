"""Typed SRPG scene priority and explicit same-game memory recovery.
No title-specific dialogue, inferred executable code, or unknown event data.
"""
from collections import defaultdict
import json,re
from srpg_ra_runtime import bounded,unique,SrpgError
from srpg_inplace_runtime import locations,lang,POLICY
from srpg_warm_index import valid_pair,display_term

def canonical(s):
    return s.replace('\r\n','\n').replace('\r','\n')

def aliases(sources):
    result={};ambiguous=set()
    for s in sources:
        k=canonical(s)
        if k in result and result[k]!=s:ambiguous.add(k)
        else:result[k]=s
    return {k:v for k,v in result.items() if k not in ambiguous}

def event_groups(values):
    groups=defaultdict(list)
    for name,value in values.items():
        for path,s in locations(value):
            if len(path)>=3 and path[-2]=='data':
                groups[(name,path[:-3])].append((path,s))
    return groups

def ordered_sources(values):
    """Menus and early choice prompts, base opening tutorials, then maps.
    Interleave first messages of distinct event groups; do not consume every
    dialogue of the first map before reaching a possible new-game prompt."""
    rank={};order=0;groups=event_groups(values)
    first={};choice=set()
    for group,rows in groups.items():
        if not rows:continue
        first[group]=rows[0][0]
        value=values[group[0]]
        try:
            for part in group[1]:value=value[part]
            if isinstance(value,list) and any(isinstance(c,dict) and c.get('type')=='choice' for c in value[:4]):
                choice.add(group)
        except (IndexError,KeyError,TypeError):pass
    for name,value in sorted(values.items()):
        low=name.lower()
        for path,s in locations(value):
            if s not in rank and len(rank)>=50000:continue
            tier=8
            is_data=len(path)>=3 and path[-2]=='data'
            group=(name,path[:-3]) if is_data else None
            if low=='commandlayout/title.json' or low in ('titles.json','difficulties.json'):tier=0
            elif is_data and group in choice and isinstance(path[-3],int) and path[-3]<4:tier=1
            elif low in ('base/autoevents.json','base/communicationevents.json','base/openingevents.json') and is_data:
                tier=2 if isinstance(path[0],int) and path[0]<20 else 5
            elif is_data and path==first.get(group) and any(x in path for x in ('openingEvents','autoEvents','communicationEvents')):tier=3
            elif low.startswith(('commandlayout/','commandstrings/')) or low in ('items.json','weapons.json','skills.json','states.json','classes.json','players.json','shoplayout.json'):tier=4
            elif is_data and low.startswith('maps/'):tier=6
            elif is_data:tier=7
            value_rank=(tier,order)
            if s not in rank or value_rank<rank[s]:rank[s]=value_rank
            order+=1
    return sorted(rank,key=rank.get)

def scene_sources(values,scene,map_hint):
    """Only catalog data for the actual map or base scene. Hint is read-only."""
    names=[]
    if scene==2:
        names.extend(n for n in values if n.lower() in ('base/autoevents.json','base/openingevents.json','base/communicationevents.json','base/talkevents.json','base/placeevents.json'))
    if map_hint:
        ident=map_hint-1
        names.extend(n for n,v in values.items() if n.lower().startswith('maps/') and isinstance(v,dict) and v.get('id')==ident)
    result={}
    # First event messages/choices before names and speculative later maps.
    for n in names:
        for path,s in locations(values[n]):
            if len(path)>=3 and path[-2]=='data':
                result.setdefault(s,None)
                if len(result)>=96:return tuple(result)
    return tuple(result)

def import_recovery(game,mem,r,values):
    """Optional user-supplied JSON. Original identity and exact typed source
    membership are required; never import code, unknown paths or executable
    data. Existing accepted memory wins. Return actual imported row count."""
    path=game/'SRPG-memoria.json'
    if not path.exists():return 0
    try:
        payload=json.loads(bounded(path,32*1024*1024),object_pairs_hook=unique)
        if payload.get('schema')!='srpg-memory-recovery-v1' or payload.get('game')!=r['data_sha256'] or payload.get('exe')!=r['original_sha256'] or payload.get('policy')!=POLICY:return -1
        rows=payload.get('rows')
        if not isinstance(rows,list) or len(rows)>50000:return -1
        sources=set(ordered_sources(values));accepted={};batch=[]
        for row in rows:
            if not isinstance(row,list) or len(row)!=3:continue
            la,s,out=row
            if not isinstance(s,str) or s not in sources or la!=lang(s) or not valid_pair(s,out):continue
            if s in accepted and accepted[s]!=(la,out):return -1
            accepted[s]=(la,out)
        for s,(la,out) in accepted.items():
            if not valid_pair(s,mem.get(la,s)):batch.append((la,s,display_term(s) or out))
        if batch:mem.put_many(batch)
        return len(batch)
    except (OSError,ValueError,TypeError,KeyError,SrpgError):return -1

def font_fit_bytes(values):
    """Use only existing fonts in the exact same family and style.
    Metadata differences other than label, size and ID exclude a candidate.
    """
    fonts=values.get('fonts.json',[])
    if not isinstance(fonts,list) or len(fonts)>256:return b'SRPG_FIT1\t0\nEND\n'
    eligible={}
    for f in fonts:
        if not isinstance(f,dict):continue
        ident,size,family=f.get('id'),f.get('fontSize'),f.get('fontName')
        if type(ident) is not int or not 0<=ident<=65535 or type(size) is not int or not 12<=size<=96 or not isinstance(family,str) or not family:continue
        if ident in eligible:return b'SRPG_FIT1\t0\nEND\n'
        style={k:v for k,v in f.items() if k not in ('id','name','fontSize')}
        eligible[ident]=(size,style)
    rows=[]
    for ident,(size,style) in sorted(eligible.items()):
        matches=[(other,smaller) for other,(smaller,other_style) in eligible.items() if other_style==style and smaller<size and smaller*100>=size*72]
        matches.sort(key=lambda x:(-x[1],x[0]))
        if matches:rows.append(str(ident)+'\t'+str(size)+'\t'+','.join('%d:%d'%v for v in matches[:8])+'\n')
        if len(rows)>=32:break
    return ('SRPG_FIT1\t%d\n'%len(rows)+''.join(rows)+'END\n').encode('ascii')
