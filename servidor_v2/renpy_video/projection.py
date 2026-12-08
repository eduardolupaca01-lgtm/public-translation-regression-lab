"""Read-only synchronized native Movie projection (Ren'Py 8.5.3 pilot)."""
import bisect,json,math,os,re,stat,sys
from pathlib import Path
SCHEMA="ia-renpy-video-r1"
SIDECAR="IA Traductora RenPy Video"
STATS={"painted":0,"gap":0,"starts":set(),"errors":0}
def safe_rel(s):
    return isinstance(s,str) and 0<len(s)<=1024 and not any(x in s for x in ("\\",":","\x00")) and all(x not in ("",".","..") for x in s.split("/"))
def ordinary(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400
    except OSError:return False
def load(root):
    game=root/"game";file=root/SIDECAR/"subtitles.json"
    if not ordinary(file) or file.stat().st_size>64*1024*1024:return {}
    m=json.loads(file.read_text("utf8"))
    if m.get("schema")!=SCHEMA:return {}
    result={};checked={}
    for name,v in m["videos"].items():
        try:
            if not safe_rel(name) or not safe_rel(v["container"]) or not re.fullmatch("[a-f0-9]{64}",v["sha256"]):continue
            p=game/v["container"]
            if p not in checked:
                s=p.stat()
                checked[p]=[s.st_size,s.st_mtime_ns] if ordinary(p) and p.resolve().is_relative_to(game.resolve()) else None
            if checked[p]!=v["stamp"]:continue
            cues=v["cues"];duration=float(v["duration"]);last=0
            if not 0<duration<=14400 or len(cues)>100000:continue
            clean=[]
            for c in cues:
                start,end=float(c["start"]),float(c["end"]);rect=tuple(map(float,c["rect"]));text=c["target"]
                if not (last<=start<end<=duration+.001 and len(rect)==4 and all(math.isfinite(x) for x in rect) and 0<=rect[0]<rect[2]<=1 and .60<=rect[1]<rect[3]<=1 and isinstance(text,str) and 0<len(text)<=1600 and not any(x in text for x in "{}[]\\\x00")):raise ValueError("Cue inválido")
                clean.append((start,end,rect,text));last=end
            result[name]=(tuple(x[0] for x in clean),tuple(clean),int(v["width"]),int(v["height"]))
        except (ValueError,TypeError,KeyError,OSError,OverflowError):continue
    return result
def cue_at(record,pos):
    if record is None or pos is None or not isinstance(pos,(int,float)) or not math.isfinite(pos) or pos<0:return None
    i=bisect.bisect_right(record[0],pos)-1
    if i<0:return None
    c=record[1][i]
    return c if c[0]<=pos<c[1] else None
def install(engine):
    # No old engine modifications until its real rendering API is verified.
    if not str(getattr(engine,"version_only","")).startswith("8.5.3."):return False
    root=Path(engine.config.basedir)
    catalog=load(root)
    if not catalog:return False
    video=engine.display.video;render_api=engine.display.render
    cls=video.Movie;old=cls.render
    if getattr(old,"_ia_video_r1",False):return True
    cache={}
    def render(movie,width,height,st,at):
        native=old(movie,width,height,st,at)
        try:
            if getattr(movie,"mask",None) or getattr(movie,"side_mask",False) or engine.game.preferences.video_image_fallback:return native
            channel=movie.channel
            # Do not show another object's captions on a reused channel.
            if video.channel_movie.get(channel) is not movie or channel in video.reset_channels:return native
            playing=engine.audio.music.get_playing(channel);record=catalog.get(playing)
            if record is None:return native
            pos=engine.audio.music.get_pos(channel);cue=cue_at(record,pos)
            if cue is None:
                if pos is not None:STATS['gap']+=1
                return native
            w,h=native.get_size()
            if w<120 or h<80:return native
            # Match verified video aspect; avoid covering a fallback or cropped sprite.
            if abs(w/h-record[2]/record[3])>.04:return native
            helper=sys.modules.get("_ia_servidor_renpy_r1")
            literal=getattr(helper,"native_literal_text",None)
            if not callable(literal):return native
            rect,text=cue[2],cue[3];key=(w,h,rect,text)
            widgets=cache.get(key)
            if widgets is None:
                # Opaque band masks the original raster letters, not the movie.
                pad=max(3,int(h*.009));y1=max(int(h*.60),int(rect[1]*h)-pad)
                y2=min(h,int(math.ceil(rect[3]*h))+pad)
                xpad=max(8,int(w*.04));size=max(15,min(46,round(h*.036)))
                obj=literal(engine.text.text.Text,text,slow=False,substitute=False,style="default",color="#ffffff",size=size,text_align=.5,layout="greedy",vertical=False)
                tr=render_api.render(obj,w-2*xpad,h,st,at);tw,th=tr.get_size()
                while (th+pad*2>max(y2-y1,int(h*.14)) or tw>w-2*xpad) and size>max(13,int(h*.022)):
                    size-=1
                    obj=literal(engine.text.text.Text,text,slow=False,substitute=False,style="default",color="#ffffff",size=size,text_align=.5,layout="greedy",vertical=False)
                    tr=render_api.render(obj,w-2*xpad,h,st,at);tw,th=tr.get_size()
                if tw>w-2*xpad or th+2*pad>h*.28:return native
                band=max(y2-y1,th+2*pad);y1=min(y1,h-band)
                if y1<h*.60:return native
                bg=engine.display.imagelike.Solid("#101010")
                widgets=(bg,obj,y1,band)
                if len(cache)>=128:cache.clear()
                cache[key]=widgets
            bg,obj,y1,band=widgets
            br=render_api.render(bg,w,band,st,at)
            tr=render_api.render(obj,w-2*max(8,int(w*.04)),h,st,at);tw,th=tr.get_size()
            if tw>w or th>band:return native
            out=render_api.Render(w,h);out.blit(native,(0,0));out.blit(br,(0,y1))
            out.blit(tr,((w-tw)//2,y1+(band-th)//2))
            STATS['painted']+=1
            if len(STATS['starts'])<512:STATS['starts'].add(cue[0])
            return out
        except Exception:
            STATS['errors']+=1
            return native
    render._ia_video_r1=True;cls.render=render
    return True
