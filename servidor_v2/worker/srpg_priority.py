"""Typed SRPG scene priority and explicit same-game memory recovery.
No title-specific dialogue, inferred executable code, or unknown event data.
"""
from collections import defaultdict
import json,re,os
from pathlib import Path
from srpg_ra_runtime import bounded,unique,SrpgError,atomic,ordinary,TOKEN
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

def base_name(name):
    low=name.lower()
    return low.startswith('base/') and any(token in low for token in ('event','talk','communication','opening','auto'))

def ordered_sources(values):
    """Front-load actual opening/base events, round-robin by event page.
    A long map cannot starve all early tutorials in unrelated base pages.
    Subsequent visible-message and active-map hints override this order."""
    groups=event_groups(values);rank={};order=0
    positions={};choice=set()
    for group,rows in groups.items():
        for i,(path,s) in enumerate(rows):positions[(group[0],path)]=i
        commands=values[group[0]]
        try:
            for part in group[1]:commands=commands[part]
            if isinstance(commands,list) and any(isinstance(c,dict) and c.get('type')=='choice' for c in commands[:4]):
                choice.add(group)
        except (IndexError,KeyError,TypeError):pass
    for name,value in sorted(values.items()):
        low=name.lower()
        for path,s in locations(value):
            if s not in rank and len(rank)>=50000:continue
            is_data=len(path)>=3 and path[-2]=='data'
            pos=positions.get((name,path),0)
            tier=8;sub=0
            if low=='commandlayout/title.json' or low in ('titles.json','difficulties.json'):tier=0
            elif is_data and (name,path[:-3]) in choice and pos<4:tier=1;sub=pos
            elif is_data and base_name(name):
                tier=2 if pos<12 else 4;sub=pos
            elif is_data and any(x in path for x in ('openingEvents','autoEvents','communicationEvents')):
                tier=3 if pos<6 else 6;sub=pos
            elif low.startswith(('commandlayout/','commandstrings/')) or low in ('items.json','weapons.json','skills.json','states.json','classes.json','players.json','shoplayout.json'):tier=4
            elif is_data and low.startswith('maps/'):tier=5 if pos<4 else 7;sub=pos
            elif is_data:tier=7;sub=pos
            value_rank=(tier,sub,order)
            if s not in rank or value_rank<rank[s]:rank[s]=value_rank
            order+=1
    return sorted(rank,key=rank.get)

def scene_sources(values,scene,map_hint):
    """Round-robin across actual event pages, not the first 96 rows of
    one large catalog. A map hint is a read-only native ID."""
    names=[]
    if scene==2:names.extend(n for n in values if base_name(n))
    if map_hint:
        ident=map_hint-1
        names.extend(n for n,v in values.items() if n.lower().startswith('maps/') and isinstance(v,dict) and v.get('id')==ident)
    selected={n:values[n] for n in dict.fromkeys(names)}
    groups=list(event_groups(selected).values());result={}
    for pos in range(12):
        for rows in groups:
            if pos<len(rows):
                result.setdefault(rows[pos][1],None)
                if len(result)>=256:return tuple(result)
    return tuple(result)

# These exact native delay controls affect the live parser only. Removing
# them from a detached presentation page cannot replay waits or skip them
# in the actual game state. Voice, variables, speed and other commands
# remain unsupported in presentation-only derivation.
VISUAL_WAIT=re.compile(r'\\(?:wa\[[0-9]{1,5}\]|[._])')
def message_pages(text,rows=3,keep_empty=False):
    """Exact presentation-only submessages. The inspected native profile
    advances by three rows, including blank separators. No timed or variable
    commands qualify. Other native page sizes can still request their exact
    rows at runtime. Never use these pieces for native archive replacement."""
    if not isinstance(text,str) or not 1<=rows<=8:return ()
    text=VISUAL_WAIT.sub('',canonical(text))
    if len(text)>4800 or '\\' in re.sub(r'\\C\[[0-9]{1,3}\]','',text):return ()
    lines=text.split('\n');out=[];active=0
    for i in range(0,len(lines),rows):
        group=lines[i:i+rows]
        initial=active
        for line in group:
            for code in re.findall(r'\\C\[([0-9]{1,3})\]',line):active=int(code)
        while group and group[-1]=='':group.pop()
        if not group:
            if keep_empty:out.append('')
            continue
        page='\n'.join(group)
        if initial:page='\\C[%d]'%initial+page
        if active:page+='\\C[0]'
        if keep_empty or lang(page):out.append(page)
    return tuple(out)

def page_inventory(values):
    result={};parents={}
    for group,rows in event_groups(values).items():
        for path,source in rows:
            command=values[group[0]]
            try:
                for part in path[:-2]:command=command[part]
                if not isinstance(command,dict) or command.get('type')!='message':continue
            except (KeyError,TypeError,IndexError):continue
            # Restrict to typed message records, never derive from choices.
            # Only multi-row strings create useful independent pages.
            if '\n' not in canonical(source):continue
            pages=message_pages(source)
            if not pages or pages==(canonical(source),):continue
            for i,page in enumerate(pages):
                if len(result)>=40000 and page not in result:continue
                following=tuple(dict.fromkeys(pages[i+1:i+4]))
                if page in result and result[page]!=following:result[page]=()
                else:result[page]=following
                if page in parents and parents[page]!=source:parents[page]=None
                else:parents[page]=source
    return result,parents

def derived_page_pairs(source,target):
    """Derive exact reusable visual pages only from a fully accepted pair.
    Preserve every native control in the full source; do not infer missing
    translations or alter the project archive with page fragments."""
    if not valid_pair(source,target):return ()
    a=message_pages(source,keep_empty=True);b=message_pages(target,keep_empty=True)
    if not a or len(a)!=len(b):return ()
    result=[]
    for s,t in zip(a,b):
        if s and t and s!=canonical(source) and valid_pair(s,t):result.append((s,t))
    return tuple(result)

def seed_pages(mem,entries,allowed):
    # Do not overwrite a prior independently accepted page. Repeated pages
    # with incompatible translations are ambiguous, not a reusable match.
    found={};conflict=set()
    for s,t in entries.items():
        for page,out in derived_page_pairs(s,t):
            if page not in allowed:continue
            if page in found and found[page]!=out:conflict.add(page)
            else:found[page]=out
    rows=[(lang(s),s,t) for s,t in found.items() if s not in conflict and not valid_pair(s,mem.get(lang(s),s))]
    if rows:mem.put_many(rows)
    return len(rows)

def recovery_sources(values,sources=None):
    result=set(ordered_sources(values) if sources is None else sources)
    result.update(page_inventory(values)[0])
    return result

def local_recovery_path(r,create=False):
    """Private Windows account cache. A fresh game folder does not erase
    accepted memory. All keys are exact original game/executable SHA256."""
    if os.name!='nt' or not os.environ.get('LOCALAPPDATA'):return None
    a,b=r.get('data_sha256',''),r.get('original_sha256','')
    if not re.fullmatch('[0-9a-f]{64}',a) or not re.fullmatch('[0-9a-f]{64}',b):return None
    root=Path(os.environ['LOCALAPPDATA'])
    if not root.is_absolute():return None
    try:
        ordinary(root,True)
        for part in ('Servidor','SRPG','Memoria'):
            root=root/part
            if create:root.mkdir(exist_ok=True)
            ordinary(root,True)
        return root/(a+'-'+b+'.json')
    except (OSError,SrpgError):return None

def import_recovery(game,mem,r,values,sources=None,path=None):
    """Optional user-supplied JSON. Original identity and exact typed source
    membership are required; never import code, unknown paths or executable
    data. Existing accepted memory wins. Return actual imported row count."""
    path=path if path is not None else game/'SRPG-memoria.json'
    if not path.exists():return 0
    try:
        payload=json.loads(bounded(path,32*1024*1024),object_pairs_hook=unique)
        if payload.get('schema')!='srpg-memory-recovery-v1' or payload.get('game')!=r['data_sha256'] or payload.get('exe')!=r['original_sha256'] or payload.get('policy')!=POLICY:return -1
        rows=payload.get('rows')
        if not isinstance(rows,list) or len(rows)>50000:return -1
        sources=recovery_sources(values) if sources is None else sources;accepted={};batch=[]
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

def export_recovery(game,r,values,entries,path=None):
    """Durable, portable, data-only same-game memory. Never replace a file
    belonging to another game or an invalid/unknown schema. Preserve rows
    previously exported but not yet imported into the current SQLite file."""
    path=path if path is not None else game/'SRPG-memoria.json'
    try:
        sources=recovery_sources(values);saved={}
        identity={'schema':'srpg-memory-recovery-v1','game':r['data_sha256'],'exe':r['original_sha256'],'policy':POLICY}
        if path.exists() or path.is_symlink():
            existing=json.loads(bounded(path,32*1024*1024),object_pairs_hook=unique)
            if any(existing.get(k)!=v for k,v in identity.items()):return -1
            rows=existing.get('rows')
            if not isinstance(rows,list) or len(rows)>50000:return -1
            for row in rows:
                if not isinstance(row,list) or len(row)!=3:continue
                la,s,out=row
                if isinstance(s,str) and s in sources and la==lang(s) and valid_pair(s,out):saved[s]=out
        for s,out in entries.items():
            if s in sources and valid_pair(s,out):saved[s]=display_term(s) or out
        if not saved:return 0
        rows=[[lang(s),s,out] for s,out in sorted(saved.items())]
        raw=json.dumps(dict(identity,rows=rows),ensure_ascii=False,separators=(',',':')).encode('utf8')
        if len(raw)>32*1024*1024:return -1
        atomic(path,raw)
        return len(rows)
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
