"""OCR for native button resources only. No display capture or presentation."""
import os,json,subprocess,threading,queue,sys,re
from pathlib import Path
from kag import candidate
from winlaunch import clean_environment

UI_LABELS={
 'end':'Salir','voice-r':'Repetir voz','voicer':'Repetir voz','back log':'Historial','backlog':'Historial','load game':'Cargar partida','save game':'Guardar partida','game end':'Salir','newgame':'Nueva partida','return to title':'Volver al inicio','back to title':'Volver al inicio','character image':'Personajes',
 'cg':'Galería','cg gallery':'Galería','memory':'Recuerdos','memories':'Recuerdos','credits':'Créditos',
 'site':'Sitio web','website':'Sitio web','start game':'Iniciar','end game':'Terminar',
 'セーブ':'Guardar','ロード':'Cargar','戻る':'Volver','タイトルに戻る':'Volver al inicio','設定':'Ajustes',
 'はじめから':'Nueva partida','つづきから':'Continuar','続きから':'Continuar','終了':'Salir','はい':'Sí','いいえ':'No',
 'キャンセル':'Cancelar','決定':'Confirmar','選択':'Elegir','回想':'Recuerdos','環境設定':'Ajustes','タイトル':'Inicio',
 'save':'Guardar','load':'Cargar','config':'Ajustes','settings':'Ajustes','options':'Opciones',
 'skip':'Saltar','auto':'Auto','title':'Inicio','exit':'Salir','quit':'Salir','back':'Volver',
 'return':'Volver','start':'Iniciar','new game':'Nueva partida','continue':'Continuar',
 'gallery':'Galería','voice':'Voz','log':'Historial','history':'Historial','menu':'Menú',
 'q. save':'G. ráp.','q. load':'C. ráp.','qsave':'G. ráp.','qload':'C. ráp.','quicksave':'G. ráp.','quickload':'C. ráp.',
 'quick save':'G. ráp.','quick load':'C. ráp.','q.save':'G. ráp.','q.load':'C. ráp.',
 'yes':'Sí','no':'No','next':'Siguiente','previous':'Anterior','close':'Cerrar',
 'cancel':'Cancelar','confirm':'Confirmar','ok':'Aceptar','help':'Ayuda','sound':'Sonido',
 'volume':'Volumen','music':'Música','language':'Idioma','play':'Jugar','resume':'Continuar',
 'lets keep going':'Sigamos','lets end this here':'Dejémoslo aquí','keep going':'Continuar',
 'lets continue':'Continuemos','go back':'Volver','leave':'Salir','stay':'Quedarse',
 'accept':'Aceptar','accept his offer':'Aceptar su propuesta','reject his offer':'Rechazar su propuesta','decline':'Rechazar','wait':'Esperar','try again':'Intentar de nuevo',
 'lets go':'Vamos','give up':'Rendirse','end here':'Terminar aquí','stop here':'Parar aquí',
}
def label_key(s):
    # Apostrophe styles and final ellipses must not prevent a choice match.
    s=re.sub(r"[’‘`´']", '', s.strip().lower())
    import unicodedata
    s=unicodedata.normalize('NFKC',s).lower()
    s=re.sub(r'(?<=[ぁ-ヿ一-鿿]) +(?=[ぁ-ヿ一-鿿])','',s)
    return ' '.join(re.sub(r'[^a-z0-9. ぁ-ヿ一-鿿]','',s).strip(' .').split())
def ui_label(s):return UI_LABELS.get(label_key(s))
def combine_words(words):
    return {'text':' '.join(x['text'] for x in words),'x':min(x['x'] for x in words),'y':min(x['y'] for x in words),
            'w':max(x['x']+x['w'] for x in words)-min(x['x'] for x in words),
            'h':max(x['y']+x['h'] for x in words)-min(x['y'] for x in words)}
def separate_words(row):
    words=[]
    for v in row.get('words',[]):
        try:
            q={'text':str(v['text']).strip(),**{k:int(v[k]) for k in ('x','y','w','h')}}
            if q['text'] and q['w']>0 and q['h']>0:words.append(q)
        except (ValueError,KeyError,TypeError):continue
    if len(words)<2:return [row]
    # Keep ordinary phrases intact, but partition a strip of adjacent menu
    # labels and large inter-button gaps into independently fitted regions.
    controls=[];i=0
    while i<len(words):
        pair=combine_words(words[i:i+2]) if i+1<len(words) else None
        if pair and ui_label(pair['text']):controls.append(pair);i+=2
        elif ui_label(words[i]['text']):controls.append(words[i]);i+=1
        else:break
    if i==len(words) and len(controls)>=2:return controls
    groups=[[words[0]]]
    for q in words[1:]:
        prev=groups[-1][-1];gap=q['x']-(prev['x']+prev['w'])
        if gap>max(12,1.65*max(q['h'],prev['h'])):groups.append([q])
        else:groups[-1].append(q)
    return [combine_words(g) for g in groups] if len(groups)>1 else [row]
def region_lines(rows,w,h):
    out=[]
    for row in rows:
      for a in separate_words(row):
        try:s=str(a['text']).strip();x,y,bw,bh=(int(a[k]) for k in ('x','y','w','h'))
        except (ValueError,TypeError,KeyError):continue
        label=ui_label(s)
        if not (label or candidate(s,True)) or s.endswith((':','：')) or not (0<=x<x+bw<=w and 0<=y<y+bh<=h and bw>=5 and (5 if label else 8)<=bh<=180):continue
        if len(s)<2 and s!='I':continue
        out.append((s,x,y,bw,bh))
    return sorted(out,key=lambda a:(a[2],a[1]))[:160]
def scale_rows(rows,sx,sy):
    def scale(q):
        a=dict(q);x=round(a['x']/sx);y=round(a['y']/sy)
        a.update(x=x,y=y,w=max(1,round((q['x']+q['w'])/sx)-x),h=max(1,round((q['y']+q['h'])/sy)-y))
        if 'words' in q:a['words']=[scale(v) for v in q['words']]
        return a
    return [scale(q) for q in rows]

def ocr_command(language):
    src=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'ocr.ps1'
    return [str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(src),'-Language',language]

def ocr_file(path,language='en-US'):
    result=subprocess.run(ocr_command(language)+['-Image',str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,creationflags=0x08000000,env=clean_environment())
    if result.returncode:raise RuntimeError('OCR_NO_DISPONIBLE')
    obj=json.loads(result.stdout.decode('utf-8-sig'))
    if not isinstance(obj.get('lines'),list):raise ValueError('OCR_RESPONSE')
    return obj

class OCR:
    def __init__(self,language):self.language=language;self.proc=None;self.outputs=None
    def read(self,path):
        if not self.proc or self.proc.poll() is not None:
            self.close();self.outputs=queue.Queue()
            proc=subprocess.Popen(ocr_command(self.language)+['-Server'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=0x08000000,env=clean_environment())
            self.proc=proc;out=self.outputs
            def reader():
                for line in iter(proc.stdout.readline,b''):out.put(line)
                out.put(None)
            threading.Thread(target=reader,daemon=True).start()
        try:
            self.proc.stdin.write(json.dumps({'image':str(path)},ensure_ascii=True).encode()+b'\n');self.proc.stdin.flush()
            line=self.outputs.get(timeout=12)
            if not line:raise RuntimeError('OCR_EXIT')
            obj=json.loads(line.decode('utf-8-sig'))
            if not isinstance(obj.get('lines'),list):raise RuntimeError('OCR_FRAME')
            return obj
        except Exception:
            self.close();raise
    def close(self):
        if self.proc:
            try:self.proc.terminate()
            except OSError:pass
            self.proc=None
