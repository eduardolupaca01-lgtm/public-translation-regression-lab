"""RA08 bounded, persistent exact-source memory pages.
Data only; never loads or executes game code. Immutable pages are published
before the manifest, and only owned old pages are removed.
"""
from __future__ import annotations
import hashlib,json,os,re,secrets,contextlib
from collections import defaultdict
from pathlib import Path
from srpg_ra_runtime import ordinary,bounded,atomic,unique,TOKEN,SrpgError
from srpg_inplace_runtime import POLICY,lang,glossary
BUCKETS=1024
PAGE_LIMIT=32768
SCHEMA='srpg-warm-index-v1'
TERMS={"オン":"Sí","オフ":"No","高速":"Alta","普通":"Normal","低速":"Baja","瞬時":"Instant.","早送り":"Rápido","なし":"No","攻撃":"Ataque","命中":"Acierto","必殺":"Crítico","射程":"Alcance","耐久":"Durab.","所持":"En stock","守備":"Defensa","魔力":"Magia","力":"Fuerza","技":"Destreza","速さ":"Veloc.","幸運":"Suerte","魔防":"Def. mag.","移動":"Mov.","体格":"Constit.","修理":"Reparar","強化":"Mejorar","売却":"Vender","購入":"Comprar","武器強化":"Mejorar armas","アイテム修理":"Reparar objetos","物資補給":"Suministros","治療薬":"Medicina","ヒールミスト":"Bruma curativa","リペアハンマー":"Martillo reparador","戦闘画面の拡大":"Ampliar combate","リアル戦闘形式":"Combate animado","オートカーソル":"Cursor auto.","オートターンエンド":"Fin turno auto.","敵ターンスキップ":"Omitir turno rival","敵ユニットスピード":"Veloc. enemigo","ユニットスピード":"Veloc. unidad","マップのグリッド":"Cuadrícula","BGMの音量":"Vol. música","SEの音量":"Vol. efectos","情報収集":"Información","獲得ゴールド":"Oro obtenido","獲得ボーナス":"Bonos obtenidos","獲得アイテム":"Objetos obtenidos","ボーナスポイント":"Puntos de bonificación","アイテムの使用":"Usar objeto","アイテム交換":"Cambiar objetos","ストック交換":"Cambiar almacén","ユニット入替":"Cambiar unidades","ステータス確認":"Ver estado","身支度":"Equipamiento","チュートリアル":"Tutorial","確認":"Confirmar","はい":"Sí","いいえ":"No","キャンセル":"Cancelar"}
def display_term(source):
    if source in TERMS:return TERMS[source]
    m=re.fullmatch(r'(.+?)(\s*[-–]\s*\d+)',source)
    if m and m[1] in TERMS:return TERMS[m[1]]+m[2]
    return glossary(source)
def valid_pair(source,out):
    if not isinstance(source,str) or not isinstance(out,str) or not source or not out or source==out or not lang(source):return False
    if TOKEN.findall(source)!=TOKEN.findall(out) or not re.search(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]',TOKEN.sub('',out)):return False
    if '\0' in source or '\0' in out or any(ord(c)<32 and c not in '\r\n\t' for c in out):return False
    try:return len(source.encode('utf-16be'))<=9600 and len(out.encode('utf-16be'))<=24000
    except UnicodeError:return False
def bucket(source):
    b=source.encode('utf-16be');h=5381
    for i in range(0,len(b),2):h=(h*33+((b[i]<<8)|b[i+1]))&0xffffffff
    return h%BUCKETS
def memory_entries(mem):
    out={}
    for source,target in mem.db.execute('SELECT source,output FROM srpg_translation WHERE game=? AND policy=? ORDER BY source LIMIT 50000',(mem.game,POLICY)):
        if valid_pair(source,target):out[source]=display_term(source) or target
    return out
def read_manifest(root,r):
    try:
        m=json.loads(bounded(root/'warm-manifest.json',128*1024),object_pairs_hook=unique)
        if m.get('schema')!=SCHEMA or m.get('game')!=r['data_sha256'] or m.get('exe')!=r['original_sha256'] or m.get('policy')!=POLICY:return None
        if not re.fullmatch('warm-[0-9a-f]{16}',m.get('folder','')):return None
        files=m.get('files')
        if not isinstance(files,dict) or len(files)>BUCKETS or type(m.get('rows')) is not int or not 0<=m['rows']<=50000:return None
        if any(not re.fullmatch(r'(?:0|[1-9][0-9]{0,3})',k) or int(k)>=BUCKETS or not isinstance(h,str) or not re.fullmatch('[0-9a-f]{64}',h) for k,h in files.items()):return None
        ordinary(root/'live'/m['folder'],True)
        return m
    except (OSError,ValueError,TypeError,KeyError,SrpgError):return None
def index_folder(root,r):
    m=read_manifest(root,r)
    return (m['folder'],m['rows']) if m else ('-',0)
def cleanup(root,m):
    if not m:return
    folder=root/'live'/m['folder']
    try:ordinary(folder,True)
    except SrpgError:return
    for k,h in m['files'].items():
        path=folder/(k+'.txt')
        try:
            if hashlib.sha256(bounded(path,PAGE_LIMIT)).hexdigest()==h:path.unlink()
        except (OSError,SrpgError):pass
    with contextlib.suppress(OSError):folder.rmdir()
def publish_index(root,r,entries):
    live=root/'live'
    if not live.exists():live.mkdir()
    ordinary(live,True)
    groups=defaultdict(list);normalized={};ambiguous=set()
    for source,target in entries.items():
        if valid_pair(source,target):
            key=source.replace('\r\n','\n').replace('\r','\n');out=target.replace('\r\n','\n').replace('\r','\n')
            if key in normalized and normalized[key]!=out:ambiguous.add(key)
            else:normalized[key]=out
    for source,target in normalized.items():
        if source not in ambiguous:groups[bucket(source)].append((source,target))
    old=read_manifest(root,r);folder='warm-'+secrets.token_hex(8);path=live/folder
    path.mkdir()
    manifest={'schema':SCHEMA,'game':r['data_sha256'],'exe':r['original_sha256'],'policy':POLICY,'folder':folder,'rows':0,'files':{}}
    committed=False
    try:
        for ident,values in sorted(groups.items()):
            rows=[];size=128
            # Exact-source rows; overflow remains available in the live queue.
            for source,target in sorted(values,key=lambda v:(len(v[0])+len(v[1]),v[0])):
                line=(source.encode('utf-16be').hex()+'\t'+target.encode('utf-16be').hex()+'\n').encode('ascii')
                if size+len(line)>PAGE_LIMIT or len(rows)>=32:continue
                rows.append(line);size+=len(line)
            if not rows:continue
            data=('SRPG_WARM1\t%d\t%d\n'%(ident,len(rows))).encode()+b''.join(rows)+b'END\n'
            dst=path/(str(ident)+'.txt')
            with dst.open('xb') as f:f.write(data);f.flush()
            h=hashlib.sha256(data).hexdigest()
            if hashlib.sha256(bounded(dst,PAGE_LIMIT)).hexdigest()!=h:raise SrpgError('SRPG_WARM_INDEX_HASH')
            manifest['files'][str(ident)]=h;manifest['rows']+=len(rows)
        atomic(root/'warm-manifest.json',json.dumps(manifest,separators=(',',':')).encode('ascii'))
        committed=True
    finally:
        if not committed:cleanup(root,manifest)
    cleanup(root,old)
    return folder,manifest['rows']
