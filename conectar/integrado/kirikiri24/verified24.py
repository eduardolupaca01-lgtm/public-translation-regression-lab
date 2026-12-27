"""Spanish labels for verified three-frame artwork. Never match on a filename alone."""
import hashlib
from pathlib import PurePosixPath
from PIL import ImageDraw, ImageFont
import os

# Dimensions and full decoded pixel digests identify the exact revision.
PROFILES = {
    "sen01.png": ((2244, 134), "c3f5e01a09b4e2672d3ae20bcbafd2adb002b0a080aa8f85a3defa8dfe8963fd", "Sigamos"),
    "sen02.png": ((2244, 134), "1413d27d6a943846d9939fac9bf87526399f7214ef9f96ba4baf6ef6b55a0f6f", "Dejémoslo aquí"),
    "sen03.png": ((2244, 134), "7e648315990d5b88066e63e588c5f7aaa76e526c6295ea3dbb429da53f568d48", "Versión censurada"),
    "sen04.png": ((2244, 134), "f4a8e90fd7f0548953b3dd72d8fdea3df54cdd2c94836267692206b635b66ffa", "Versión sin censura"),
    "sen05.png": ((2244, 134), "bee9a8b23f721ffaf46562ac002c86995d04c58218b3a6933085e13027579fd7", "Registrarme"),
    "sen06.png": ((2244, 134), "3b9199e3364fc492f5264759a2b26cd8d6b06627c11e7f7f1c235dc1f33b838f", "Quiero ver el video ahora"),
    "sen_01.png": ((1728, 60), "d93d7a8bcfc59c0e9b04dc1f50f657a4add6f219679d945707587410ef8b309f", "Quedarme con papá"),
    "sen_02.png": ((1728, 60), "7dea47d002090a4a09f539da76d5feaab0209d711cccbc7c27fe9d935ef441a8", "Ir con mi hermano"),
    "sen_03.png": ((1728, 60), "539d0eedffa53aa4c1ba4195f3cd425d83c1cb9cac557914bd1f79908f32e824", "Aceptar su propuesta"),
    "sen_04.png": ((1728, 60), "d5417e031fc182f21ba8114dcb8d6e501b8da3d1b28a34a0c095110f8f8ce187", "Rechazar su propuesta"),
}

def identify(name, im):
    rule=PROFILES.get(PurePosixPath(name).name.casefold())
    if rule and rule[0]==im.size and hashlib.sha256(im.tobytes()).hexdigest()==rule[1]:
        return rule[2]

def paint_verified(im, label):
    # Both layouts have three equally sized states. Rebuild just the text
    # background from the clean margins of each frame. Retain every alpha
    # sample including the native recthit=false hit mask.
    out=im.convert("RGB")
    w=im.width//3
    h=im.height
    draw=ImageDraw.Draw(out)
    fontfile=os.path.join(os.environ.get("WINDIR",r"C:\Windows"),"Fonts","segoeuib.ttf")
    max_width=w*.90
    if h>60:
        # Keep the lettering on the dark, opaque portion of the original mask.
        a=im.getchannel("A")
        for dx in range(w//2):
            if min(a.getpixel((state*w+w//2+side*dx,y))
                   for y in (h//2-18,h//2,h//2+18)
                   for side in (-1,1) for state in range(3))<212:
                max_width=min(max_width,2*max(dx-3,w//4))
                break
    for size in range(36 if h==60 else 49,12,-1):
        try:
            font=ImageFont.truetype(fontfile,size)
        except OSError:
            try:font=ImageFont.truetype("DejaVuSans-Bold.ttf",size)
            except OSError:font=ImageFont.load_default(size=size)
        l,t,r,b=draw.textbbox((0,0),label,font=font)
        if r-l<=max_width and b-t<=h*.7:break
    else:return None
    for state in range(3):
        x=state*w
        if h==60:
            for y in range(h):
                color=out.getpixel((x+5,y))
                draw.line((x,y,x+w-1,y),fill=color)
            ink=(24,20,33) if state==0 else (255,255,255)
            if state==2:draw.line((x+2,h-2,x+w-3,h-2),fill=(203,142,221),width=2)
        else:
            # Keep the original transparent edges and hover tint. This band
            # covers even the widest caption in the set (almost edge to edge).
            ink=(255,255,255)
            draw.rectangle((x+2,20,x+w-3,h-21),fill=(7,7,12) if not state else (46,8,38) if state==1 else (67,10,50))
        draw.text((x+(w-r-l)//2,(h-b-t)//2),label,font=font,fill=ink,
                  stroke_width=1 if h!=60 or state else 0,stroke_fill=(12,10,16))
    out.putalpha(im.getchannel("A"))
    return out
