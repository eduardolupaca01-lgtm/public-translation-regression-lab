"""Ren'Py 8.5.3 pilot: timestamp-indexed transparent PNG repair and native text."""
import bisect,json,math,re,stat,sys
from pathlib import Path
from collections import OrderedDict
SCHEMA="ia-renpy-video-r3-neural2"
SIDE="IA Traductora RenPy Video R3"
HOOK="ia_servidor_video_r3"
STATS={"painted":0,"gap":0,"starts":set(),"errors":0}
def safe_rel(s):
    return isinstance(s,str) and 0<len(s)<=1024 and not any(x in s for x in ("\\",":","\x00")) and all(x not in ("",".","..") for x in s.split("/"))
def ordinary(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400
    except OSError:return False
def load(root):
    game=root/"game";p=root/SIDE/"natural.json"
    if not ordinary(p) or p.stat().st_size>64*1024*1024:return {}
    data=json.loads(p.read_text("utf8"))
    if data.get("schema")!=SCHEMA:return {}
    out={}
    for name,v in data["videos"].items():
        try:
            if not safe_rel(name) or not safe_rel(v["container"]) or not re.fullmatch("[a-f0-9]{24}-[a-f0-9]{12}",v["folder"]):continue
            src=game/v["container"];s=src.stat()
            if not ordinary(src) or not src.resolve().is_relative_to(game.resolve()) or [s.st_size,s.st_mtime_ns]!=v["stamp"]:continue
            w,h=v["width"],v["height"];x,y,rw,rh=v["roi"]
            if not (32<=w<=4096 and 32<=h<=2160 and 0<=x<x+rw<=w and .55*h<=y<y+rh<=h):continue
            times=tuple(v["times"])
            if not 0<len(times)<=10800 or times[0]!=0 or any(not isinstance(t,(int,float)) or not math.isfinite(t) for t in times) or any(b<=a for a,b in zip(times,times[1:])):continue
            cues=[];last=0
            for c in v["cues"]:
                a,b=c["start"],c["end"];f,l=c["first"],c["last"];r=c["rect"];t=c["target"]
                if not (0<=f<l<=len(times) and last<=a<b and a==times[f] and len(r)==4 and 0<=r[0]<r[2]<=1 and .60<=r[1]<r[3]<=1 and isinstance(t,str) and 0<len(t)<=1600 and not any(z in t for z in "{}[]\\\x00")):raise ValueError("Cue")
                if l<len(times) and b>times[l]+.001:raise ValueError("PTS")
                cues.append(c);last=b
            out[name]=(v,times,tuple(c["start"] for c in cues),cues)
        except (ValueError,KeyError,TypeError,OSError,OverflowError):continue
    return out
def select(record,pos):
    if record is None or not isinstance(pos,(float,int)) or not math.isfinite(pos) or pos<0:return None
    v,times,starts,cues=record;i=bisect.bisect_right(starts,pos)-1
    if i<0:return None
    c=cues[i];frame=bisect.bisect_right(times,pos)-1
    if not c["start"]<=pos<c["end"] or not c["first"]<=frame<c["last"]:return None
    return v,c,frame
def install(engine):
    if not str(getattr(engine,"version_only","")).startswith("8.5.3."):return False
    root=Path(engine.config.basedir);catalog=load(root)
    if not catalog:return False
    video=engine.display.video;api=engine.display.render;cls=video.Movie;old=cls.render
    if getattr(old,"_ia_video_r3",False):return True
    if getattr(old,"_ia_video_r1",False):return False
    cache=OrderedDict();texts={}
    def render(movie,width,height,st,at):
        native=old(movie,width,height,st,at)
        try:
            if getattr(movie,"mask",None) or getattr(movie,"side_mask",False) or engine.game.preferences.video_image_fallback:return native
            channel=movie.channel
            if video.channel_movie.get(channel) is not movie or channel in video.reset_channels:return native
            playing=engine.audio.music.get_playing(channel);record=catalog.get(playing)
            if record is None:return native
            pos=engine.audio.music.get_pos(channel);selected=select(record,pos)
            if selected is None:
                if pos is not None:STATS["gap"]+=1
                return native
            v,c,i=selected;w,h=native.get_size()
            if w<120 or h<80 or abs(w/h-v["width"]/v["height"])>.04:return native
            helper=sys.modules.get("_ia_servidor_renpy_r1");literal=getattr(helper,"native_literal_text",None)
            if not callable(literal):return native
            x,y,rw,rh=v["roi"];sx=w/v["width"];sy=h/v["height"]
            px,py=round(x*sx),round(y*sy);pw,ph=round((x+rw)*sx)-px,round((y+rh)*sy)-py
            path=HOOK+"/patches/"+v["folder"]+"/"+("%06d.png"%i)
            key=(path,pw,ph)
            obj=cache.get(key)
            if obj is None:
                p=root/"game"/path
                if not ordinary(p) or p.stat().st_size>16*1024*1024 or not p.resolve().is_relative_to((root/"game"/HOOK).resolve()):return native
                obj=engine.display.im.Image(path)
                if (pw,ph)!=(rw,rh):obj=engine.display.transform.Transform(child=obj,xysize=(pw,ph))
                cache[key]=obj
                if len(cache)>12:cache.popitem(last=False)
            else:cache.move_to_end(key)
            patch=api.render(obj,pw,ph,st,at)
            if patch.get_size()!=(pw,ph):return native
            rect=c["rect"];text=c["target"];tkey=(w,h,tuple(rect),text)
            widget=texts.get(tkey)
            if widget is None:
                size=max(14,min(round(h*.048),round((rect[3]-rect[1])*h*.78)))
                maxw=min(w-12,max(round(w*.80),round((rect[2]-rect[0])*w)))
                while True:
                    widget=literal(engine.text.text.Text,text,slow=False,substitute=False,style="default",color="#ffffff",size=size,text_align=.5,layout="greedy",vertical=False,outlines=[(max(1,round(h*.0025)),"#000000",0,0)])
                    tr=api.render(widget,maxw,h,st,at);tw,th=tr.get_size()
                    if tw<=maxw and th<=h*.14:break
                    size-=1
                    if size<13:return native
                if len(texts)>=128:texts.clear()
                texts[tkey]=(widget,maxw)
            else:widget,maxw=widget
            tr=api.render(widget,maxw,h,st,at);tw,th=tr.get_size()
            tx=max(0,min(w-tw,round((rect[0]+rect[2])*w/2-tw/2)))
            ty=max(0,min(h-th,round((rect[1]+rect[3])*h/2-th/2)))
            out=api.Render(w,h);out.blit(native,(0,0));out.blit(patch,(px,py));out.blit(tr,(tx,ty))
            STATS["painted"]+=1
            if len(STATS["starts"])<512:STATS["starts"].add(c["start"])
            # Refresh from the actual playback clock; no independent movie channel.
            api.redraw(movie,0)
            return out
        except Exception:
            STATS["errors"]+=1
            return native
    # R3 boot priority 998 runs before R1 at 999. R1 sees its own marker
    # and does not wrap this render; removing R3 restores unmodified R1.
    render._ia_video_r3=True;render._ia_video_r1=True;cls.render=render
    return True
