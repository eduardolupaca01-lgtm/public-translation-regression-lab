"""Local-only OCR of identified UI texture assets. No screenshot capture.
GAX = encrypted PNG on validated samples. Only alter labels with provably
simple background and exact recognized wording. Retain native dimensions/format.
"""
from pathlib import Path
import io,os,json,re,subprocess,tempfile,collections,time
from PIL import Image,ImageDraw,ImageFont,ImageStat
from anim_codec import decrypt,encrypt,stored_key
from scenario import MENU
import transaction as tx

NAMES={'spselectcustom.gax','spflowhelp1.gax','spflowhelp2.gax','spflowhelp2.png','sspflowhelp1.png'}
UI_MAX=32
def inventory(root):
    # Search only immediate resource dirs; paired PNG means an existing
    # native substitution, not a license to scan or edit every CG.
    out=[]
    dirs=[root]+[p for p in root.iterdir() if tx.dirsafe(p) and p.name not in ('IA Traductora','help','movie','save','savedata')]
    for folder in dirs:
        for p in folder.iterdir():
            if not tx.regular(p) or p.stat().st_size>tx.MAX:continue
            paired=p.suffix.lower()=='.png' and tx.regular(p.with_suffix('.gax.old'))
            if p.name.lower() in NAMES or paired:out.append(p.relative_to(root).as_posix())
    return sorted(set(out))[:UI_MAX]
def image(raw,encrypted):
    b=decrypt(raw) if encrypted else raw
    with Image.open(io.BytesIO(b)) as im:
        if im.format!='PNG' or im.width>4096 or im.height>4096 or im.width*im.height>12000000:raise ValueError('ANIM_UI_PNG')
        im.load();return im.convert('RGBA')
def encode(im,raw,encrypted):
    f=io.BytesIO();im.save(f,format='PNG');b=f.getvalue()
    return encrypt(b,stored_key(raw)) if encrypted else b
def norm(s):return ' '.join(s.strip().casefold().split())
def read_ocr(im,script,stop):
    flag=0x08000000 if os.name=='nt' else 0
    with tempfile.TemporaryDirectory(prefix='ia-anim-ocr-') as tmp:
        p=Path(tmp)/'ui.png';im.save(p)
        from anim_worker import OwnedJob
        job=OwnedJob();proc=None
        try:
            proc=job.spawn(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(script),'-Image',str(p),'-Language','en-US'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            until=time.monotonic()+15
            while not stop.is_set() and time.monotonic()<until:
                try:out,_=proc.communicate(timeout=.2);break
                except subprocess.TimeoutExpired:pass
            else:raise ValueError('ANIM_OCR_CANCELLED')
            if proc.returncode:raise ValueError('ANIM_OCR_UNAVAILABLE')
            d=json.loads(out.decode('utf-8-sig'))
        finally:
            job.close()
            if proc:proc.wait(timeout=2)
        if not isinstance(d.get('lines'),list):raise ValueError('ANIM_OCR_RESPONSE')
        return d['lines'][:200]
def paint(im,box,dst):
    x,y,w,h=box;pad=3
    if not 12<=w<=im.width*.9 or not 9<=h<=100 or not 0<=x-pad<x+w+pad<=im.width or not 0<=y-pad<y+h+pad<=im.height:return False
    l,t,r,b=x-pad,y-pad,x+w+pad,y+h+pad
    border=list(im.crop((l,t,r,t+1)).getdata())+list(im.crop((l,b-1,r,b)).getdata())+list(im.crop((l,t,l+1,b)).getdata())+list(im.crop((r-1,t,r,b)).getdata())
    # Transparent glyph atlas or genuinely flat background only.
    alpha=[p[3] for p in border]
    pix=im.crop((l,t,r,b));col=collections.Counter(border).most_common(1)[0][0]
    if max(alpha)<=8:
        bg=(0,0,0,0);visible=[p for p in pix.getdata() if p[3]>230]
        if len(visible)<8:return False
        fg=collections.Counter(visible).most_common(1)[0][0]
    elif min(alpha)>=250 and max(max(abs(p[i]-col[i]) for i in range(3)) for p in border)<=18:
        bg=col;fg=(250,250,250,255) if sum(col[:3])<400 else (20,20,20,255)
    else:return False
    font=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'segoeui.ttf'
    draw=ImageDraw.Draw(im)
    for size in range(min(h+2,78),max(8,int(h*.5))-1,-1):
        try:f=ImageFont.truetype(str(font),size)
        except OSError:return False
        a=draw.textbbox((0,0),dst,font=f)
        if a[2]-a[0]<=w+2 and a[3]-a[1]<=h+2:break
    else:return False
    # Erase old glyphs in the resource itself; no moving buttons or overlays.
    draw.rectangle((l,t,r-1,b-1),fill=bg)
    draw.text((x+(w-(a[2]-a[0]))/2-a[0],y+(h-(a[3]-a[1]))/2-a[1]),dst,font=f,fill=fg)
    return True
def prepare(root,side,script,options,lookup,stop):
    results=[];stats={'inventory':0,'prepared':0,'labels':0,'pending':0,'errors':0}
    for rel in inventory(root):
        if stop.is_set():break
        stats['inventory']+=1
        try:
            p=tx.target(root,rel);raw=tx.read(p);encrypted=p.suffix.casefold()=='.gax';im=image(raw,encrypted)
            lines=read_ocr(im,script,stop);changed=0
            for line in lines:
                text=line.get('text','');key=norm(text)
                dst=MENU.get(key)
                if dst is None and key in options:dst=lookup(options[key])
                if not dst or norm(dst)==key:continue
                if paint(im,tuple(int(line[k]) for k in ('x','y','w','h')),dst):changed+=1
                else:stats['pending']+=1
            if changed:
                b=encode(im,raw,encrypted)
                if image(b,encrypted).size!=im.size:raise ValueError('ANIM_UI_ROUNDTRIP')
                results.append(tx.row(side,rel,raw,b));stats['prepared']+=1;stats['labels']+=changed
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):stats['errors']+=1
        tx.report(side,'graphics-v1.json',rows=results,**stats)
    tx.report(side,'graphics-v1.json',rows=results,**stats)
    return stats
