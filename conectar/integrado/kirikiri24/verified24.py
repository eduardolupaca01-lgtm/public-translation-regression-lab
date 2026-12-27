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

EXTRA = {
    'botan00_01.png': [((840, 40), 'cc50f5aacfde548522c545d67a2b2c7c109d3f1e63216996164f82c0a2613968', 'Nueva partida', 'title'), ((840, 62), '6cf8b460f5978e962119182b73762d3e9f0a50b174d3c1da21413fe734322613', 'Nueva partida', 'title')],
    'botan00_02.png': [((840, 40), 'ba7344f24e4bf2c6bcd6bafd543e1fedcddde4a6583ae8a55ebc149a95eac461', 'Continuar', 'title'), ((840, 62), '343d29089063704b30e2afa682edaa55a64c4079b2814fc018c9ee42ae8db184', 'Continuar', 'title')],
    'botan00_03.png': [((840, 40), 'ddc8b6372eb1f203e1c786dd9b7af23e9bfcc6f3cba4c399125858ebb8b8b2fa', 'Extras', 'title'), ((405, 62), 'c424924c75c10db7b77a8fcd7bdcb523845f5862620809fe5cbe49f9204c1573', 'Galería', 'title')],
    'botan00_04.png': [((840, 40), 'aa2ead5923516f09b26f69eed4c9f16171ca0f25f61ceff73a1cb6d289116d72', 'Salir', 'title'), ((948, 62), '64a196acfa057a9cb591e2592f56ecfe573f840d5ce60c4a182956f035e6f7d0', 'Salir', 'title')],
    'botan00_05.png': [((840, 40), '0e28da3dcaa0a15a9fea53df32dbf8c84f0ef056ace7d040d0b35c77c9fa7637', 'Sitio oficial', 'title'), ((1041, 62), '55195ca3840b870cd4fd7888c5a2a3b91f228ddd7c3d3d52082745e869d9bbae', 'Sitio oficial', 'title')],
    'botan01_00.png': [((723, 58), 'f0911e60bc3a130d5001741db18e69ff2b603e6a02a850fda56df9c8f52a5d0a', 'Volver', 'menu'), ((903, 73), 'c2e069dffa2a115f2bcdfc381fa792eb029a95f980306c921d86ae1c688e1f51', 'Volver', 'menu')],
    'botan01_01.png': [((723, 58), 'f3889e6b1523cad1c42d5fa12540498a935c0659874f054d625600ce985b1555', 'Galería', 'menu'), ((903, 73), '28a841281826d134e0e85e14d5589839b1783602744f0b99e3041bad3906d6f8', 'Galería', 'menu')],
    'botan01_02.png': [((723, 58), '656c83f61e757fe9e6cbbbacac8108d1ca4213c11cba459ee3c24ed6fcf434e2', 'Escenas', 'menu'), ((903, 73), 'ed1040c792487646dfb1edfa1433815886eb6f357477e53ee701a2826bd40175', 'Escenas', 'menu')],
    'botan02_01.png': [((106, 37), '9d1ef952726593372dc9620d8d42d37b37d5a25b0ed60ca274b5e530c11cb675', 'Guard.', 'tool'), ((133, 46), 'b39f56b2a2795ae356d538a00b49810ac096959644bdd6fb7a0a412a88f90123', 'Guard.', 'tool')],
    'botan02_02.png': [((106, 37), 'd7f92207d5e18ec21af98ecc2f21679f4bee756f63c3dd458f0657aca355ccfa', 'Cargar', 'tool'), ((133, 46), '9aa7fc78b02826ccc237128792b76d2668ad963025f72c66346b2d2ac9f0b624', 'Cargar', 'tool')],
    'botan02_03.png': [((106, 37), 'edade34509841cc8b8930c9510ba66f234862c46725ae17f811b98df55dde1ba', 'Ajust.', 'tool'), ((133, 46), '24a3d166c170c362ba991b4e5a20cbf3f683ad0d0f0c51315fd4a5d8e72e7d20', 'Ajust.', 'tool')],
    'botan02_04.png': [((106, 37), 'b6b5b04a927b40fac3f88ca9e15664ba758d8793d821a1abb0b1271e64aa17cc', 'Saltar', 'tool'), ((133, 46), '795aa4bb6977f46b044dd65d1c7d0ec816ff18fd390ea4133b278424eb474309', 'Saltar', 'tool')],
    'botan02_05.png': [((106, 37), 'c032265f6567426cde7fae6fa9e31303fa8d9e48a537e17a43fe410659367bed', 'Auto', 'tool'), ((133, 46), 'ef8b5993770683d9d2750d095ad84be7716d530002027f7aebc4a3c5e49b743d', 'Auto', 'tool')],
    'botan02_06.png': [((106, 37), 'c72668aabac4edabf846c8c8501e4283c35caeac87a7b85158120d9e6fbc0070', 'Inicio', 'tool'), ((133, 46), '63db0262afce3168e8368777cf560e51c6e9e2deca27a8596303bf431711f695', 'Inicio', 'tool')],
    'botan02_07.png': [((106, 37), 'd18090240aa7a43d4c4a039669008663b6c4fd9943d7993d97e6b005aa8344b4', 'Volver', 'tool'), ((133, 46), '5c1a71dca9e332412526562dad92652f139ad7c11cce7ffea02a7e20a7901063', 'Volver', 'tool')],
    'okdialog_okbutton.png': [((150, 25), '335cd8525b03dd543beca2f5a936ab92f08c50441bd9525ea52d4a038b88c9ff', 'Vale', 'dialog'), ((188, 31), 'ebc2861efa33c93c8e0a198b90d5be651b16b7cd2104a4e88cecf6c8c25ed78d', 'Vale', 'dialog')],
    'omknextpage.png': [((769, 193), '15c474a90ac4c7b58ae70caffa2bbd28fc6346c0ea9e69fdb85d738b7cd0cb6b', 'Siguiente', 'page')],
    'omkprevpage.png': [((769, 193), '11fafb885e82a179cb01f2e1398981daa04cf7df5b54bc5e48a9db204906b88a', 'Anterior', 'page')],
    'yesnodialog_nobutton.png': [((300, 50), 'a0385e92a19dc2faf7d3e5ea44ef367ab293284c6393fd3cd3120349ad78736b', 'Cancelar', 'dialog'), ((375, 63), 'c9ce0626cea9e1b1f42cd80ddd98c53a97167af17809652b359b4fad9de86cc9', 'Cancelar', 'dialog')],
    'yesnodialog_yesbutton.png': [((300, 50), '6233752aef6095cd687e1648c2e0e865a75a251d902ecb92390c41f0ef91889c', 'Aceptar', 'dialog'), ((375, 63), '5ce3076572654c8432bdb0f90384d5e6e06c5f5dfa94ee8530a0dbc60689692f', 'Aceptar', 'dialog')],
    '★前ページへ.png': [((615, 154), 'f1ad47cfb398d19238ad80b71f536822595c49cd320c30c10698c67381d7cee6', 'Anterior', 'page')],
    '★次ページへ.png': [((615, 154), '4f0dd88f0bb29996cd93a37e253e2648d70e494ec262dcd23331693722cff5e7', 'Siguiente', 'page')],
}

def identify(name, im):
    name=PurePosixPath(name).name.casefold()
    rules=[PROFILES[name]] if name in PROFILES else EXTRA.get(name,())
    for rule in rules:
        if rule[0]==im.size and hashlib.sha256(im.tobytes()).hexdigest()==rule[1]:
            return rule[2]

def extra_image(im, label, kind):
    # KAG uses integer division by three, including strips padded by one pixel.
    w=im.width//3
    h=im.height
    y0,y1=0,h
    if kind=='tool':y0=int(h*.55)
    if kind=='page':y0=int(h*.58);y1=int(h*.89)
    if kind=='menu' or kind=='dialog' and h>=50:y0=3;y1=h-3
    title=kind=='title'
    transparent=title or kind=='dialog' and h<50
    out=im.copy()
    draw=ImageDraw.Draw(out)
    fontfile=os.path.join(os.environ.get("WINDIR",r"C:\Windows"),"Fonts","segoeuib.ttf")
    stroke=2 if title else 0
    for size in range(min(int((y1-y0)*.81),44),6,-1):
        try:font=ImageFont.truetype(fontfile,size)
        except OSError:
            try:font=ImageFont.truetype("DejaVuSans-Bold.ttf",size)
            except OSError:font=ImageFont.load_default(size=size)
        l,t,r,b=draw.textbbox((0,0),label,font=font)
        if r-l<=w-4-stroke*2 and b-t<=y1-y0-2-stroke*2:break
    else:return None
    for state in range(3):
        x=state*w
        bg=[(25,24,37,255),(65,30,84,255),(89,35,94,255)][state]
        fg=(255,255,255,255)
        if kind=='tool':
            bg=(29,27,37,255) if not state else (80,51,8,255)
            if state:fg=(255,231,114,255)
        if title:
            bg=(0,0,0,0)
            if state:fg=(255,215,247,255)
        draw.rectangle((x,y0,x+w-1,y1-1),fill=bg)
        draw.text((x+(w-r-l)//2,(y0+y1-b-t)//2),label,font=font,fill=fg,
                  stroke_width=stroke,stroke_fill=(39,20,59,255) if not state else (137,36,119,255))
    # Only title text and the small OK sprite need a fresh alpha channel.
    # They are used solely on rectangular, zero-threshold controls.
    if not transparent:out.putalpha(im.getchannel('A'))
    return out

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
