"""Java presentation: natural prose, markup and complete, validated paragraphs."""
import re,time
from memoria import Bank, CONTROL, pieces
from regiones import UI
from calidad_ja import (JP, literal, area_name, area_value, context_parts,
    reflow_context, join_visible, numeric_signature, quality_reason, truncated_ja, candidates)
MARKUP=re.compile(r'(\[(?:#[0-9a-fA-F]{3,8}|[A-Za-z][A-Za-z0-9_ ]{0,39}|[@+%][^\[\]\r\n]{0,80}|[*/~^_!\-])?\]|\[\[|\{[A-Za-z_][A-Za-z0-9_]*(?:=[^{}\r\n]{0,160})?\})')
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
    'defense':'Defensa','speed':'Velocidad','stats':'Estadísticas','retry':'Reintentar',
    'loading':'Cargando','begin':'Comenzar','progress':'Progreso','credits':'Créditos',
    'done':'Listo','default':'Predeterminado','paladin':'Paladín','thief':'Ladrón',
    'ranger':'Explorador','enchanter':'Encantador','feeble':'Débil','fragile':'Frágil',
    'slow':'Lento','alert':'Alerta','arcane':'Arcano','likeable':'Agradable','strong':'Fuerte',
    'stalwart':'Robusto','inept':'Inepto','oblivious':'Despistado','enchanted':'Encantado',
    'unpleasant':'Desagradable','titanic':'Titánico','mighty':'Poderoso','powerful':'Potente',
    'mystical':'Místico','durable':'Duradero','swift':'Veloz','mundane':'Común',
    'uncouth':'Tosco','plain':'Sencillo','aware':'Consciente','aligned':'Alineado',
    'magic':'Magia','perks':'Ventajas','reset':'Restablecer','apply':'Aplicar',
    'balanced':'Equilibrado','block':'Bloquear','withdraw':'Retirarse','beg':'Suplicar',
    'seduce':'Seducir','defensive':'Defensivo','advance':'Avanzar','guard':'Guardia',
    'center':'Centro','stonewall':'Resistir','parry':'Parar','offensive':'Ofensivo','berserk':'Furioso',
    'overrun':'Arrollar','footshot':'Tiro al pie','headshot':'Tiro a la cabeza','wristshot':'Tiro a la muñeca',
    'steal':'Robar','blitz':'Ataque rápido','assault':'Asalto','vault':'Salto',
    'rage':'Furia','enrage':'Enfurecer','haymaker':'Golpe fuerte','focus':'Concentración',
    'counter':'Contraataque','riposte':'Réplica','disarm':'Desarmar','trip':'Derribar',
    'kneeling':'De rodillas','uppercut':'Gancho','gesture':'Gesto','present':'Presentar',
    'receive':'Recibir','stomp':'Pisar','brace':'Prepararse','stronger':'Más fuerte',
    'harder':'Más duro','faster':'Más rápido','smarter':'Más inteligente','specialist':'Especialista',
    'awakened':'Despierto','spellblade':'Espadachín mágico','archmage':'Archimago','versatile':'Versátil',
    'forager':'Recolector','skilled':'Hábil','surveyor':'Explorador','stealthy':'Sigiloso',
    'lockpick':'Ganzúa','scentless':'Sin olor','focused':'Concentrado','race':'Raza',
    'lowlander':'Habitante de llanuras','highlander':'Montañés','hair':'Cabello','black':'Negro',
    'brown':'Marrón','red':'Rojo','blonde':'Rubio','pink':'Rosa','silver':'Plateado','mix':'Mezcla',
    'eyes':'Ojos','blue':'Azul','teal':'Verde azulado','golden':'Dorado','lips':'Labios',
    'thin':'Fino','full':'Lleno','round':'Redondo','cute':'Lindo','tiny':'Diminuto','small':'Pequeño',
    'average':'Medio','chest':'Pecho','flat':'Plano','little':'Pequeño','style':'Estilo',
    'masculine':'Masculino','feminine':'Femenino','androgynous':'Andrógino',
    'avoid':'Evitar','fight':'Luchar','fail':'Fallar','werewolf':'Hombre lobo','stable':'Estable',
    'surefooted':'Paso firme','pet':'Acariciar','requirements':'Requisitos','class':'Clase',
    'name':'Nombre','difficulty':'Dificultad','description':'Descripción','select':'Seleccionar',
    'build':'Construcción','create':'Crear','start':'Empezar','pause':'Pausa',
    'continue':'Continuar','return':'Regresar','defeat':'Derrota','victory':'Victoria',
    'attack':'Atacar','equip':'Equipar','unequip':'Desequipar','learn':'Aprender',
    'inspect':'Examinar','explore':'Explorar','rest':'Descansar','buy':'Comprar','sell':'Vender',
    'unlock':'Desbloquear','locked':'Bloqueado','unlocked':'Desbloqueado','choose':'Elegir',
    'wait':'Esperar','leave':'Salir','enter':'Entrar','open':'Abrir','close':'Cerrar',
    'confirm':'Confirmar','cancel':'Cancelar','back':'Atrás','menu':'Menú','help':'Ayuda',
    'requires':'Requiere','available':'Disponible','unavailable':'No disponible',
    'training':'Entrenamiento','inventory':'Inventario','equipment':'Equipo',
    'abilities':'Habilidades','items':'Objetos','options':'Opciones','settings':'Configuración'}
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
    def __init__(self,*args):
        super().__init__(*args)
        self.db.execute('CREATE TABLE IF NOT EXISTS java_presentation_v1(src TEXT PRIMARY KEY,dst TEXT NOT NULL)')
        self.presentation_dirty=False;self.presentation_flush=0;self.explicit_choices=set()
    def remember_presentation(self,src,dst):
        # Only complete native presentation strings; never save partial results.
        if src==dst or not dst.strip() or MARKUP.findall(src)!=MARKUP.findall(dst) or CONTROL.findall(src)!=CONTROL.findall(dst):return
        self.db.execute('INSERT OR REPLACE INTO java_presentation_v1 VALUES (?,?)',(src,dst))
        self.presentation_dirty=True
    def flush_presentation(self):
        if self.presentation_dirty and time.monotonic()>=self.presentation_flush:
            self.db.commit();self.presentation_dirty=False;self.presentation_flush=time.monotonic()+1.0
    def close(self):
        if self.presentation_dirty:self.db.commit()
        super().close()
    def infer(self,items):
        # Keep the usual model/quality gate. Retry failed English prose with the
        # complete alternatives or all its clauses, not a truncated first line.
        before=set(self.rejected)
        super().infer(items)
        failed=[k for k in dict.fromkeys(items) if k in self.rejected and k not in before and not JP.search(k[1])]
        if not failed:return
        m,src,dst,eos=self.load('en')
        def decode(paragraphs,beam=4):
            results=m.translate_batch([src.encode(t,out_type=str)+eos for t in paragraphs],beam_size=beam,num_hypotheses=beam,max_decoding_length=320,repetition_penalty=1.07,max_batch_size=4)
            return [[dst.decode(h).strip() for h in r.hypotheses] for r in results]
        for item in failed:
            role,text=item
            result=candidates(text,decode([text])[0],self.acceptable,role)
            if not result and len(text)>=90:
                parts=[p.strip() for p in re.split(r'(?<=[.!?;])\s+|(?<=,)\s+(?=(?:but|and|however|while)\b)',text) if p.strip()]
                if 2<=len(parts)<=6 and all(len(p)>=8 for p in parts):
                    values=[candidates(part,alts,self.acceptable,role) for part,alts in zip(parts,decode(parts,3))]
                    if all(values):
                        whole=' '.join(values)
                        if self.acceptable(text,whole):result=whole
            if result:
                self.rejected.discard(item);self.stats['rejected']=max(0,self.stats['rejected']-1)
                self.save_recovery(item,result)
        self.db.commit()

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
                and (t.casefold() in JAVA_UI or JP.search(t) or ' ' in t or not re.fullmatch(r'[A-Z][a-z]+',t) or role=='choice' and t.casefold() in self.explicit_choices)
                and (t.casefold() in JAVA_UI or t.casefold() not in self.names)]
    def explain(self,role,text):
        if text.strip().casefold() in self.names and text.strip().casefold() not in JAVA_UI:return 'NAME_PRESERVED'
        return super().explain(role,text)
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
