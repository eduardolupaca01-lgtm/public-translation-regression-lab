"""Lectura de recursos de texto públicos dentro de una copia local del juego."""
from html.parser import HTMLParser
from pathlib import Path
import json,re
from wolf_text import valid,safe,normal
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
class Visible(HTMLParser):
    def __init__(self,cat):
        super().__init__();self.cat=cat;self.ignore=0;self.buttons=0
    hidden={'style','script','pre','code','svg','template','noscript','textarea','head'}
    clickable={'button','a','option'}
    def handle_starttag(self,tag,attrs):
        if tag in self.hidden:self.ignore+=1
        elif tag in self.clickable:self.buttons+=1
    def handle_endtag(self,tag):
        if tag in self.hidden:self.ignore=max(0,self.ignore-1)
        elif tag in self.clickable:self.buttons=max(0,self.buttons-1)
    def handle_data(self,data):
        if self.ignore:return
        text=' '.join(data.split())
        if valid(text):self.cat.insert('choice' if self.buttons else 'dialogue',text)
def strings(node,cat,depth=0,kind=''):
    if depth>10 or cat.stats['indexed']>20000:return
    if isinstance(node,dict):
        for key,v in node.items():
            key=key.casefold()
            if key in ('dialog','dialogue','message','description','text','messages','lines','caption'):
                strings(v,cat,depth+1,'dialogue')
            elif key in ('buttons','choices','options','labels','button','label','menu'):
                strings(v,cat,depth+1,'choice')
            elif key in ('scenes','strings','locales','translations','en','ja','entries','pages'):
                strings(v,cat,depth+1)
    elif isinstance(node,list):
        for item in node:strings(item,cat,depth+1,kind)
    elif kind and isinstance(node,str) and valid(node):cat.insert(kind,node)
def script_catalog(root,cat):
    # Nunca ejecutar JS ni interpretar ASAR, manifiestos, módulos o datos de guardado.
    total=0
    for rel in ('.','www','data','locales','lang','i18n','www/locales','www/data','resources/app','resources/app/locales'):
        d=Path(root)
        for component in Path(rel).parts:
            d=d/component
            if not d.is_dir() or not safe(d):break
        else:
            for n,item in enumerate(d.iterdir()):
                if n>=1500:break
                if not (item.name.lower() in ('index.htm','index.html','main.html') or re.fullmatch(r'(?:en(?:-us)?|ja(?:-jp)?|messages|dialogue?s?|ui|choices|strings|localization)\.json',item.name,re.I)):continue
                try:
                    if not item.is_file() or not safe(item):continue
                    z=item.stat().st_size
                    if not 0<z<=2<<20 or total+z>8<<20:continue
                    total+=z
                    with item.open('rb') as f:text=f.read(z).decode('utf-8-sig')
                    if item.suffix.lower()=='.json':strings(json.loads(text),cat)
                    else:
                        doc=Visible(cat);doc.feed(text);doc.close()
                    cat.stats['files']+=1
                except (OSError,ValueError,RecursionError):cat.stats['skipped']+=1
def group(rows,cat,live):
    items=[];i=0
    while i<len(rows):
        y,text,left,top,right,bottom=rows[i];i+=1
        if normal(text) in cat.names and not cat.lookup(text):
            live['names_kept']+=1;continue
        hit=cat.lookup(text)
        if not hit and y>.58 and ui_key(text) not in UI:
            prev_y=y
            while i<len(rows):
                ny,t,x1,y1,x2,y2=rows[i]
                if ny-prev_y>.095 or ny-prev_y<.011 or len(text)+len(t)>400:break
                if min(right,x2)<=max(left,x1) or cat.lookup(t) or ui_key(t) in UI:break
                if re.search(r'[!?。！？.]$',text) and not t[0].islower():break
                if len(text)<25 and not (len(text)>=12 and t[0].islower()):break
                text+=' '+t;i+=1;prev_y=ny
                left=min(left,x1);top=min(top,y1);right=max(right,x2);bottom=max(bottom,y2)
                hit=cat.lookup(text)
                if hit:break
        if hit:
            live['matched']+=1;kind,text=hit
        elif ui_key(text) in UI:kind='choice'
        else:kind='dialogue' if y>.6 and len(text)>=22 else 'ui'
        if kind=='choice':live['choice_matches']+=1
        items.append((y,text,kind,(left,top,right,bottom)))
    return items
def arrange(items,w,h):
    # Coordenadas relativas al área cliente. Si no cabe, se usa una lista legible.
    boxes=[]
    for y,text,kind,(x1,y1,x2,y2) in items:
        row_height=max(12,(y2-y1)*h)
        single=kind!='dialogue' and len(text)<=45
        size=max(15,min(25,round(row_height*.86))) if single else max(16,min(26,round(h*.031)))
        width=min(w-14,max(106,int((x2-x1)*w)+30,int(len(text)*size*.57)+30 if single else int(w*.68)))
        height=min(h-12,max(34,round(row_height)+14,size+20))
        if not single:
            lines=max(1,int(len(text)*size*.56/(width-24)+.99))
            height=max(height,min(int(.38*h),14+lines*(size+7)))
        left=max(7,min(w-width-7,round((x1+x2)*w/2)-width//2))
        top=max(6,min(h-height-6,round((y1+y2)*h/2)-height//2))
        if any(left<l+ww and l<left+width and top<t+hh and t<top+height for l,t,ww,hh,_ in boxes):return []
        boxes.append((left,top,width,height,size))
    return boxes
