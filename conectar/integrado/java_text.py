"""Java presentation: natural prose, markup and complete, validated paragraphs."""
import re
from memoria import Bank, CONTROL, pieces
from regiones import UI
from calidad_ja import (JP, literal, area_name, area_value, context_parts,
    reflow_context, join_visible, numeric_signature, quality_reason, truncated_ja)
MARKUP=re.compile(r'(\[(?:#[0-9a-fA-F]{3,8}|[A-Za-z][A-Za-z0-9_]{0,39})?\]|\[\[)')
# Unlike script engines, the input at GlyphLayout is already presentation text.
# Slash, semicolon, parentheses and percentage signs are ordinary prose here.
UNSAFE=re.compile(r'[\\{}<>_@=|`\x00-\x1f]|(?:https?|file|data)://|\b[\w-]+\.(?:png|jpg|jpeg|webp|gif|ogg|mp3|wav|json|jar|class|java|xml|ttf|fnt|atlas|exe|dll)\b|\b(?:assets|resources|scripts)/[\w/-]+|\b(?:function\s+\w+\s*\(|(?:const|var|let)\s+\w+\s*=)',re.I)
JAVA_UI={**UI,'hide':'Ocultar','show':'Mostrar','auto':'Auto','skip':'Saltar',
    'mage':'Mago','warrior':'Guerrero','rogue':'Pícaro','fighter':'Combatiente',
    'strength':'Fuerza','dexterity':'Destreza','agility':'Agilidad','intelligence':'Inteligencia',
    'health':'Salud','mana':'Maná','stamina':'Resistencia','level':'Nivel','skill':'Habilidad',
    'stance':'Postura','stances':'Posturas','map':'Mapa','character':'Personaje',
    'adventure':'Aventura','story':'Historia','tutorial':'Tutorial','next':'Siguiente',
    'previous':'Anterior','accept':'Aceptar','decline':'Rechazar','damage':'Daño',
    'defense':'Defensa','speed':'Velocidad','stats':'Estadísticas','retry':'Reintentar'}
def java_plain(s):
    return ((len(s)>=2 or literal(s)) and len(s)<=420 and not UNSAFE.search(s)
            and bool(re.search(r'[A-Za-zÀ-ÿぁ-ヿ一-鿿]',s)))
def blocks(text):
    for i,part in enumerate(MARKUP.split(text)):
        if not part:continue
        if i%2:yield False,part;continue
        # Bound model input while keeping normal sentences and all separators.
        while len(part)>320:
            cut=max((m.end() for m in re.finditer(r'[。！？.!?]\s+|\r?\n+',part[:320]) if m.end()>75),default=0)
            if not cut:cut=max((m.end() for m in re.finditer(r'\s+',part[:320]) if m.end()>75),default=0)
            if not cut:yield True,part;part='';break
            yield True,part[:cut];part=part[cut:]
        if part:yield True,part
def java_parts(text,role):
    # No generic speaker heuristic: "Warning: ..." is a visible heading.
    parts=[]
    for i,v in enumerate(CONTROL.split(text)):
        if not v:continue
        if i%2 or not v.strip():parts.append((False,v));continue
        lead=v[:len(v)-len(v.lstrip())];tail=v[len(v.rstrip()):]
        parts.extend(((False,lead),(True,v.strip()),(False,tail)))
    return list(context_parts(parts,role))
class JavaBank(Bank):
    def acceptable(self,src,dst):
        if not isinstance(dst,str) or not java_plain(dst) or quality_reason(src,dst):return False
        if src.casefold()==dst.casefold() or numeric_signature(src)!=numeric_signature(dst):return False
        if len(dst)>max(35,len(src)*(4 if JP.search(src) else 2.2)+5):return False
        if re.search(r'(\b\w+\b)(?:\s+\1){3,}',dst,re.I):return False
        # An entire paragraph must not become a greeting or a short fragment,
        # even if a model's first hypothesis suggests it.
        words=len(re.findall(r"\b[^\W\d_]+\b",src))
        if not JP.search(src) and words>=10 and len(re.findall(r"\b[^\W\d_]+\b",dst))<max(3,int(words*.38)):return False
        return True
    def prior(self,role,text):
        key=(role,text)
        if key in self.known:return self.known[key]
        value=JAVA_UI.get(text.casefold())
        if value and role=='choice' and text.casefold() not in UI:
            self.stats['dictionary']+=1;self.known[key]=value;self.outputs.add(value);return value
        return super().prior(role,text)
    def unit_keys(self,role,text):
        if role not in ('dialogue','choice') or text in self.outputs:return []
        if literal(text,role):return [(role,text)]
        area=area_name(text,role)
        if area:return [(role,area)]
        parts=java_parts(text,role);self.remember_context(role,parts)
        if any(active and UNSAFE.search(t) for active,_,t in parts):return []
        return [(role,t) for active,_,t in parts if active and java_plain(t)
                and (t.casefold() in JAVA_UI or JP.search(t) or ' ' in t or not re.fullmatch(r'[A-Z][a-z]+',t))
                and t.casefold() not in self.names]
    def segments(self,role,text):
        if not 1<=len(text)<=2400 or text in self.outputs:return []
        return list(dict.fromkeys(k for active,part in blocks(text) if active for k in self.unit_keys(role,part)))
    def lookup(self,role,text):
        if not self.segments(role,text):return text
        result=[]
        for active,part in blocks(text):
            if not active:result.append(part);continue
            keys=set(self.unit_keys(role,part))
            if not keys:result.append(part);continue
            fixed=literal(part,role)
            area=area_name(part,role)
            if fixed:result.append(self.prior(role,part) or fixed);continue
            if area:
                dst=self.prior(role,area)
                if not dst:return text
                result.append(area_value(part,dst));continue
            for ok,original,t in java_parts(part,role):
                if ok and (role,t) in keys:
                    dst=self.prior(role,t)
                    if not dst:return text
                    value=reflow_context(original,t,dst)
                    if value is None:return text
                    result.append(value)
                else:result.append(original)
        dst=join_visible(result)
        if (truncated_ja(text,dst,role) or MARKUP.findall(text)!=MARKUP.findall(dst)
            or CONTROL.findall(text)!=CONTROL.findall(dst)):return text
        return dst
