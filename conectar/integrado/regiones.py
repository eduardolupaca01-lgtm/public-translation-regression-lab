"""Lectura de recursos de texto públicos dentro de una copia local del juego."""
from html.parser import HTMLParser
from pathlib import Path
import json,re
from html import unescape
UI={
 'new game':'Nueva partida','continue':'Continuar','load':'Cargar','load game':'Cargar partida','save':'Guardar',
 'save game':'Guardar partida','options':'Opciones','settings':'Ajustes','config':'Configuración','back':'Volver',
 'go back':'Volver','cancel':'Cancelar','exit':'Salir','quit':'Salir','exit game':'Salir del juego',
 'yes':'Sí','no':'No','start':'Empezar','start game':'Empezar partida','inventory':'Inventario','items':'Objetos',
 'equipment':'Equipo','equip':'Equipar','status':'Estado','skills':'Habilidades','attack':'Atacar','defend':'Defender',
 'run away':'Huir','return to title':'Volver al título','title screen':'Pantalla de título','resume':'Reanudar',
 'buy':'Comprar','sell':'Vender','shop':'Tienda','talk':'Hablar','leave':'Salir','open':'Abrir','close':'Cerrar',
 'go outside':'Salir','stay here':'Quedarse aquí','はじめから':'Nueva partida','つづきから':'Continuar',
 'ニューゲーム':'Nueva partida','セーブ':'Guardar','ロード':'Cargar','設定':'Ajustes','はい':'Sí','いいえ':'No',
 '戻る':'Volver','終了':'Salir','キャンセル':'Cancelar','アイテム':'Objetos','装備':'Equipo','スキル':'Habilidades'}
def ui_key(t):return ' '.join(t.lower().split()).strip(' .!?…　')

UI.update({"what's your name?":"¿Cómo te llamas?",'what’s your name?':'¿Cómo te llamas?',
           'what is your name?':'¿Cómo te llamas?', 'load game':'Cargar partida','save game':'Guardar partida',
           'new game':'Nueva partida','game over':'Fin del juego','quit game':'Salir del juego',
           'return to menu':'Volver al menú','main menu':'Menú principal','confirm':'Confirmar',
           'audio':'Audio','volume':'Volumen','language':'Idioma','controls':'Controles','help':'Ayuda'})
def role_of(key):
    if key in ('text','line','dialog','dialogue','dialogues','message','messages','description','descriptions','lines','caption','help','tooltip'):return 'dialogue'
    if key in ('button','buttons','choice','choices','option','options','label','labels','menu','menus'):return 'choice'
    return ''
class Locale:
    """Reescritura por posición de literales JSON, sin serializar nuevamente la lógica."""
    def __init__(self,data):
        self.source=data
        self.bom=b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
        self.text=data[len(self.bom):].decode('utf-8')
        self.slots=[]
        doc=json.loads(self.text)
        if not isinstance(doc,(dict,list)):raise ValueError('JSON')
        decoder=json.JSONDecoder()
        space=re.compile(r'\s*')
        def skip(p):return space.match(self.text,p).end()
        def walk(p,level,role='',allowed=True,table=False):
            if level>24:raise ValueError('JSON_DEPTH')
            p=skip(p);ch=self.text[p]
            if ch in '{[':
                isobj=ch=='{';p=skip(p+1);seen=set()
                while self.text[p] not in '}]':
                    child=role;ok=allowed;flat=False
                    if isobj:
                        key,p=decoder.raw_decode(self.text,p);p=skip(p)+1
                        if key in seen:raise ValueError('DUPLICATE')
                        seen.add(key);lower=key.casefold()
                        child=role_of(lower)
                        flat=lower in ('dialogues','messages','dialogue','menus','descriptions','labels','buttons','choices','lines')
                        if lower in ('speaker','actor','name','id','key','path','file','action','link','command','script','code','value','variable','condition','target','event','callback','next','url','function','style','save','system','logic','arguments','args','handler','class','type','onclick','ref','route','flags','tag','image','voice','audio','color','font','icon'):
                            ok=False
                        elif not child and table and re.fullmatch(r'(?:[0-9]+|(?:line|msg|text|choice|label|button|dialogue|menu)[_.-]?\d+)',lower):child=role
                        elif not child and lower not in ('entries','pages','scenes','strings','translations','en','ja','locale','locales','ui','data','chapters','content','story','items','skills'):ok=False
                    p=skip(walk(p,level+1,child,ok,flat))
                    if self.text[p]==',':p=skip(p+1)
                return p+1
            value,end=decoder.raw_decode(self.text,p)
            if allowed and role and isinstance(value,str) and len(value)<=1200:
                self.slots.append((p,end,role,value))
            return end
        walk(0,0)
    def build(self,lookup):
        out=[];prev=0;count=choices=0;expected=[]
        for p,q,role,src in self.slots:
            dst=lookup(role,src) or src
            expected.append((role,dst))
            if dst==src:continue
            out.extend((self.text[prev:p],json.dumps(dst,ensure_ascii=False)))
            count+=1;choices+=int(role=='choice');prev=q
        if not count:return self.source,0,0
        out.append(self.text[prev:])
        data=self.bom+''.join(out).encode('utf8')
        if [(r,v) for _,_,r,v in Locale(data).slots]!=expected:raise ValueError('JSON_VERIFY')
        return data,count,choices
class Visible(HTMLParser):
    def __init__(self):
        super().__init__();self.slots=[];self.stack=[]
    def handle_starttag(self,tag,attrs):
        if tag not in 'area base br col embed hr img input link meta param source track wbr'.split():
            self.stack.append(tag)
    def handle_endtag(self,tag):
        if tag in self.stack:del self.stack[len(self.stack)-1-self.stack[::-1].index(tag):]
    def handle_data(self,text):
        if set(self.stack)&set('script style head textarea pre code svg canvas template noscript'.split()):return
        if text.strip():self.slots.append((0,0,'choice' if 'button' in self.stack else 'dialogue',text.strip()))
    def build(self,lookup):return self.source,0,0

