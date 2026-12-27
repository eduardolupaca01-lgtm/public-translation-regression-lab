"""Separate UI evidence from dialogue. Only selected groups reach OPUS."""
import re
from pathlib import Path
from PIL import Image
from visual import bounds,region_lines,offset_rows,ui_label,label_key
from kag import JP

def intersects(a,b):
    _,x,y,w,h=a
    _,xx,yy,ww,hh=b
    return x<xx+ww and xx<x+w and y<yy+hh and yy<y+h

def clean_text(s):
    s=s.strip().strip('▶▸►»›▼▽◆♦■▾').strip()
    s=s.translate({8216:39,8217:39,8220:34,8221:34})
    s=re.sub(r"\s+([,?.!])",r"\1",s)
    return re.sub(r"""([.?!])\s+(["']+)$""",r"\1\2",s)

def plausible(s):
    if not s or len(s)>480 or re.search(r'(?i:kirikiri|traductora|\bOPUS\b)|[a-z][A-Z]{2,}[a-z]',s):return False
    if len([c for c in s if c.isalpha()])<max(2,len(s)*.48):return False
    if len(set(s.casefold().strip()))<2 or re.search(r'(\S)\1{5,}',s):return False
    # A toolbar written as a single OCR line is never prose.
    tokens=s.split()
    menu=sum(bool(ui_label(t)) or t.casefold() in ('replay','scene','quick','game','data','cg') for t in tokens)
    if menu>=2 and (menu*3>=len(tokens) or '|' in s or s.isupper()):return False
    return not re.search(r'(?i)\b(?:config|quicksave|qload)\b.*\b(?:game|end|load|replay|save)\b',s)

def sentence(s):
    if not plausible(s):return False
    if JP.search(s):
        return len(JP.findall(s))>=5 or len(JP.findall(s))>=2 and bool(re.search(r'[。？！「」]',s))
    words=re.findall(r"[A-Za-z]+(?:'[a-z]+)?",s)
    if len(words)>=3 and sum(len(v)>1 for v in words)>=2:return True
    return (
        len(words)>=1 and sum(map(len,words))>=3 and not (len(words)==1 and words[0].isupper()) and bool(re.search(r"""[!?.]["']*$""",s)))

def dialogue(lines,w,h,known):
    # Only the lower message band. Reject the right button column and bottom
    # status strip. A speaker name on a separate row cannot start a paragraph.
    rows=[]
    for s,x,y,bw,bh in sorted(lines,key=lambda a:(a[2],a[1])):
        s=clean_text(s)
        if not (.695*h<=y and y+bh<=.969*h and x<.61*w and x+bw<=.947*w):continue
        if not (max(8,h*.012)<=bh<=h*.065 and bw>=bh*1.15):continue
        if not plausible(s) or ui_label(s) or known(s):continue
        rows.append((s,x,y,bw,bh))
    blocks=[]
    for a in rows:
        s,x,y,bw,bh=a
        if blocks:
            block=blocks[-1]
            _,px,py,pw,ph=block[-1]
            if (len(block)<4 and .54*ph<=bh<=1.78*ph and
                .68*ph<=y-py<=ph+max(bh,ph)*1.32 and
                (abs(x-px)<=max(.044*w,1.8*ph) or abs(x+bw/2-px-pw/2)<w*.045) and
                y+bh-block[0][2]<=.225*h):
                block.append(a)
                continue
        if sentence(s):blocks.append([a])
    blocks=[b for b in blocks if sentence(bounds(b)[0]) and len(bounds(b)[0])<=480]
    return max(blocks,key=lambda b:sum(len(v[0]) for v in b),default=[])

def controls(lines,w,h,known,block=()):
    """A label must be a verified choice or part of a menu/choice cluster."""
    accepted=[]
    for a in lines:
        s,x,y,bw,bh=a
        if not (len(label_key(s))>=2 and bh<=min(105,.096*h) and bw<=.66*w and bw>=bh*.65):continue
        if block and intersects(a,bounds(block)):continue
        if not ui_label(s) and not known(s):continue
        if bw>max(3,len(label_key(s))*1.85)*bh:continue
        if any(intersects(a,b) for b in accepted):continue
        accepted.append(a)
    result=[]
    for a in accepted:
        s,x,y,bw,bh=a
        for b in accepted:
            t,l,u,r,v=b
            if a==b or label_key(s)==label_key(t) or not .44<=bh/v<=2.25:continue
            row=abs(y+bh/2-u-v/2)<=max(bh,v)*.7 and abs(x-l)<=max(bw,r)+.19*w
            col=(abs(x-l)<w*.06 or abs(x+bw/2-l-r/2)<w*.095) and abs(y-u)<h*.44
            if row or col:
                result.append([a])
                break
        else:
            if known(s) and y+bh<.72*h:result.append([a])
    return result[:32]

def toolbar(rows):
    # Accept intact runs of known UI labels even when a frame border becomes
    # an extra OCR word at either end. Never return the unknown words.
    from visual import combine_words
    out=[]
    for row in rows:
        words=row.get('words') or []
        run=[];i=0
        while i<len(words):
            a=words[i]
            pair=combine_words(words[i:i+2]) if i+1<len(words) else None
            if pair and label_key(a['text']) and label_key(words[i+1]['text']) and ui_label(pair['text']):
                run.append(pair);i+=2;continue
            if ui_label(a['text']):run.append(a)
            else:
                if len(run)>=2:out.extend(run)
                run=[]
            i+=1
        if len(run)>=2:out.extend(run)
    return out

def read_crop(ocr,img,box,path,light=False):
    l,t,r,b=box
    pick=img.crop(box)
    if light=='bar':
        pick=pick.convert('L').point(lambda x:0 if x>=150 else 255).convert('RGB')
    elif light:
        # High-luminance white and pale yellow glyphs with black outlines.
        pick=pick.convert('L').point(lambda x:0 if x>=195 else 255).convert('RGB')
    scale=min(3 if light=='bar' else 2.2,2400/max(pick.size))
    if scale!=1:pick=pick.resize((round(pick.width*scale),round(pick.height*scale)),Image.Resampling.LANCZOS)
    pick.save(path,compress_level=1)
    rows=offset_rows(ocr.read(path)['lines'],l,t,pick.width/(r-l),pick.height/(b-t))
    if light=='bar':rows=toolbar(rows)
    return region_lines(rows,img.width,img.height)

def read_message(ocr,img,directory,known):
    w,h=img.size
    for i,(left,top,right,bottom) in enumerate(((0,.725,.926,.957),(.012,.695,.946,.969))):
        box=(round(w*left),int(h*top),int(w*right),int(h*bottom))
        lines=read_crop(ocr,img,box,Path(directory)/('dialog%d.png'%i),not i)
        block=dialogue(lines,w,h,known)
        if block:return block,i+1
    return [],2

def stacked(lines):
    used=set();out=[]
    for a in lines:
        if a in used:continue
        s,x,y,bw,bh=a
        if label_key(s) in ('quick','back','new','save','load'):
            for b in lines:
                t,l,u,r,v=b
                if b in used or not .6*bh<=u-y<=2.35*bh:continue
                if abs(x+bw/2-l-r/2)>max(bw,r)*.32:continue
                joined=bounds([a,b])
                if ui_label(joined[0]):
                    used.add(b);a=joined;break
        out.append(a)
    return out

def read_controls(ocr,img,directory,known,block,cycle=0):
    from visual import merge_regions
    w,h=img.size
    # UI candidates require a known label and structural evidence. When a
    # message is present the menu scan stays at the edges of the client.
    boxes=[(0,0,w,h,False)] if not block else []
    boxes.append(((int(.77*w),int(.76*h),w,h,True),
                  (int(.94*w),int(.745*h),w,h,False),
                  (0,int(.94*h),w,h,'bar'))[cycle%3])
    lines=[]
    for i,(*box,light) in enumerate(boxes):
        found=read_crop(ocr,img,box,Path(directory)/('menu%d.png'%i),light)
        lines=merge_regions(lines,stacked(found))
    return controls(lines,w,h,known,block)

def mask_badge(img,hud,box,now):
    if getattr(hud,'native_rect',None) and now<getattr(hud,'native_until',0):
        img.paste((20,16,30),hud.native_rect)
    g=hud.geometry or {}
    if hud.shown and g.get('badge'):
        x,y,w,h=g['badge'];x-=box[0];y-=box[1]
        rect=(x,y,x+w,y+h)
        img.paste((20,16,30),rect)
        return rect
