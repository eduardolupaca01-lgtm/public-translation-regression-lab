"""Neutral structural, safety and layout regressions; no commercial game assets."""
import collections,struct,tempfile,errno,shutil,subprocess,os,zipfile,json
from pathlib import Path
from contextlib import closing
from wolf_text import Resource,compatible,ESCAPE,Reader,Slots,commands,database_role,translation_role
from wolf_archive import obtain,apply_export,verify,legacy_aliases,install_catalogs,sha
from wolf_catalog import ExternalCatalog,RESTAURANT,opening_slots
from wolf_memory import Vault,checked_rows
from wolf_runtime import patterns,match_chunk
import sqlite3
from wolf_launch import retry_start,session_lock,startup_mode,is_owned_launch,SessionActive
from wolf_bank import WolfBank
from lz4.block import compress
def u(n):return struct.pack('<I',n)
def st(s):return u(len(s)+1)+s+b'\0'
def cmd(op,fields,args=(),extra=False):
    return bytes([len(args)+1])+u(op)+b''.join(u(a) for a in args)+bytes([0,len(fields)])+b''.join(st(t) for t in fields)+b'\0'+(b'\0' if extra else b'')
def common(marker):
    extra=marker==147
    rows=[cmd(101,[b'Please open the door.'],extra=extra),
          cmd(102,[b'Start',b'Continue',b'Game End'],[19],extra),
          cmd(150,[br'\f[20]Save'],[32,0,0,1,1,1,255,0,0,100,0],extra),
          cmd(150,[b'Image/Save.png'],[48,0,0,1,1,1,255,0,0,100,0],extra),
          cmd(122,[b'Save'],[1,0,0],extra)]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    body=u(1)+e+bytes([{144:144,147:146,143:143,202:145}[marker]])
    head=(b'\0W\0\0OL\0FC\0' if marker==143 else b'\0W\0\0OLUFC\0')+bytes([marker])
    if extra:
        b=compress(body,store_size=False);return head+u(len(body))+u(len(b))+b
    return head+body
def database():
    code=lambda x:st(x.encode('utf8'))
    project=u(1)+code('用語設定')+u(2)+code('[ﾒﾆｭｰ]アイテム')+code('内部ID')+u(1)+code('Row')+code('')+u(0)*5
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'Item')+st(b'Item')+b'\xc2'
    return raw,project
def empty_field_database():
    project=u(1)+st(b'Unused')+u(1)+st(b'')+u(0)+st(b'')+u(0)*5
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(0)+u(0)+b'\xc2'
    return raw,project

def alias_tests(d):
    root=Path(d)/'alias';source=root/'source';copy=root/'copy';side=root/'side'
    for a in (source,copy):
        (a/'Data/MapData').mkdir(parents=True);(a/'Data/BasicData').mkdir()
        (a/'Data/BasicData/CommonEvent.dat').write_bytes(common(143))
        (a/'Data/MapData'/'会社.mps').write_bytes(b'original' if a==source else b'translated')
    side.mkdir();w={};convert=lambda b:b.decode('cp1252')
    legacy_aliases(source,copy,side,w,convert)
    alias=copy/'Data/MapData'/('会社.mps'.encode('cp932').decode('cp1252'))
    assert w['legacy_path_aliases']==1 and alias.read_bytes()==b'translated'
    (copy/'Data/MapData'/'会社.mps').write_bytes(b'new translation')
    legacy_aliases(source,copy,side,w,convert)
    assert alias.read_bytes()==b'new translation'
    alias.write_bytes(b'unrelated file')
    legacy_aliases(source,copy,side,w,convert)
    assert w['legacy_path_unresolved']==1 and alias.read_bytes()==b'unrelated file'
    assert (source/'Data/MapData'/'会社.mps').read_bytes()==b'original'
    # Never produce aliases for verified Unicode common events.
    (source/'Data/BasicData/CommonEvent.dat').write_bytes(common(144))
    legacy_aliases(source,copy,side,w,convert);assert w['legacy_path_aliases']==0

def prep_window_smoke():
    if os.name!='nt':return
    import threading,time
    from wolf_preparation import PreparationWindow
    class TestSession:
        worker={'indexed':3,'pending':2,'startup_policy':'full'}
        opus={'translated':1,'cached':0}
        session={}
        preparation_early=threading.Event()
        preparation_full=threading.Event()
    session=TestSession();window=PreparationWindow(session)
    try:
        limit=time.monotonic()+8
        while not session.session and time.monotonic()<limit:time.sleep(.1)
        assert session.session.get('preparation_ui_ready') and not session.session.get('preparation_ui_error'),session.session
    finally:window.close()
    assert not window.thread.is_alive()
    import win32gui,win32con
    session=TestSession();session.session={'state':'preparing'}
    session.worker={'offline_requested':True,'offline_phase':'translating','offline_initial':100,'pending':35}
    window=PreparationWindow(session)
    try:
        limit=time.monotonic()+8
        while not hasattr(window,'play_button') and time.monotonic()<limit:time.sleep(.05)
        assert hasattr(window,'play_button'),session.session
        win32gui.PostMessage(window.play_button,win32con.BM_CLICK,0,0)
        assert session.preparation_early.wait(5),session.session
    finally:window.close()
    assert not window.thread.is_alive() and not session.session.get('preparation_ui_error')
    print('WOLF_V30_WINDOWS_PLAY_EARLY_BUTTON_OK',flush=True)

def catalog_tests(d):
    import csv,io,hashlib
    raw=b'// note\r\n/evcg,1/0\r\nAlex:\r\nOpen the door.\r\n\r\n/fin\r\n'
    doc=ExternalCatalog(raw,'evtext')
    assert len(doc.slots)==1 and doc.slots[0][3]=='Open the door.'
    translated,n,c=doc.build(lambda role,t:'Abre la puerta.')
    assert (n,c)==(1,0) and b'/evcg,1/0' in translated and b'Alex:' in translated and doc.same_structure(doc.reopen(translated))
    assert doc.build(lambda role,t:'/fin')[0]==raw
    tagged=b'\xef\xbb\xbf<<#001Title>>\r\nStart\r\n<</#>>\n<<#001Name>>\nAlex\n<</#>>\n<<#002>>\nOpen the door.\n<</#>>'
    doc=ExternalCatalog(tagged,'tags')
    assert len(doc.slots)==2
    translated,n,c=doc.build(lambda role,t:'Jugar' if role=='choice' else 'Abre la puerta.')
    assert (n,c)==(2,1) and b'Alex' in translated and doc.same_structure(doc.reopen(translated))
    stream=io.StringIO(newline='');writer=csv.writer(stream)
    writer.writerow(RESTAURANT);writer.writerow(['']*21)
    row=['']*21;row[0]='原文';row[1]='Apple';row[11]='Fresh fruit';row[15]='INTERNAL';writer.writerow(row)
    doc=ExternalCatalog(stream.getvalue().encode('utf8'),'restaurant')
    translated,n,c=doc.build(lambda role,t:'Manzana, roja' if role=='choice' else 'Fruta fresca')
    assert (n,c)==(2,1) and b'"Manzana, roja"' in translated and b'INTERNAL' in translated and doc.same_structure(doc.reopen(translated))
    host=Path(d)/'aux-original';copy=Path(d)/'aux-copy';side=Path(d)/'aux-side'
    for p in (host,copy):(p/'Data').mkdir(parents=True)
    side.mkdir();pack=host/'Data/AddLanguage.wolf';pack.write_bytes(b'DX\x08\0neutral')
    shutil.copyfile(pack,copy/'Data'/pack.name)
    bundle=side/'wolf-aux-AddLanguage.zip'
    with zipfile.ZipFile(bundle,'w') as z:
        for lang in ('ENG','JPN'):z.writestr('AddLanguage/'+lang+'/GameGuide.txt',tagged)
    receipt=side/'wolf-aux-receipt-v1.json'
    record={'AddLanguage':{'identity':{'archive':sha(pack)},'status':{'state':'catalog_unverified','files':2}}}
    receipt.write_text(json.dumps(record))
    w={};source=install_catalogs(host,copy,side,w)
    assert source and w['catalog_imports']['AddLanguage']['state']=='loose_verified'
    assert pack.exists() and not (copy/'Data'/pack.name).exists()
    for lang in ('ENG','JPN'):assert (copy/'Data/AddLanguage'/lang/'GameGuide.txt').read_bytes()==tagged
    # A truncated auxiliary export must retain the intact packed fallback.
    record['AddLanguage']['status']['files']=3;receipt.write_text(json.dumps(record))
    assert install_catalogs(host,copy,side,w) is None and (copy/'Data'/pack.name).read_bytes()==pack.read_bytes()

def layout_common():
    events=[]
    for i in range(64):
        rows=[cmd(0,[])]*48+[cmd(121,[],[9000003,16,1600088,8192])] if i==63 else []
        events.append(b'\x8e'+u(i)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91')
    return b'\0W\0\0OLUFC\0\x90'+u(64)+b''.join(events)+b'\x90'
def packed_tests(d):
    host=Path(d)/'packed';host.mkdir();side=host/'private';side.mkdir()
    game=host/'Game.exe';game.write_bytes(b'NEUTRAL')
    package=host/'Data.wolf';package.write_bytes(b'DX\x08\0neutral')
    reader=side/'provider.exe';reader.write_bytes(b'NEUTRAL')
    worker={};called=[]
    def fake(exe,stage,original):
        assert stage!=host and stage.is_relative_to(side) and (stage/'Data.wolf').is_file()
        called.append(1)
        data=stage/'Data';(data/'BasicData').mkdir(parents=True);(data/'MapData').mkdir()
        (data/'BasicData/CommonEvent.dat').write_bytes(common(144))
        (data/'BasicData/CDataBase.dat').write_bytes(b'unsupported optional schema')
        (data/'BasicData/CDataBase.project').write_bytes(b'new schema')
        (data/'MapData/Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
    exported=obtain(host,side,game,reader,worker,fake)
    assert worker['archive_slots']==5 and len(called)==1
    assert worker['archive_rejected_resources']==1 and worker['archive_critical_rejections']==0
    assert worker['archive_checks'][0]['file']=='BasicData/CDataBase.dat'
    assert obtain(host,side,game,reader,worker,fake)==exported and len(called)==1
    private=side/'game';private.mkdir();shutil.copyfile(package,private/'Data.wolf')
    apply_export(host,private,exported)
    assert package.read_bytes()==b'DX\x08\0neutral' and not (private/'Data.wolf').exists()
    assert (private/'Data/BasicData/CommonEvent.dat').read_bytes()==common(144)
    assert (private/'Data/BasicData/CDataBase.dat').read_bytes()==b'unsupported optional schema'
    # A normal direct-file retry must work after the full-game reader returns
    # a failure, without executing or changing the original executable.
    shutil.rmtree(exported)
    def direct(exe,stage,original):
        if original.name=='Game.exe':return 1
        assert original.name=='Data.wolf'
        fake(exe,stage,original);return 0
    exported=obtain(host,side,game,reader,worker,direct)
    assert worker['archive_reader_exit']==1 and worker['archive_direct_exit']==0
    # A damaged export must not be reused.
    (exported/'Data/BasicData/CommonEvent.dat').write_bytes(b'MODIFIED')
    try:obtain(host,side,game,reader,worker,fake);raise AssertionError('accepted damaged export')
    except ValueError:pass
    # Extracted but invalid core resources must produce a bounded private sample.
    shutil.rmtree(exported)
    def broken(exe,stage,original):
        fake(exe,stage,original)
        data=stage/'Data'
        (data/'BasicData/CommonEvent.dat').write_bytes(b'bad common')
        (data/'unrelated.png').write_bytes(b'not collected')
        (data/'save.dat').write_bytes(b'not collected')
    try:obtain(host,side,game,reader,worker,broken);raise AssertionError('accepted broken core')
    except ValueError as exc:assert str(exc)=='ARCHIVO_RECURSOS_NO_COMPATIBLES'
    assert worker['archive_phase']=='validate_extracted'
    assert worker['archive_critical_rejections']==1
    assert worker['archive_probe']=='wolf-probe-v20.zip'
    with zipfile.ZipFile(side/worker['archive_probe']) as z:
        assert z.testzip() is None
        assert set(z.namelist())=={'Data/BasicData/CommonEvent.dat','Data/BasicData/CDataBase.dat','Data/BasicData/CDataBase.project','Data/MapData/Map001.mps','informe.json'}
        assert json.loads(z.read('informe.json'))['checks'][0]['critical']
    assert package.read_bytes()==b'DX\x08\0neutral'
def packed_locale_c3_ca_tests(d):
    from wolf_archive import packed_english_locale, archives
    from wolf_memory import content_identity
    from wolf_launch import native_basic_folder
    root=Path(d)/'packed-en';root.mkdir();side=root/'private';side.mkdir()
    data=root/'Data';data.mkdir();game=root/'GamePro.exe';game.write_bytes(b'neutral')
    cfg=b'[DEFAULT]\nNextBoot_BasicFolder=BasicData_EN\n'
    (root/'Game.ini').write_bytes(cfg)
    folder=native_basic_folder(root)
    for n in ('BasicData','BasicData_EN','BasicData_SC','BasicData_TC','R18_BasicData_EN','MapData','Picture'):
        (data/(n+'.wolf')).write_bytes(b'DX\x08\0'+n.encode())
    originals={p:p.read_bytes() for p in data.iterdir()}
    assert packed_english_locale(root,folder) and not packed_english_locale(root,'BasicData_SC')
    assert {p.name for p in archives(root,folder)}=={'BasicData_EN.wolf','MapData.wolf'}
    assert content_identity(root,sha(game),folder)!=content_identity(root,sha(game))
    raw,project=database();raw=raw[:10]+b'\xc3'+raw[11:-1]+b'\xc3'
    event=common(202)
    for source,schema,role,old,new in ((raw,project,'choice','Item','Objeto'),(event,None,'dialogue','Please open the door.','Abre la puerta.')):
        doc=Resource(source,schema)
        result,n,_=doc.build(lambda r,t:new if (r,t)==(role,old) else None)
        assert n==1 and source!=result and doc.same_structure(doc.reopen(result))
        assert result[10]==source[10] and result[-1]==source[-1]
        try:Resource(source[:-1]+b'\xff',schema);raise AssertionError('accepted bad EOF')
        except ValueError:pass
    reader=side/'provider.exe';reader.write_bytes(b'neutral')
    worker={};calls=[]
    def fake(exe,stage,original):
        calls.append(original.name)
        if original.name=='GamePro.exe':
            assert (stage/'Data/BasicData_EN.wolf').is_file()
            assert not (stage/'Data/BasicData_SC.wolf').exists()
            # Game-mode reader failed to recognize the selected archive.
            return 1
        target=stage/original.stem;target.mkdir()
        if original.stem==folder:
            (target/'CommonEvent.dat').write_bytes(event)
            for name in ('DataBase','CDataBase','SysDatabase'):
                (target/(name+'.dat')).write_bytes(raw)
                (target/(name+'.project')).write_bytes(project)
            for name in ('Game.dat','TileSetData.dat'):(target/name).write_bytes(b'neutral')
        else:
            assert original.stem=='MapData'
            (target/'Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
        return 0
    exported=obtain(root,side,game,reader,worker,fake,basic_folder=folder)
    assert worker['archive_valid_resources']==5 and worker['archive_critical_rejections']==0
    assert calls==['GamePro.exe','BasicData_EN.wolf','MapData.wolf']
    assert obtain(root,side,game,reader,worker,fake,basic_folder=folder)==exported and len(calls)==3
    private=side/'game';shutil.copytree(data,private/'Data')
    (private/'Game.ini').write_bytes(cfg)
    apply_export(root,private,exported,folder)
    assert not (private/'Data/BasicData_EN.wolf').exists() and not (private/'Data/MapData.wolf').exists()
    for p,contents in originals.items():
        assert p.read_bytes()==contents
        if p.name not in ('BasicData_EN.wolf','MapData.wolf'):assert (private/'Data'/p.name).read_bytes()==contents
    assert (private/'Game.ini').read_bytes()==cfg and (root/'Game.ini').read_bytes()==cfg
    assert (private/'Data/BasicData_EN/CommonEvent.dat').read_bytes()==event
    target=private/'Data'/folder/'CommonEvent.dat'
    doc=Resource(event)
    localized,n,_=doc.build(lambda role,t:'Abre la puerta.' if (role,t)==('dialogue','Please open the door.') else None)
    assert n==1 and localized!=event
    target.write_bytes(localized)
    apply_export(root,private,exported,folder)
    assert target.read_bytes()==localized
    target.write_bytes(localized[:-1]+b'\xff')
    apply_export(root,private,exported,folder)
    assert target.read_bytes()==event
    broken=exported/'Data'/folder/'DataBase.dat';broken.write_bytes(raw[:-1]+b'\xff')
    try:verify(exported/'Data',{},folder);raise AssertionError('accepted broken locale DB')
    except ValueError:pass
    print('WOLF_C3_CA_NATIVE_SPLIT_EN_READBACK_AND_LOCALE_ISOLATION_OK',flush=True)

def active_locale_page_queue_tests(d):
    from wolf_launch import native_basic_folder,locale_observation,event_page_queue,preparation_budget
    root=Path(d)/'active-locale';root.mkdir();data=root/'Data';data.mkdir()
    side=root/'side';side.mkdir();private=side/'game';private.mkdir()
    game=root/'GamePro.exe';game.write_bytes(b'neutral')
    (root/'Game.ini').write_bytes(b'[DEFAULT]\n')
    folder='R18_BasicData_EN'
    cfg=('[DEFAULT]\nNextBoot_BasicFolder='+folder+'\n').encode()
    (private/'Game.ini').write_bytes(cfg)
    for name in ('BasicData','BasicData_EN',folder,'MapData','BasicData_SC'):
        (data/(name+'.wolf')).write_bytes(b'DX\x08\0'+name.encode())
    reader=side/'reader.exe';reader.write_bytes(b'neutral')
    worker={};raw,project=database()
    def provider(exe,stage,source):
        assert native_basic_folder(stage)==folder
        # Representative provider output: exact input archives left intact.
        base=stage/'Data'/folder;base.mkdir()
        for name in ('CommonEvent.dat','Game.dat','TileSetData.dat'):
            (base/name).write_bytes(common(202) if name.startswith('Common') else b'neutral')
        for name in ('DataBase','CDataBase','SysDatabase'):
            (base/(name+'.dat')).write_bytes(raw)
            (base/(name+'.project')).write_bytes(project)
        maps=stage/'Data'/'MapData';maps.mkdir()
        (maps/'Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
        assert (stage/'Data'/(folder+'.wolf')).is_file()
        return 0
    export=obtain(root,side,game,reader,worker,provider,basic_folder=folder,config_root=private)
    assert worker['archive_config_source']=='private' and worker['archive_valid_resources']==5
    assert obtain(root,side,game,reader,worker,provider,basic_folder=folder,config_root=private)==export
    shutil.copytree(data,private/'Data')
    bad=export/'Data'/(folder+'.wolf');before=bad.read_bytes()
    bad.write_bytes(b'wrong file')
    try:apply_export(root,private,export,folder);raise AssertionError('wrong pack accepted')
    except ValueError:pass
    assert (private/'Data'/(folder+'.wolf')).read_bytes()==before
    bad.write_bytes(before)
    apply_export(root,private,export,folder)
    assert not (private/'Data'/(folder+'.wolf')).exists()
    assert not (private/'Data/MapData.wolf').exists()
    assert (private/'Data/BasicData.wolf').read_bytes()==(data/'BasicData.wolf').read_bytes()
    assert (private/'Data/BasicData_SC.wolf').read_bytes()==(data/'BasicData_SC.wolf').read_bytes()
    assert (private/'Game.ini').read_bytes()==cfg
    assert locale_observation(private,'BasicData',worker) and worker['native_locale_next_boot']==folder
    assert not locale_observation(private,folder,worker)
    opening=('dialogue','Opening page');menu=('choice','Status')
    groups=[[('dialogue','Map %d'%i) for i in range(100)], [('dialogue','Event %d'%i) for i in range(100)]]
    alt=('dialogue','Alternate fragment');primary={opening,menu,*groups[0],*groups[1]}
    order=event_page_queue(primary,groups,[opening,alt],[],[menu],dict.fromkeys([alt,opening,menu,*groups[0],*groups[1]]))
    assert order[:2]==[opening,menu] and order[14]==groups[1][0] and order[-1]==alt
    assert len(order)==len(primary)+1 and startup_mode('event-page',5000,0)=='event-page'
    assert preparation_budget('event-page',True,True)==15
    print('WOLF_ACTIVE_PRIVATE_LOCALE_EXACT_INPUTS_PAGE_QUEUE_OK',flush=True)

def native_route_display_regressions(d):
    from wolf_launch import native_launch_args,native_argv_folders,route_observation,locale_observation,NATIVE_CORE
    from wolf_bank import actor_name_is_generic
    root=Path(d)/'native-route';root.mkdir()
    selected='R18_BasicData_EN';folder=root/'Data'/selected;folder.mkdir(parents=True)
    ini=root/'Game.ini';ini.write_text('[DEFAULT]\nNextBoot_BasicFolder='+selected+'\n')
    for name in (*NATIVE_CORE,'Game.dat','TileSetData.dat'):(folder/name).write_bytes(b'neutral fixture')
    assert native_launch_args(root,selected)==['-basic',selected]
    try:native_launch_args(root,'BasicData');raise AssertionError('explicit alternate ignored')
    except ValueError:pass
    for name in ('Game.dat','DataBase.dat'):
        (folder/name).unlink()
        try:native_launch_args(root,selected);raise AssertionError('incomplete locale launch')
        except ValueError:pass
        (folder/name).write_bytes(b'neutral fixture')
    packed=folder.with_suffix('.wolf');packed.write_bytes(b'neutral')
    try:native_launch_args(root,selected);raise AssertionError('ambiguous locale launch')
    except ValueError:pass
    packed.unlink()
    assert native_argv_folders(['game.exe','-basic',selected,'-basic2','BasicData_EN'])=={'-basic':selected,'-basic2':'BasicData_EN'}
    assert not native_argv_folders(['game.exe','-basic','../outside'])
    assert not native_argv_folders(['game.exe','-basic',selected,'-basic','BasicData'])
    w={};route_observation(['game.exe','-basic',selected],selected,w)
    assert w['native_route_state']=='prepared_requested' and not w['native_route_verified']
    ini.write_text('[DEFAULT]\nNextBoot_BasicFolder=\n')
    assert not locale_observation(root,selected,w) and w['native_locale_next_boot'] is None
    route_observation(['game.exe','-basic','BasicData_EN','-basic2','BasicData'],selected,w)
    assert w['native_route_state']=='other_locale_requested'
    assert not locale_observation(root,selected,w) and w['native_locale_restart_required']
    assert w['presentation_verified'] is False
    assert actor_name_is_generic('Townswoman B') and not actor_name_is_generic('Alice')
    bank=WolfBank(d,d,'route-display-neutral',collections.Counter())
    bank.names.update(('alice','townsfolk'))
    bank.known[('dialogue','Please check this.')]='Revisa esto.'
    src=r'\f[20]'+'[Name]: Alice\n'+r'\c[2]'+'Please check this.'
    expected=r'\f[20]'+'[Nombre]: Alice\n'+r'\c[2]'+'Revisa esto.'
    assert bank.lookup('dialogue',src)==expected and ESCAPE.findall(src)==ESCAPE.findall(expected)
    assert bank.lookup('choice','Townsfolk Opinion')=='Opinión local'
    assert bank.lookup('dialogue','[Townsperson]\nPlease check this.')=='[Townsperson]\nRevisa esto.'
    doc=Resource(common(202));sent='Please open the door.';target='Por favor abre la puerta.'
    raw,n,_=doc.build(lambda role,s:target if s==sent else s)
    assert n==1 and (sent,target) in doc.probe_pairs and doc.same_structure(doc.reopen(raw))
    doc.build(lambda role,s:s);assert not doc.probe_pairs
    bank.db.close()
    print('WOLF_EXPLICIT_ROUTE_CONSUMPTION_SAFE_LABELS_AND_EXACT_DISK_PROBE_OK',flush=True)

def dual_native_locale_tests(d):
    import types,threading
    from adaptadores import Adapter,digest
    import adaptadores
    from wolf_launch import (ENGLISH_PAIR,retained_native_folder,native_basic_folder,native_launch_args,
        route_observation,locale_observation,remember_native_folder,NATIVE_CORE)
    from wolf_archive import same_export_maps
    home=Path(d)/'dual-native-original';home.mkdir();data=home/'Data';data.mkdir()
    side=Path(d)/'dual-native-session';side.mkdir()
    game=home/'GamePro.exe';game.write_bytes(b'neutral launcher');h=digest(game)
    cfg=b'[DEFAULT]\r\nNextBoot_BasicFolder=R18_BasicData_EN\r\n'
    (home/'Game.ini').write_bytes(cfg)
    for folder in ('BasicData',*ENGLISH_PAIR,'BasicData_SC','MapData'):
        (data/(folder+'.wolf')).write_bytes(b'DX\x08\0'+folder.encode())
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    reader=side/'neutral-reader.exe';reader.write_bytes(b'neutral')
    db,project=database()
    fixture_map=bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0'
    def provider(exe,stage,g):
        folder=native_basic_folder(stage)
        assert folder in ENGLISH_PAIR and (stage/'Data'/(folder+'.wolf')).is_file()
        basic=stage/'Data'/folder;basic.mkdir()
        event=common(202 if folder==ENGLISH_PAIR[1] else 144)
        for name in ('CommonEvent.dat','Game.dat','TileSetData.dat'):
            (basic/name).write_bytes(event if name.startswith('Common') else b'neutral')
        for name in NATIVE_CORE[1:]:
            (basic/name).write_bytes(db);(basic/name).with_suffix('.project').write_bytes(project)
        maps=stage/'Data/MapData';maps.mkdir();(maps/'Map001.mps').write_bytes(fixture_map)
        return 0
    actual_obtain=adaptadores.obtain
    def fake_obtain(home,side,game,ignored,worker,**kwargs):
        return obtain(home,side,game,reader,worker,provider,**kwargs)
    adaptadores.obtain=fake_obtain
    try:
        session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),
                                      common={'revision':'neutral'},done=threading.Event(),persist=lambda *args:None)
        ad=Adapter(session,game,side,h,side/'exchange');ad.prepare()
        assert ad.worker['state']=='index',ad.worker
        assert set(ad.wolf_locale_sources)==set(ENGLISH_PAIR)
        assert ad.worker['native_companion_status']=={ENGLISH_PAIR[0]:'validated'}
        assert all(not (ad.copy/'Data'/(name+'.wolf')).exists() for name in ENGLISH_PAIR)
        assert (ad.copy/'Data/BasicData_SC.wolf').read_bytes()==originals[data/'BasicData_SC.wolf']
        assert same_export_maps(*ad.wolf_locale_sources.values())
        ad.bank=WolfBank(home,side,h,ad.s.opus,ad.wolf_content_id,ad.wolf_related_content)
        ad.bank.known[('dialogue','Please open the door.')]='Abre la puerta.'
        ad.index()
        assert set(ad.worker['native_prepared_locales'])==set(ENGLISH_PAIR)
        assert ad.worker['native_core_unparsed']==0 and ad.worker['database_files']==6
        assert all(ad.worker['native_locale_results'][folder]['replacements']>0 for folder in ENGLISH_PAIR)
        assert sum(p.suffix=='.mps' for p in set(ad.docs)|set(ad.wolf_audit_only))==1
        for name in ENGLISH_PAIR:
            target=ad.copy/'Data'/name/'CommonEvent.dat'
            assert 'Abre la puerta.' in [x[3] for x in Resource(target.read_bytes()).slots]
            assert ad.docs[target].same_structure(ad.docs[target].reopen(target.read_bytes()))
        assert all(p.read_bytes()==v for p,v in originals.items())
        assert (ad.copy/'Game.ini').read_bytes()==cfg
        # Engine consumes its one-shot config. The fingerprint-bound receipt
        # retains the explicit prior choice, rather than reverting to BasicData.
        (ad.copy/'Game.ini').write_bytes(b'[DEFAULT]\r\nNextBoot_BasicFolder=\r\n')
        folder,origin=retained_native_folder(home,ad.copy,side,h)
        assert folder==ENGLISH_PAIR[1] and origin=='retained_selection'
        assert native_launch_args(ad.copy,folder,True,ad.worker['native_prepared_locales'])==['-basic',ENGLISH_PAIR[1],'-basic2',ENGLISH_PAIR[0]]
        route_observation(['GamePro.exe','-basic',ENGLISH_PAIR[0]],folder,ad.worker)
        assert ad.worker['native_route_state']=='prepared_requested' and not ad.worker['native_route_verified']
        assert remember_native_folder(home,ad.copy,side,h,ENGLISH_PAIR[0],ad.worker['native_prepared_locales'])
        assert retained_native_folder(home,ad.copy,side,h)[0]==ENGLISH_PAIR[0]
        # Explicit language selection outranks history. Never promote the
        # normal edition to the edition-prefixed variant as its fallback.
        (ad.copy/'Game.ini').write_bytes(b'[DEFAULT]\nNextBoot_BasicFolder=BasicData_EN\n')
        assert native_launch_args(ad.copy,ENGLISH_PAIR[0],False,ENGLISH_PAIR)==['-basic',ENGLISH_PAIR[0]]
        assert retained_native_folder(home,ad.copy,side,h)==(ENGLISH_PAIR[0],'game_config')
        (ad.copy/'Game.ini').write_bytes(cfg)
        assert retained_native_folder(home,ad.copy,side,h)==(ENGLISH_PAIR[1],'game_config')
        other=ad.wolf_locale_sources[ENGLISH_PAIR[0]]/'Data/MapData/Map001.mps'
        raw=other.read_bytes();other.write_bytes(raw+b'changed')
        try:same_export_maps(*ad.wolf_locale_sources.values());raise AssertionError('different map accepted')
        except ValueError:pass
        other.write_bytes(raw)
        ad.bank.close()
    finally:adaptadores.obtain=actual_obtain
    print('WOLF_DUAL_ENGLISH_NATIVE_COPIES_SHARED_MAPS_RETAINED_SELECTION_READBACK_OK',flush=True)

def real_provider_smoke(d):
    provider=Path(__file__).with_name('UberWolfCli.exe').resolve()
    if os.name!='nt' or not provider.is_file():return
    host=Path(d)/'provider-fixture';host.mkdir();side=host/'private';side.mkdir()
    game=host/'Game.exe';shutil.copyfile(provider,game) # valid neutral PE; never executed
    data=host/'Data';(data/'BasicData').mkdir(parents=True);(data/'MapData').mkdir()
    (data/'BasicData/CommonEvent.dat').write_bytes(common(144))
    (data/'MapData/Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
    # Upstream pack mode is not used on real games. Try several supported
    # versions for a synthetic fixture; do not equate unavailable fixture
    # creation with successful archive reading.
    for mode in (0,2,3):
        result=subprocess.run([str(provider),'--pack',str(mode),str(game)],cwd=host,timeout=45,capture_output=True)
        print('WOLF_PROVIDER_FIXTURE_PACK',mode,result.returncode,
              result.stdout.decode('utf8','replace')[-500:],result.stderr.decode('utf8','replace')[-500:],flush=True)
        if result.returncode==0 and (data/'BasicData.wolf').is_file() and (data/'MapData.wolf').is_file():break
        for p in data.glob('*.wolf'):p.unlink()
    else:
        print('WOLF_PROVIDER_FIXTURE_UNAVAILABLE: real extraction not verified; neutral import contract tested',flush=True)
        return
    shutil.rmtree(data/'BasicData');shutil.rmtree(data/'MapData')
    worker={};exported=obtain(host,side,game,provider,worker)
    assert worker['archive_slots']==5 and (exported/'Data/BasicData/CommonEvent.dat').read_bytes()==common(144)
    print('WOLF_PROVIDER_REAL_NEUTRAL_ARCHIVE_OK')
def recovery_tests(d):
    folder=Path(d)/'local-vault';folder.mkdir()
    sha='4'*64;stats=collections.Counter()
    db=sqlite3.connect(':memory:');db.execute('CREATE TABLE traduccion(k TEXT PRIMARY KEY,dst TEXT NOT NULL)')
    db.execute('INSERT INTO traduccion VALUES (?,?)',('a'*64,'Nuevo'))
    v=Vault(folder,sha,db,stats);v.checkpoint(True)
    from contextlib import closing
    with closing(sqlite3.connect(v.seed)) as seed:
        seed.execute('CREATE TABLE traduccion(k TEXT PRIMARY KEY,dst TEXT NOT NULL)')
        seed.executemany('INSERT INTO traduccion VALUES (?,?)',[('a'*64,'Antiguo'),('b'*64,'Recuperado'),('bad','invalid')])
        seed.commit()
    assert v.merge()==1 and db.execute('SELECT dst FROM traduccion WHERE k=?',('a'*64,)).fetchone()==('Nuevo',)
    v.checkpoint(True)
    new=sqlite3.connect(':memory:');new.execute('CREATE TABLE traduccion(k TEXT PRIMARY KEY,dst TEXT NOT NULL)')
    assert Vault(folder,sha,new,stats).merge()==2
    assert len(checked_rows(v.path))==2
    # On Windows these renames fail if a SQLite connection was left open.
    for path in (v.path,v.seed):
        moved=path.with_suffix('.closed')
        path.rename(moved);moved.rename(path)
    db.close();new.close()
    sig=patterns([('A neutral sentence for tests','Una frase neutral de prueba')])
    src=set();dst=set();match_chunk('A neutral sentence for tests'.encode('utf-16-le'),sig,src,dst)
    match_chunk(b'Una frase neutral de prueba',sig,src,dst);assert src==dst=={0}
    text=b'<<#001001>>\nA neutral sentence.\n<</#>>\n'
    c=ExternalCatalog(text,'tags')
    assert opening_slots(Path('AddLanguage/ENG/EventScene.txt'),c)=={c.slots[0][0]}
    slots=Slots(variable_dialogue=True);slots.event=110
    commands(Reader(u(2)+cmd(122,[b'A neutral opening sentence.'],[3000000,0])+cmd(210,[],[500027,0])),collections.Counter(),'utf8',False,slots)
    assert len(slots)==1 and slots[0][0] in slots.priority

def generalized425_tests(d):
    from wolf_memory import content_identity
    from wolf_text import opening_priority
    from wolf_bank import speaker
    from wolf_catalog import catalog_kind
    folder=Path(d)/'identity';folder.mkdir()
    a=folder/'a';b=folder/'b'
    exe='7'*64
    for root,body in ((a,b'neutral one'),(b,b'neutral two')):
        (root/'Data/BasicData').mkdir(parents=True)
        (root/'Data/BasicData/CommonEvent.dat').write_bytes(body)
    ia,ib=content_identity(a,exe),content_identity(b,exe)
    assert ia!=ib and ia==content_identity(a,exe)
    # Same game moved to another directory retains its resource identity.
    shutil.copytree(a,folder/'copy');assert content_identity(folder/'copy',exe)==ia
    old=WolfBank(a,a,exe,collections.Counter())
    source='Please open the window.'
    old.db.execute('INSERT INTO traduccion VALUES (?,?)',(old.key('dialogue',source),'Abre la ventana, por favor.'))
    old.db.execute('INSERT INTO traduccion VALUES (?,?)',('a'*64,'Unrelated'))
    old.close()
    bank=WolfBank(a,a,exe,collections.Counter(),ia)
    assert bank.prior('dialogue',source)=='Abre la ventana, por favor.'
    assert bank.db.execute('SELECT count(*) FROM traduccion').fetchone()[0]==1
    assert bank.stats['legacy_memory_imported']==1
    bank.known[('dialogue','Good morning!')]='¡Buenos días!'
    bank.known[('dialogue','Please wait.')]='Espera, por favor.'
    t='＠Alex\nGood morning!\nPlease wait.'
    assert speaker(t)=='＠Alex\n' and bank.lookup('dialogue',t)=='＠Alex\n¡Buenos días!\nEspera, por favor.'
    assert all('＠Alex' not in k[1] for k in bank.segments('dialogue',t))
    assert bank.lookup('dialogue','>Please wait.')=='>Espera, por favor.'
    assert bank.lookup('dialogue','＠Alex\nGood morning!\nUncached line.')=='＠Alex\nGood morning!\nUncached line.'
    bank.close()
    script='【★シーン１００】\r\n◆背景：４０\r\n＠１\r\nPlease open the door.\r\n\r\n＠２\r\nPlease wait.\r\n'
    doc=ExternalCatalog(script.encode('utf-8-sig'),'scene_script')
    assert catalog_kind(Path('Text/OP.txt'))=='scene_script' and len(doc.slots)==2
    out,n,c=doc.build(lambda role,t:'Espera.' if 'wait' in t else 'Abre la puerta.')
    assert n==2 and doc.same_structure(doc.reopen(out)) and out.startswith(b'\xef\xbb\xbf') and '＠１'.encode() in out
    assert opening_slots(Path('Text/ＯＰ.txt'),doc)=={p for p,_,_,_ in doc.slots}
    assert doc.build(lambda r,t:'◆背景：５０')[0]==doc.source
    ev=ExternalCatalog(b'/fin\r\nThe sun rose.\r\n\r\nAlex:\r\nPlease wait.\r\n','evtext')
    assert [x[3] for x in ev.slots]==['The sun rose.','Please wait.']
    m=Resource(common(144));m.slots.calls[-1]={0}
    c=Resource(common(144));c.slots.events={p:0 for p,e,r,t in c.slots}
    assert opening_priority({Path('title.mps'):m,Path('CommonEvent.dat'):c})==2
    assert m.slots.priority and c.slots.priority
    slots=Slots();counts=collections.Counter()
    commands(Reader(u(1)+cmd(150,[b'Picture/OPtext_01.png'],[0,1,60,1,1,1,255,0,0,100,0])),counts,'utf8',False,slots)
    assert counts['image_text_assets']==1 and not slots

def regression427(d):
    from wolf_bank import speaker,english_residual
    from wolf_text import wrap_dialogue,compatible,dialogue_geometry,width
    folder=Path(d)/'neutral427';folder.mkdir()
    bank=WolfBank(folder,folder,'f'*64,collections.Counter())
    sample='Alex：\nGood morning!\nPlease wait.'
    bank.names.add('alex')
    bank.known['dialogue','Good morning!']='Buenos días!'
    assert speaker(sample)=='Alex：\n'
    assert bank.lookup('dialogue',sample)==sample
    assert ('dialogue',sample) in bank.incomplete_pairs
    bank.known['dialogue','Please wait.']='Espera, por favor.'
    assert bank.lookup('dialogue',sample)=='Alex：\nBuenos días!\nEspera, por favor.'
    assert compatible('Alex：\n')=='Alex:\n'
    assert english_residual("You should go with them.", "Deberías ir, you should go.")
    assert not english_residual("You should go with them.", "Deberías ir con ellos.")
    bank.known['choice','Information']='Información detallada'
    bank.remember_alternatives(('choice','Information'),['Información'])
    assert bank.fit_alternative('choice','Information','Información detallada',12)=='Información'
    src='The decision was made a long time ago.'
    dst='La decisión ya estaba tomada desde hacía muchísimo tiempo.'
    adjusted=wrap_dialogue(src,dst,34,3)
    assert adjusted and '\n' in adjusted and width(adjusted)<=34 and adjusted.split()==dst.split()
    assert wrap_dialogue(src,dst,34,1) is None
    assert wrap_dialogue(src,r'La decisión \v[1] ya estaba tomada.',20,3) is None
    slots=Slots()
    for i in range(7):slots.append((i,i+1,'dialogue','A neutral message with several words.\nPlease wait.'));slots.native_dialogue[i]=0
    assert dialogue_geometry(slots)[0][1]==2
    rows=[cmd(101,[b'A neutral message with several words.\nPlease wait.']) for _ in range(7)]
    rows.extend([cmd(101,[src.encode('utf8')]),cmd(122,[b'Unchanged command.'],[1,0,0])])
    evdat=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    doc=Resource(b'\0W\0\0OLUFC\0\x90'+u(1)+evdat+b'\x90')
    output,n,_=doc.build(lambda r,t:dst if t==src else t)
    assert n==1 and doc.wrapped==1 and doc.same_structure(doc.reopen(output))
    assert doc.reopen(output).slots[-1][3].split()==dst.split()
    ev=ExternalCatalog(b'/fin\r\nGood morning!\r\nPlease wait.\r\n','evtext')
    def lookup(r,t):return bank.lookup(r,t)
    lookup.needs_translation=bank.needs_translation
    bank.known.pop(('dialogue','Please wait.'))
    assert ev.build(lookup)[0]==ev.source
    bank.known['dialogue','Please wait.']='Espera, por favor.'
    raw,n,_=ev.build(lookup)
    assert n==2 and ev.same_structure(ev.reopen(raw))
    bank.close()
    source=folder/'source';copy=folder/'copy';side=folder/'side';side.mkdir()
    for root in (source,copy):
        (root/'Data/BasicData').mkdir(parents=True)
        (root/'Data/BasicData/CommonEvent.dat').write_bytes(common(143))
        (root/'Data/MapChip'/'会社').mkdir(parents=True)
        (root/'Data/MapChip'/'会社'/'会社.png').write_bytes(b'neutral image fixture')
    w={};decoder=lambda b:b.decode('cp1252')
    legacy_aliases(source,copy,side,w,decoder)
    name=decoder('会社'.encode('cp932'));alias=copy/'Data/MapChip'/name/(name+'.png')
    assert w['legacy_asset_aliases']==1 and alias.read_bytes()==b'neutral image fixture'
    assert not (source/'Data/MapChip'/name).exists()
    alias.write_bytes(b'unrelated');legacy_aliases(source,copy,side,w,decoder)
    assert w['legacy_asset_unresolved']==1 and alias.read_bytes()==b'unrelated'
    (source/'Data/BasicData/CommonEvent.dat').write_bytes(common(144))
    legacy_aliases(source,copy,side,w,decoder);assert w['legacy_asset_aliases']==0

def regression428(d):
    from wolf_bank import parts,lost_names,display_reflow
    from wolf_text import display_encoding,picture_capacity
    import types
    folder=Path(d)/'neutral428';folder.mkdir()
    bank=WolfBank(folder,folder,'e'*64,collections.Counter())
    bank.names.add('alex')
    source='Jordan：\nAlex? What did you say?'
    bank.known['dialogue','Alex? What did you say?']='¿Qué dijiste?'
    assert bank.lookup('dialogue',source)==source
    assert ('dialogue','What did you say?') in bank.segments('dialogue',source)
    bank.known['dialogue','What did you say?']='¿Qué dijiste?'
    assert bank.lookup('dialogue',source)=='Jordan：\nAlex? ¿Qué dijiste?'
    assert lost_names("Alex's book", 'El libro',bank.names)
    assert not lost_names("Alex's book", 'El libro de Alex',bank.names)
    assert display_reflow('Please\nwait\nthere.','Please wait there.','Espera allí.')=='Espera allí.'
    assert display_encoding('«Área»'+r'\v[1]','cp932')[0]=='"Area"'+r'\v[1]'
    try:display_encoding('Hola 🧩','cp932');raise AssertionError('unsupported glyph accepted')
    except UnicodeEncodeError:pass
    # An old cached choice can recover a new hypothesis without overwriting memory.
    item=('choice','Information');bank.known[item]='Información detallada'
    assert bank.fit_alternative(*item,bank.known[item],12) is None and item in bank.fit_requests
    model=types.SimpleNamespace(translate_batch=lambda inputs,**kw:[types.SimpleNamespace(hypotheses=[['Información']])])
    tokenizer=types.SimpleNamespace(encode=lambda t,**kw:[t],decode=lambda ts:ts[0])
    bank.load=lambda lang:(model,tokenizer,tokenizer,[])
    assert bank.retry_fit()==[item]
    assert bank.fit_alternative(*item,bank.known[item],12)=='Información'
    assert bank.known[item]=='Información detallada'
    assert not bank.fit_requests
    slots=Slots()
    for i,n in enumerate((20,24,30,35,38,44,48,50,52)):
        slots.append((i,i+1,'picture','A'*n));slots.picture_geometry[i]=(1,(32,100))
    slots.append((99,100,'picture','A'*64));slots.picture_geometry[99]=(2,(32,100))
    assert picture_capacity(slots)=={(1,(32,100)):50}
    assert startup_mode('auto',5000,0,10,4900)=='static'
    assert startup_mode('cached',5000,0,10,4900)=='cached'
    ev=ExternalCatalog(b'/fin\r\nGood morning!\r\nPlease wait.\r\n\r\nOpen the door.\r\n','evtext')
    assert list(map(len,ev.groups()))==[2,1]
    bank.close()
    # Custom graphics folders and inverse mojibake: independent of title.
    source=folder/'source';copy=folder/'copy';side=folder/'side';side.mkdir()
    decoder=lambda b:b.decode('cp1252')
    moji=decoder('会社'.encode('cp932'))
    reverse=decoder('会社2'.encode('cp932'))
    for root in (source,copy):
        (root/'Data/BasicData').mkdir(parents=True)
        (root/'Data/BasicData/CommonEvent.dat').write_bytes(common(143))
        (root/'Data/CustomArt').mkdir()
        (root/'Data/CustomArt'/'会社.png').write_bytes(b'neutral-1')
        (root/'Data/CustomArt'/(reverse+'.png')).write_bytes(b'neutral-2')
        (root/'Data/Save').mkdir()
        (root/'Data/Save'/'会社.png').write_bytes(b'not a media candidate')
    w={};legacy_aliases(source,copy,side,w,decoder)
    assert (copy/'Data/CustomArt'/(moji+'.png')).read_bytes()==b'neutral-1'
    assert (copy/'Data/CustomArt'/'会社2.png').read_bytes()==b'neutral-2'
    assert w['legacy_asset_inverse']==1 and w['legacy_asset_aliases']==2
    assert not (copy/'Data/Save'/(moji+'.png')).exists()
    assert not (source/'Data/CustomArt'/(moji+'.png')).exists()
    # Must not replace conflicting paths or write to the original.
    (copy/'Data/CustomArt'/(moji+'.png')).write_bytes(b'conflict')
    legacy_aliases(source,copy,side,w,decoder)
    assert w['legacy_asset_unresolved']>=1 and (copy/'Data/CustomArt'/(moji+'.png')).read_bytes()==b'conflict'

def regression429(d):
    from wolf_text import translation_role,database_role,probable_display_text
    from adaptadores import Adapter
    import types,threading
    folder=Path(d)/'neutral429';folder.mkdir()
    bank=WolfBank(folder,folder,'a'*64,collections.Counter())
    # Same generic text-picture opcode, no per-game variable profile:
    # long dialogue is independently translated rather than treated as a menu.
    old="The library closes at six, so please return the book before then."
    value="La biblioteca cierra a las seis; devuelve el libro antes."
    assert translation_role('picture',old,False)=='dialogue'
    assert translation_role('picture','Open map',False)=='choice'
    assert translation_role('picture',"The library closes now.\nPlease wait outside.",False)=='dialogue'
    bank.known['choice',old]=value
    assert bank.lookup('dialogue',old)==value
    assert bank.stats['picture_memory_migrated']==1
    long=' '.join(['Please wait at the library.']*20)
    bank.known['dialogue','Please wait at the library.']='Espera en la biblioteca.'
    assert bank.lookup('dialogue',long)==' '.join(['Espera en la biblioteca.']*20)
    two='Please return the book before the library closes. The librarian will be waiting at the front desk.'
    bank.known['dialogue','Please return the book before the library closes.']='Devuelve el libro antes de que cierre la biblioteca.'
    assert bank.lookup('dialogue',two)==two
    bank.known['dialogue','The librarian will be waiting at the front desk.']='El bibliotecario estará esperando en recepción.'
    assert bank.lookup('dialogue',two)=='Devuelve el libro antes de que cierre la biblioteca. El bibliotecario estará esperando en recepción.'
    assert bank.acceptable('Please return the book; wait there.','Devuelve el libro; espera allí.')
    assert not bank.acceptable('Please return the book.','Devuelve el libro. Data/secret.png')
    assert database_role('NPC Dialogues','Text')=='dialogue'
    assert database_role('NPC Dialogues','Internal Script') is None
    assert database_role('Quest IDs','Text') is None
    assert probable_display_text('An unclassified neutral phrase.')
    assert not probable_display_text('Data/Graphics/neutral.png')
    rows=[cmd(150,[old.encode('utf8')],[32,0,0,1,1,1,255,0,0,100,0]),
          cmd(122,[b'Unclassified example text.'],[1600005,0,0]),
          cmd(101,[br'\cself[5]']),
          cmd(101,[br'\udb[1:2:3]'])]
    ev=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    doc=Resource(b'\0W\0\0OLUFC\0\x90'+u(1)+ev+b'\x90')
    assert doc.audit=={'command:122:3:0':1}
    assert doc.references=={'cself':1,'udb':1}
    raw,n,c=doc.build(bank.lookup)
    assert n==1 and doc.same_structure(doc.reopen(raw))
    assert b'Unclassified example text.' in raw and br'\cself[5]' in raw and br'\udb[1:2:3]' in raw
    # Report distinguishes actual unresolved keys from the queue and never
    # includes original dialogue, translations, full paths or filenames.
    target=folder/'CommonEvent.dat'
    bad=('dialogue','Read another book.')
    key=('dialogue',old);bank.rejected.add(bad)
    fake=types.SimpleNamespace(slug='WOLF',wolf_keys={key,bad},wolf_all_static={bad},wolf_coverage_next=0,
        bank=bank,worker={'pending':0},docs={target:doc},ready={target:(1,0)},copy=folder,side=folder,
        wolf_doc_misses={target:{'dialogue':2}},wolf_deferred=set(),s=types.SimpleNamespace(common={'revision':'nativo-v4.37'}))
    Adapter.coverage(fake,True)
    report=(folder/'wolf-coverage-v1.json').read_text()
    assert fake.worker['pending']==0 and fake.worker['unresolved_keys']==1 and fake.worker['rejected_keys']==1 and fake.worker['static_pending']==1
    assert 'CommonEvent.dat' not in report and 'library' not in report and 'Unclassified example' not in report
    assert json.loads(report)['unclassified']=={'command:122:3:0':1}
    assert startup_mode('auto',100,0,0,38)=='static'
    bank.close()

def regression430(d):
    from wolf_archive import alternate_dx8, archives
    from adaptadores import Adapter
    import types
    folder=Path(d).resolve()/'alternate_dx8'
    data=folder/'Data';data.mkdir(parents=True)
    h=bytearray(256);h[:4]=b'DX\x08\0';h[4:8]=(32).to_bytes(4,'little');h[8:16]=(64).to_bytes(8,'little');h[16:24]=(128).to_bytes(8,'little')
    (data/'BasicData.data').write_bytes(h)
    assert alternate_dx8(folder)=={}
    (data/'MapData.data').write_bytes(b'DX\x08\0')
    assert alternate_dx8(folder)=={}
    (data/'MapData.data').write_bytes(h)
    assert alternate_dx8(folder)=={'BasicData.data':'DX8','MapData.data':'DX8'}
    assert archives(folder)==[]
    fake=types.SimpleNamespace(slug='WOLF',home=folder,worker={})
    Adapter.prepare(fake)
    assert fake.worker['state']=='unsupported' and fake.worker['reason']=='WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS'
    assert sorted(p.name for p in folder.iterdir())==['Data']
    assert (data/'BasicData.data').read_bytes()==h and (data/'MapData.data').read_bytes()==h
    print('WOLF_DX8_ALTERNATE_METADATA_ONLY_OK')

def regression431(d):
    from wolf_launch import preparation_budget
    from wolf_storage import storage_mode
    from wolf_text import visible_payload
    from adaptadores import Adapter
    import types
    assert preparation_budget('static',True)==15
    assert preparation_budget('opening',True)==15
    assert preparation_budget('30s',True)==15
    assert preparation_budget('auto',False,True)==15
    assert preparation_budget('cached',True)==0
    assert preparation_budget('full',True)==15
    assert preparation_budget('',True,False,False)==30
    assert visible_payload('Mapa') and visible_payload('…')
    assert not visible_payload('  \u200b\u2060') and not visible_payload(r'\c[1]  ')
    folder=Path(d)/'neutral431';folder.mkdir()
    assert storage_mode(folder)=='keep'
    cfg=folder/'wolf-storage.txt';cfg.write_text('compact',encoding='ascii')
    assert storage_mode(folder)=='compact'
    cfg.write_text('keep',encoding='ascii');assert storage_mode(folder)=='keep'
    raw=common(144);doc=Resource(raw)
    for invisible in ('   ','\u200b','\x01'):
        out,n,c=doc.build(lambda role,src:invisible)
        assert out==raw and n==0 and c==0
        assert doc.misses.get('invisible_result',0)+doc.misses.get('invalid_display_control',0)>0
    from wolf_catalog import ExternalCatalog
    catalog_raw=b'// comment\r\n/evcg,1/0\r\nAlex:\r\nOpen the door.\r\n/fin\r\n'
    cat=ExternalCatalog(catalog_raw,'evtext')
    assert cat.build(lambda r,t:'\u200b')[0]==catalog_raw
    assert cat.misses['invisible_result']>0
    key=('dialogue','Neutral phrase.')
    fake=types.SimpleNamespace(slug='WOLF',wolf_keys={key},wolf_all_static=set(),
        wolf_coverage_next=0,bank=types.SimpleNamespace(known={key:'Frase neutra.'},rejected=set()),worker={},
        docs={},ready={},copy=folder,side=folder,wolf_doc_misses={},wolf_deferred=set(),
        wolf_audit_only={folder/'Unclassified.mps':({'command:103:0:0':3},{},False,{'parsed_string_fields':4,'unclassified_probable':3,'unclassified_other':1},False)},
        s=types.SimpleNamespace(common={'revision':'nativo-v4.37'}))
    Adapter.coverage(fake,True)
    report=json.loads((folder/'wolf-coverage-v1.json').read_text())
    assert report['resources_audited']==1 and report['resources_without_verified_slots']==1
    assert report['unclassified']=={'command:103:0:0':3} and report['presentation_verified'] is False
    assert report['resources'][0]['audit_only'] and report['resources'][0]['applied']==0
    assert 'Unclassified.mps' not in str(report)
    assert report['field_inventory']['parsed_string_fields']==4 and report['field_inventory']['unclassified_other']==1
    print('WOLF431_NEUTRAL_BUDGET_VISIBLE_GUARD_FULL_AUDIT_OK')

def regression432(d):
    empty=Resource(b'\x00W\x00\x00OLUFC\x00\x90\x00\x00\x00\x00\x90')
    assert empty.counts['events']==0 and empty.field_inventory['parsed_string_fields']==0
    rows=[cmd(101,[b'Open the door.']),
          cmd(103,[b'OK',b'',b'Image/file.png',b'Unclassified sentence here.',b'\xff'])]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90'
    doc=Resource(raw)
    assert doc.field_inventory==dict(parsed_string_fields=6,verified_fields=1,
        unclassified_probable=1,unclassified_other=2,unclassified_empty=1,
        unclassified_decode_error=1,unclassified_untracked=0),doc.field_inventory
    out,n,c=doc.build(lambda r,t:'Abre la puerta.')
    assert n==1 and c==0 and doc.same_structure(doc.reopen(out))
    assert b'Unclassified sentence here.' in out and b'Image/file.png' in out and b'\xff' in out
    db,project=database();dbdoc=Resource(db,project)
    assert dbdoc.field_inventory['parsed_string_fields']==2 and dbdoc.field_inventory['verified_fields']==1
    assert dbdoc.field_inventory['unclassified_other']==1
    print('WOLF432_NEUTRAL_FULL_STRING_INVENTORY_OK')

def deferred_tests(d):
    from adaptadores import Adapter
    import types,threading
    folder=Path(d).resolve()/'deferred';folder.mkdir()
    raw,project=database();target=folder/'DataBase.dat';target.write_bytes(raw)
    doc=Resource(raw,project)
    session=types.SimpleNamespace(done=threading.Event(),game_exited=threading.Event())
    ad=types.SimpleNamespace(slug='WOLF',wolf_running=True,dirty={target},docs={target:doc},worker={'skipped':0},live={},wolf_deferred=set(),wolf_doc_misses={},wolf_doc_fit={},copy=folder,s=session,ready={},bank=types.SimpleNamespace(lookup=lambda r,t:'Objetos' if t=='Item' else t))
    Adapter.flush(ad)
    assert target.read_bytes()==raw and target in ad.wolf_deferred and not ad.dirty
    ad.wolf_running=False;ad.dirty.update(ad.wolf_deferred);session.done.set()
    Adapter.flush(ad,after_exit=True)
    assert target.read_bytes()==raw
    session.game_exited.set();Adapter.flush(ad,after_exit=True)
    assert target.read_bytes()!=raw and doc.same_structure(doc.reopen(target.read_bytes())) and not ad.dirty
    assert ad.live['resource_replacements']==1

def start_tests(d):
    calls=[]
    clock=[0.]
    def wait(v):clock[0]+=v
    def action():
        calls.append(1)
        if len(calls)<3:raise PermissionError(errno.EACCES,'sharing')
        return 'ok'
    assert retry_start(action,clock=lambda:clock[0],sleep=wait)=='ok' and len(calls)==3
    from wolf_launch import atomic_resource_replace
    resource=Path(d)/'atomic-neutral.txt';resource.write_bytes(b'old')
    stages=[];retries=[]
    def locked_replace(temp,dest):
        stages.append(temp);assert dest.read_bytes()==b'old' and temp.read_bytes()==b'new'
        if len(stages)<3:raise PermissionError(errno.EACCES,'sharing')
        os.replace(temp,dest)
    atomic_resource_replace(resource,b'new',seconds=2,replace=locked_replace,clock=lambda:clock[0],sleep=wait,onretry=retries.append)
    assert retries==[1,2] and len(set(stages))==1 and resource.read_bytes()==b'new' and not stages[0].exists()
    def always_locked(temp,dest):raise PermissionError(errno.EACCES,'sharing')
    try:atomic_resource_replace(resource,b'bad',seconds=.3,replace=always_locked,clock=lambda:clock[0],sleep=wait);raise AssertionError('sharing timeout')
    except PermissionError:pass
    assert resource.read_bytes()==b'new' and not list(resource.parent.glob('.ia-wolf-write-*.tmp'))

    locks=[]
    def lock(f,release):
        locks.append(release)
        if len(locks)==1:raise PermissionError(errno.EACCES,'sharing')
    with session_lock(Path(d)/'neutral.lock',locking=lock,seconds=1):assert locks==[False,False]
    assert locks[-1] is True
    assert startup_mode('auto',8532,12464)=='cached'
    assert startup_mode('auto',2000,12464)=='cached'
    assert startup_mode('auto',8001,0)=='cached'
    assert startup_mode('full',99999,123)=='opening'
    assert startup_mode('30s',1,0)=='opening'
    sha='123456789abc'+'0'*52;worker=Path(d)/'IATraductora.exe'
    class Proc:
        def is_running(self):return True
        def create_time(self):return 123.0
        def exe(self):return str(worker)
        def cmdline(self):return [str(worker),'Game.exe',sha,'WOLF RPG']
    p=Proc();lookup=lambda pid:p
    rec=dict(game_sha=sha[:12],mode='play',state='preparing',worker_pid=123,worker_started=123.)
    assert is_owned_launch(rec,sha,worker,'Game.exe',lookup)
    for wrong in ({'worker_started':100},{'mode':'warm'},{'state':'exited'},{'game_sha':'wrong'}):
        assert not is_owned_launch({**rec,**wrong},sha,worker,'Game.exe',lookup)
    assert not is_owned_launch(rec,sha,worker,'Other.exe',lookup)
    assert not is_owned_launch(rec,sha,worker.with_name('Other.exe'),'Game.exe',lookup)
    def busy(f,release):raise PermissionError(errno.EACCES,'sharing')
    def already_active(n):raise SessionActive()
    try:
        with session_lock(Path(d)/'busy.lock',locking=busy,seconds=1,onretry=already_active):raise AssertionError('duplicate session')
    except SessionActive:pass

def regression426(d):
    from wolf_bank import wolf_plain
    from memoria import plain
    from wolf_text import opening_priority
    from wolf_storage import compact_assets,restore_assets,RECEIPT
    from wolf_catalog import ExternalCatalog,opening_slots
    a=Path(d)/'reg426';a.mkdir()
    bank=WolfBank(a,a,'synthetic426',collections.Counter())
    key='Please let your friend rest.'
    assert not plain(key) and wolf_plain(key)
    assert not wolf_plain('let index = 2') and not wolf_plain('Data/Script.txt')
    bank.known[('dialogue',key)]='Deja descansar a tu amigo.'
    assert bank.lookup('dialogue',key)=='Deja descansar a tu amigo.'
    bank.known[('dialogue','Greetings,')]='Hola,'
    assert bank.lookup('dialogue',r'Greetings, \s[3]-kun.')==r'Hola, \s[3]-kun.'
    bank.close()
    raw='【Scene 01】\r\n＠???\r\nGreetings!\r\n\r\n＠１＋\r\nPlease wait.\r\n'.encode('utf8')
    doc=ExternalCatalog(raw,'scene_script')
    out,n,_=doc.build(lambda r,t:'¡Hola!' if t=='Greetings!' else 'Espera.')
    assert n==2 and doc.same_structure(doc.reopen(out)) and '＠???'.encode() in out and '＠１＋'.encode() in out
    assert len(opening_slots(Path('Text/OP.txt'),doc))==2
    args=[501150,85,0,0,0,0,0,1600005,1600005,1600005,1600005,1600005]
    rows=[cmd(122,[b'Neutral visible message.'],[1600005,0,0]),cmd(210,[],args),
          cmd(122,[b'Internal identifier'],[1600005,0,0]),cmd(210,[],args[:-1]+[1]),
          cmd(210,[b'',b'Confirm?',b'Accept',b'Cancel',b'',b''],[500012,16904277,2,0,0,0,0,0,0,0,0,0,1600010])]
    for enabled in (False,True):
        slots=Slots();slots.event=1;slots.scene_profile=enabled
        counts=collections.Counter();commands(Reader(u(len(rows))+b''.join(rows)),counts,'utf8',False,slots)
        assert [t[2:] for t in slots]==([('dialogue','Neutral visible message.'),('dialogue','Confirm?'),('choice','Accept'),('choice','Cancel')] if enabled else [])
    assert database_role('★自室のメニュー','メニュー名')=='choice'
    assert database_role('★自室のメニュー','InternalID') is None
    mo=Resource(common(144));assert opening_priority({Path('Map009.mps'):mo})==1 and mo.slots.priority
    assert startup_mode('auto',200,0,3)=='opening' and startup_mode('cached',200,0,3)=='cached'
    home=a/'original';copy=a/'copy'
    for root in (home,copy):
        (root/'Data/Save').mkdir(parents=True)
        (root/'Data/Picture').mkdir()
        for name,data in [('Picture.wolf',b'x'*65536),('BasicData.wolf',b'y'*65536),('Save/state.png',b's'*65536),('Picture/changed.png',b'z'*65536)]: (root/'Data'/name).write_bytes(data)
    (copy/'Data/Picture/changed.png').write_bytes(b'q'*65536)
    assert compact_assets(home,copy)==65536
    assert (copy/RECEIPT).exists() and not (copy/'Data/Picture.wolf').exists()
    assert (copy/'Data/BasicData.wolf').exists() and (copy/'Data/Save/state.png').exists() and (copy/'Data/Picture/changed.png').read_bytes()==b'q'*65536
    assert restore_assets(home,copy)==65536 and (copy/'Data/Picture.wolf').read_bytes()==(home/'Data/Picture.wolf').read_bytes()
    assert not (copy/RECEIPT).exists()
    assert compact_assets(home,copy)==65536
    (home/'Data/Picture.wolf').write_bytes(b'M'*65536)
    try:restore_assets(home,copy);raise AssertionError('changed original accepted')
    except ValueError as e:assert str(e)=='ALMACEN_ORIGINAL_DISTINTO'
    assert (copy/RECEIPT).exists() and not (copy/'Data/Picture.wolf').exists()

def regression_v11(d):
    import hashlib
    import wolf_text as wt
    from wolf_catalog import ExternalCatalog,EVENT_CSV_HEADER,event_csv_contract,csv_row_spans
    header=','.join(EVENT_CSV_HEADER)+',\r\n'
    raw=(header+'"Open the door.\r\nWait here.",1,2,3,0,KeepTag,4,5,6,7,\r\n'
         +'"Do not touch",1,2,3,1,CommandFile,4,5,6,7,\r\n'
         +header+'Hello.,1,2,3,0,,4,5,6,7,\r\n').encode('cp932')
    doc=ExternalCatalog(raw,'event_csv')
    assert len(doc.slots)==2
    mapping={'Open the door.\r\nWait here.':'Abre la puerta.\r\nEspera aqui.','Hello.':'Hola, amigo.'}
    out,n,c=doc.build(lambda role,t:mapping.get(t,t))
    assert n==2 and c==0 and doc.same_structure(doc.reopen(out))
    rr=csv_row_spans(out.decode('cp932'));before=csv_row_spans(raw.decode('cp932'))
    assert [[v for _,_,v in row[1:]] for row in rr]==[[v for _,_,v in row[1:]] for row in before]
    assert rr[1][0][2]=='Abre la puerta.\r\nEspera aqui.' and rr[2][0][2]=='Do not touch'
    no,n,_=doc.build(lambda role,t:'@SCRIPT')
    assert no==raw and n==0
    no,n,_=doc.build(lambda role,t:'Unsafe\nNew row')
    assert no==raw and n==0
    # Unknown CSV reader cannot be activated by a familiar filename.
    root=Path(d)/'v11-unverified';(root/'Data/EventCSV').mkdir(parents=True);(root/'Data/BasicData').mkdir()
    (root/'Data/EventCSV/1.csv').write_bytes(raw)
    (root/'Data/BasicData/CommonEvent.dat').write_bytes(common(144))
    assert not event_csv_contract(root,'BasicData')
    # A similarly shaped named call does not qualify absent the independently
    # verified reader contract. Mock only its command-name hash in this fixture.
    from unittest.mock import patch
    identifier=b'NeutralRenderer';expected=hashlib.sha256(identifier).hexdigest()
    commands_raw=u(3)+cmd(300,[identifier,b'Open the door.'],[0,4113,0,0])+cmd(300,[b'Other',b'Keep this'],[0,4113,0,0])+cmd(300,[identifier,b'Keep flags'],[0,1,0,0])
    with patch.object(wt,'DISPLAY_CALL_NAME',expected):
        for mode in (False,True):
            slots=Slots();slots.display_call_profile=mode
            commands(Reader(commands_raw),collections.Counter(),'utf8',False,slots)
            assert [x[3] for x in slots]==(['Open the door.'] if mode else [])
    # Independent dashboard lines: preserve values, brackets, control codes,
    # original multiline structure; reject overly wide label, not all rows.
    panel='[Name]: Alice\nLevel: '+r'\v[0]'+'\nCurrent Health: '+r'\v[1]'
    assert len(wt.status_panel_rows(panel))==3
    assert wt.status_panel_rows('Open the door.\nCome back later.\nHello!') is None
    rows=[cmd(150,[panel.encode()], [32,1,0,1,1,1,255,0,0,100,0])]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    r=Resource(b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90')
    localized,n,_=r.build(lambda role,t:{'Name':'Nombre','Level':'Nivel','Current Health':'A phrase which is too wide for this panel'}.get(t,t))
    assert n==1 and r.status_rows_applied==2 and r.status_rows_pending==1 and r.same_structure(r.reopen(localized))
    assert '[Nombre]: Alice\nNivel: '+r'\v[0]'+'\nCurrent Health: '+r'\v[1]'==r.reopen(localized).slots[0][3]
    print('WOLF_V11_EVENT_CSV_AND_DISPLAY_OPERAND_AND_STATUS_ROWS_OK',flush=True)

def regression_v12(d):
    from wolf_catalog import ExternalCatalog,EVENT_CSV_HEADER,csv_row_spans
    import wolf_text as wt
    import collections
    # Exact operand 1 only; lookalike call, nonempty identifier, other flag
    # values and speaker-identity call must never become display slots.
    rows=[cmd(210,[b'',b'Check the door.'],[500510,4113,7,0]),
          cmd(210,[b'',b'Open the menu.'],[500220,4112,0]),
          cmd(210,[b'InternalName',b'Keep identifier'],[500510,4113,7,0]),
          cmd(210,[b'',b'Keep flags'],[500510,4112,7,0]),
          cmd(210,[b'',b'Keep speaker'],[500529,4112,7]),
          cmd(210,[b'',b'Keep extra',b'Other'],[500220,4112,0]),
          cmd(210,[b'',b''],[500220,4112,0])]
    commands_raw=u(len(rows))+b''.join(rows)
    for enabled in (False,True):
        slots=Slots();slots.display_call_profile=enabled
        counts=collections.Counter();commands(Reader(commands_raw),counts,'utf8',False,slots)
        assert [x[3] for x in slots]==(['Check the door.','Open the menu.'] if enabled else [])
        assert counts['notification_dialogue']==(2 if enabled else 0)
    # A valid contextual translation may collapse a visual line. CSV cannot
    # accept that. Queue alternatives and choose a line-preserving assembly.
    with closing(WolfBank(d,d,'neutral-v12',collections.defaultdict(int))) as bank:
        source='Be quiet\r\nright now.'
        bank.known['dialogue','Be quiet right now.']='Silencio.'
        assert bank.lookup('dialogue',source)=='Silencio.'
        assert bank.lookup('dialogue',source,preserve_breaks=True)==source
        keys=bank.segments('dialogue',source,preserve_breaks=True)
        assert ('dialogue','Be quiet') in keys and ('dialogue','right now.') in keys
        header=','.join(EVENT_CSV_HEADER)+',\r\n'
        raw=(header+'"'+source+'",1,2,3,0,KeepTag,4,5,6,7,\r\n').encode('cp932')
        doc=ExternalCatalog(raw,'event_csv')
        bank.known['dialogue','Be quiet']='Silencio'
        bank.known['dialogue','right now.']='Ahora mismo.'
        out,n,c=doc.build(lambda role,text:bank.lookup(role,text,preserve_breaks=True))
        assert n==1 and c==0 and doc.same_structure(doc.reopen(out))
        assert csv_row_spans(out.decode('cp932'))[1][0][2]=='Silencio\r\nAhora mismo.'
        assert bank.lookup('dialogue',source)=='Silencio.'
    print('WOLF_V12_EXACT_NOTICE_AND_CSV_LINE_FALLBACK_OK',flush=True)

def regression_v13(d):
    import hashlib
    from unittest.mock import patch
    import wolf_text as wt
    # Synthetic compressed map: literal text only, never command or speaker
    # operands. Actual production hash allowlists carry no game text.
    name=b'NeutralRendererIdentifier'
    rows=[cmd(210,[b'',b'Check the door.'],[500510,4113,7,0],extra=True),
          cmd(300,[name,b'Open the menu.'],[0,4113,1,0],extra=True),
          cmd(210,[b'',b'Keep speaker'],[500529,4112,7],extra=True),
          cmd(210,[b'Keep command',b'Keep identifier'],[500510,4113,7,0],extra=True)]
    page=b'y'+u(0)+st(b'')+bytes(47)+u(0)+u(len(rows))+b''.join(rows)+u(4)+bytes(4)+b'z'
    event=b'o9\x30\0\0'+u(0)+st(b'Neutral event')+bytes(8)+u(1)+bytes(4)+page+b'p'
    body=st(b'Neutral map')+u(0)+u(1)+u(1)+u(1)+u(3)+u(3)+u(0xffffffff)+event+b'f'
    packed=compress(body,store_size=False)
    raw=bytes(10)+b'WOLFM\0'+u(85)+u(103)+bytes([105])+u(len(body))+u(len(packed))+packed
    sha=hashlib.sha256(raw).hexdigest()
    cores=dict(wt.DISPLAY_CALL_LOCALE_CORES)
    assert len(cores)==2
    assert not wt.verified_display_call_map(sha,cores)
    with patch.object(wt,'DISPLAY_CALL_MAPS',frozenset((sha,))),patch.object(wt,'DISPLAY_CALL_NAME',hashlib.sha256(name).hexdigest()):
        assert wt.verified_display_call_map(sha,cores)
        assert not wt.verified_display_call_map('0'*64,cores)
        assert not wt.verified_display_call_map(sha,dict(list(cores.items())[:1]))
        assert not wt.verified_display_call_map(sha,{**cores,'BasicData_EN':'0'*64})
        assert not wt.verified_display_call_map(sha,{**cores,'Unknown':'0'*64})
        assert Resource(raw).counts['display_call_dialogue']==0
        doc=Resource(raw,display_call_profile=wt.verified_display_call_map(sha,cores))
        assert doc.compressed and doc.counts['display_call_dialogue']==2
        assert doc.counts['notification_dialogue']==1
        assert [x[3] for x in doc.slots]==['Check the door.','Open the menu.']
        translated={'Check the door.':'Mira la puerta.','Open the menu.':'Abre el menu.'}
        out,n,c=doc.build(lambda role,text:translated.get(text,text))
        assert n==2 and c==0 and doc.same_structure(doc.reopen(out))
        assert [x[3] for x in doc.reopen(out).slots]==list(translated.values())
        assert all(t in doc.reopen(out).body for t in (name,b'Keep speaker',b'Keep command',b'Keep identifier'))
    print('WOLF_V13_VERIFIED_SHARED_MAP_DISPLAY_CALLS_OK',flush=True)

def regression_v14(d):
    import hashlib,types,re
    import wolf_text as wt
    from wolf_storage import support_bundle
    from wolf_launch import is_owned_launch
    from unittest.mock import patch
    # 29 typed tables; only the inspected master table and field can
    # activate the NPC script profile. Entire unrelated cells stay exact.
    schema=[];binary=[]
    for i in range(29):
        names=['Internal'] if i!=28 else ['Scenario','Map','Actor','X','Y','Dir','テキスト']
        table='Unused' if i!=28 else 'ﾏｯﾌﾟｷｬﾗ配置ﾏｽﾀ'
        schema.append(st(table.encode('utf8'))+u(len(names))+b''.join(st(n.encode('utf8')) for n in names)+u(0)+st(b'')+u(0)*5)
        ids=[2000] if i!=28 else [1000,1001,1002,1003,1004,1005,2000]
        row=st(b'Immutable') if i!=28 else b''.join(u(j+10) for j in range(6))+st(b'Check the door.\r\nPFD\nOpen the menu.\r\nVAL 1:2\nKeep going.\nEND')
        binary.append(u(0xfffffffe)+u(0)+u(len(ids))+b''.join(u(n) for n in ids)+u(1)+row)
    project=u(29)+b''.join(schema)
    raw=b'\0W\0\0OLUFM\0\xc2'+u(29)+b''.join(binary)+b'\xc2'
    assert not Resource(raw,project).slots
    with patch.object(wt,'NPC_SCRIPT_PROOFS',(hashlib.sha256(raw).hexdigest(),hashlib.sha256(project).hexdigest())):
        doc=Resource(raw,project)
        assert doc.counts['npc_script_fields']==1 and len(doc.slots)==1
        source=doc.slots[0][3]
        assert [v for a,v in wt.npc_script_parts(source) if a]==['Check the door.','Open the menu.','Keep going.']
        translations={'Check the door.':'Mira la puerta.','Open the menu.':'Abre el menu.','Keep going.':'Sigue adelante.'}
        out,n,c=doc.build(lambda role,text:translations.get(text,text))
        assert (n,c)==(1,0) and doc.npc_script_pages_applied==3 and not doc.npc_script_pages_pending
        reread=doc.reopen(out);assert doc.same_structure(reread)
        assert wt.npc_script_shape(source)==wt.npc_script_shape(reread.slots[0][3])
        assert all(v in reread.body for v in (b'PFD',b'VAL 1:2',b'END',b'Immutable'))
        for value in ('PFD','VAL 55:0','%Next','!New','#unsafe','New\nline','END not text'):
            wrong,nn,cc=doc.build(lambda role,text:value)
            assert wrong==raw and (nn,cc)==(0,0),value
        a,b,role,text=reread.slots[0]
        changed=text.replace('PFD','END',1).encode()
        tampered=reread.prefix+reread.body[:a]+st(changed)+reread.body[b:]
        assert not doc.same_structure(doc.reopen(tampered))
        # Local report is useful without shipping the game or its images.
        root=Path(d)/'support-v14';copy=root/'juego';side=root/'side'
        target=copy/'Data/BasicData/DataBase.dat';target.parent.mkdir(parents=True);side.mkdir()
        target.write_bytes(out);(copy/'Data'/'Secret.png').write_bytes(b'media')
        (copy/'Game.exe').write_bytes(b'not executable')
        (copy/'Data'/'save.sav').write_bytes(b'save')
        result=support_bundle(types.SimpleNamespace(copy=copy,docs={target:doc},wolf_content_id='0'*64),side)
        assert result['diagnostic_bundle_state']=='complete' and result['diagnostic_bundle_resources']==1
        with zipfile.ZipFile(side/'wolf-diagnostico.zip') as z:
            assert set(z.namelist())=={'original/Data/BasicData/DataBase.dat','privado/Data/BasicData/DataBase.dat','original/Data/BasicData/DataBase.project','manifest.json'}
            assert z.read('original/Data/BasicData/DataBase.dat')==raw and z.read('privado/Data/BasicData/DataBase.dat')==out
    # Same ownership test, but finalizing workers are distinct from running
    # games; caller may queue behind their mutex, not silently return.
    exe=Path(d)/'worker.exe';sha='1'*64
    proc=types.SimpleNamespace(is_running=lambda:True,create_time=lambda:100.0,exe=lambda:str(exe),cmdline=lambda:['worker','Game.exe',sha,'WOLF RPG'])
    record=dict(game_sha=sha[:12],mode='play',state='finalizing',worker_pid=123,worker_started=100.0)
    assert not is_owned_launch(record,sha,exe,'Game.exe',lambda _:proc)
    assert is_owned_launch(record,sha,exe,'Game.exe',lambda _:proc,include_finalizing=True)
    print('WOLF_V14_NPC_PAGE_CONTROL_AND_SUPPORT_BUNDLE_OK',flush=True)


def regression_v15(d):
    from wolf_fast_start import save_ready,restore_ready,RECEIPT,BUDGET,checkpoint
    from wolf_launch import preparation_budget,startup_mode
    from types import SimpleNamespace
    from unittest.mock import patch
    import wolf_text,wolf_archive,wolf_bank,hashlib,shutil,time
    root=Path(d)/'fast-v15';home=root/'source';side=root/'worker';copy=side/'juego'
    for path in (home/'Data/BasicData',home/'Data/MapData',side):path.mkdir(parents=True)
    game=home/'Game.exe';game.write_bytes(b'neutral executable fixture, never run')
    exe_sha=hashlib.sha256(game.read_bytes()).hexdigest()
    (home/'Data/BasicData/CommonEvent.dat').write_bytes(common(202))
    (home/'Data/MapData/Map001.mps').write_bytes(b'neutral map fixture')
    (home/'Data/BasicData/DataBase.dat').write_bytes(database()[0])
    shutil.copytree(home,copy)
    (copy/'.ia-copia-3').write_text(exe_sha)
    localized=copy/'Data/BasicData/CommonEvent.dat';doc=Resource(localized.read_bytes())
    written,n,c=doc.build(lambda role,t:'Abre la puerta.' if t=='Please open the door.' else None)
    assert n==1;localized.write_bytes(written)
    def make():
        ad=SimpleNamespace(home=home,side=side,copy=copy,game=game,sha=exe_sha,
                           wolf_content_id='b'*64,wolf_related_content=(),wolf_basic_folder='BasicData',
                           wolf_source=home,wolf_locale_sources={},wolf_catalog_source=None,
                           wolf_alias_sources=set(),worker={'state':'resources','native_core_unparsed':0,
                           'unresolved_keys':30000},live={'resource_replacements':1,'resource_choices':0},
                           docs={localized:doc},wolf_disk_verified={localized},ready={localized:(1,0)},procgame=copy/game.name)
        return ad
    saved=make();assert save_ready(saved)
    restored=make()
    begin=time.monotonic()
    # The normal play handoff must not parse resources, load OPUS, copy
    # assets or extract archives regardless of the pending queue.
    with patch.object(wolf_text.Resource,'__init__',side_effect=AssertionError('parsed at launch')),          patch.object(wolf_archive,'obtain',side_effect=AssertionError('unpacked at launch')),          patch.object(wolf_bank.WolfBank,'load',side_effect=AssertionError('OPUS at launch')),          patch.object(shutil,'copyfile',side_effect=AssertionError('copied at launch')):
        assert restore_ready(restored,begin+BUDGET)
    assert restored.fast_launch and restored.worker['startup_policy']=='cached-background'
    assert restored.worker['prelaunch_pending']==30000 and restored.worker['prelaunch_applied']==1
    assert restored.ready=={localized:(1,0)} and restored.wolf_disk_verified=={localized}
    assert restored.worker['pending']==30000 and restored.worker['pending_estimate']
    assert time.monotonic()-begin<15 and localized.read_bytes()==written
    assert (home/'Data/BasicData/CommonEvent.dat').read_bytes()==doc.source
    assert all(preparation_budget(mode,True)<=15 for mode in ('auto','full','30s','opening','static','event-page','evtext','cached'))
    assert startup_mode('full',30000,1000)!='full'
    # Any source/private change or expired deadline rejects the fast handoff.
    try:restore_ready(make(),time.monotonic()-1);raise AssertionError('expired deadline accepted')
    except TimeoutError:pass
    with localized.open('ab') as f:f.write(b'x')
    try:restore_ready(make(),time.monotonic()+15);raise AssertionError('altered private accepted')
    except ValueError as e:assert str(e)=='WOLF_LISTO_COPIA_CAMBIO'
    localized.write_bytes(written);assert save_ready(saved)
    with (home/'Data/BasicData/CommonEvent.dat').open('ab') as f:f.write(b'x')
    try:restore_ready(make(),time.monotonic()+15);raise AssertionError('altered source accepted')
    except ValueError as e:assert str(e)=='WOLF_LISTO_ORIGEN_CAMBIO'
    try:save_ready(saved);raise AssertionError('new source certified after play')
    except ValueError as e:assert str(e)=='WOLF_LISTO_ORIGEN_CAMBIO'
    print('WOLF_V15_FAST_HANDOFF_NO_INDEX_COPY_OR_OPUS_15S_OK',flush=True)


def regression_v16(d):
    import threading,types,hashlib
    from unittest.mock import patch
    from adaptadores import Adapter
    from wolf_catalog import catalog_kind,legacy_evtext_contract,ExternalCatalog
    from wolf_archive import legacy_script_aliases
    from wolf_memory import content_identity
    from wolf_fast_start import snapshot
    from wolf_export_runtime import evtext_queue,evtext_target
    from wolf_runtime import scene_names
    root=Path(d)/'v16';home=root/'source';side=root/'worker';copy=side/'juego'
    for parent in (home/'Data/BasicData',home/'Data/EVtext',home/'Data/EVtext2',side):parent.mkdir(parents=True)
    core=common(143);(home/'Data/BasicData/CommonEvent.dat').write_bytes(core)
    a=home/'Data/EVtext'/'00_開始_01.txt';b=home/'Data/EVtext2'/'002_extra.txt'
    original=b'// comment\r\n/stand 12\r\nAlex:\r\nOpen the door.\r\n\r\n*branch_id\r\n/fout\r\nPlease wait.\r\n'
    a.write_bytes(original);b.write_bytes(original)
    assert catalog_kind(a.relative_to(home/'Data')) is None and not legacy_evtext_contract(home,'BasicData')
    assert catalog_kind(a.relative_to(home/'Data'),legacy_reader=True)=='legacy_evtext'
    assert catalog_kind(b.relative_to(home/'Data'),legacy_reader=True)=='legacy_evtext'
    doc=ExternalCatalog(original,'legacy_evtext')
    assert [t for _,_,_,t in doc.slots]==['Open the door.','Please wait.']
    pairs={'Open the door.':'Abre la puerta.','Please wait.':'Espera, por favor.'}
    out,n,c=doc.build(lambda role,text:pairs.get(text,text))
    assert n==2 and doc.same_structure(doc.reopen(out)) and b'*branch_id' in out and b'/stand 12' in out and b'Alex:' in out
    bad,n,c=doc.build(lambda role,text:'*new_branch' if text=='Open the door.' else text)
    assert n==0 and bad==original
    shutil.copytree(home,copy)
    target=copy/a.relative_to(home);target.write_bytes(out)
    with patch('wolf_catalog.LEGACY_EVTEXT_CORE',hashlib.sha256(core).hexdigest()):
        assert legacy_evtext_contract(home,'BasicData')
        old_id=content_identity(home,'a'*64,include_legacy_evtext=False)
        new_id=content_identity(home,'a'*64)
        assert old_id!=new_id
        w={};convert=lambda raw:raw.decode('cp1252',errors='replace')
        sources=legacy_script_aliases(home,copy,side,w,'BasicData',decoder=convert)
        assert target.relative_to(copy).as_posix().casefold() in sources
        alias=target.with_name(convert(target.name.encode('cp932')))
        assert alias.read_bytes()==out and a.read_bytes()==original
        alias.write_bytes(b'unrelated')
        assert legacy_script_aliases(home,copy,side,w,'BasicData',decoder=convert)==set()
        assert alias.read_bytes()==b'unrelated' and w['legacy_script_alias_unresolved']==1
        stamps=snapshot(home,['BasicData'],legacy_scripts=True)
        assert 'Data/EVtext2/002_extra.txt' in stamps
        b.write_bytes(original+b'\r\n')
        assert content_identity(home,'a'*64)!=new_id
        assert snapshot(home,['BasicData'],legacy_scripts=True)!=stamps
    pending=[('dialogue','Open the door.'),('dialogue','Please wait.')]
    targets={pending[0]:[target],pending[1]:[target]};docs={target:doc}
    order,by=evtext_queue(pending,targets,docs)
    assert order==pending and target in by and evtext_target(docs,target.name)==target
    assert scene_names(b'Data/EVtext2/002_extra.txt',{'002_extra.txt'})=={'002_extra.txt'}
    # Verify retained counts when a pretranslated database is deferred.
    common_file=copy/'Data/BasicData/CommonEvent.dat'
    res=Resource(common_file.read_bytes())
    pre,n,c=res.build(lambda r,t:'Abre la puerta.' if t=='Please open the door.' else t)
    common_file.write_bytes(pre)
    s=types.SimpleNamespace(done=threading.Event(),game_exited=threading.Event())
    ad=types.SimpleNamespace(slug='WOLF',wolf_running=True,dirty={common_file},docs={common_file:res},worker={'skipped':0,'prelaunch_applied':1},live={},wolf_deferred=set(),wolf_doc_misses={},wolf_doc_fit={},copy=copy,s=s,ready={common_file:(1,0)},wolf_disk_verified={common_file},bank=types.SimpleNamespace(lookup=lambda r,t:t))
    Adapter.flush(ad)
    assert ad.live['resource_replacements']==1 and ad.live['resource_choices']==0 and common_file in ad.wolf_deferred and common_file.read_bytes()==pre
    print('WOLF_V16_LEGACY_TXT_TWO_FOLDERS_ALIAS_SAFETY_AND_PERSISTENT_COUNTS_OK',flush=True)


def v17_indirect_and_storage_tests(d):
    import hashlib,types
    from unittest.mock import patch
    import wolf_text as wt
    from wolf_launch import active_page_queue
    from wolf_storage import copy_game_file,support_bundle,media_candidate
    name=b'NeutralRenderer';notice=b'NeutralNotice';sentinel=b'No output'
    sha=lambda b:hashlib.sha256(b).hexdigest()
    rows=[cmd(300,[name,b'Please open the door.',b'Alex'],[0,12320,1,0]),
          cmd(300,[notice,b'Welcome to town.'],[0,4113,1,0]),
          cmd(300,[notice,sentinel],[0,4113,1,0]),
          cmd(300,[b'WrongRenderer',b'Please open the door.',b'Alex'],[0,12320,1,0]),
          cmd(210,[b'',b'Please open the door.'],[500246,4116,1,2,3,4,5])]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90'
    assert not Resource(raw).slots
    with patch.object(wt,'MY_WRAPPER_NAMES',{sha(name)}),patch.object(wt,'MY_NOTICE_NAMES',{sha(notice):(4113,4)}),patch.object(wt,'MY_NOTICE_SENTINEL',sha(sentinel)):
        doc=Resource(raw,indirect_display_profile='my-v210')
        assert [t for _,_,_,t in doc.slots]==['Please open the door.','Welcome to town.']
        out,n,c=doc.build(lambda r,t:{'Please open the door.':'Abre la puerta.','Welcome to town.':'Bienvenido.'}.get(t,t))
        assert n==2 and c==0 and doc.same_structure(doc.reopen(out))
        assert name in out and b'Alex' in out and sentinel in out and b'WrongRenderer' in out
        assert b'Please open the door.' in out # unverified target remains
    cos=Resource(raw,indirect_display_profile='cos-en')
    assert len(cos.slots)==1 and cos.slots[0][3]=='Please open the door.'
    assert database_role('つぶやきデータ','内容')=='dialogue'
    assert database_role('メールデータ','差出人') is None
    assert database_role('実績リスト','詳細説明テキスト')=='dialogue'
    a,b,c,e=('dialogue','A'),('dialogue','B'),('dialogue','C'),('dialogue','alt')
    assert active_page_queue({a,b,c},{a,b},[[a],[b]],[[a],[b],[c]],[b],[c],[],[],[c,a,b,e])==[b,a,c,e]
    root=Path(d)/'v17-media';home=root/'source';copy=root/'copy';side=root/'side'
    for path in (home,copy): (path/'Data/Picture').mkdir(parents=True)
    side.mkdir()
    src=home/'Data/Picture/small.png';dst=copy/'Data/Picture/small.png'
    src.write_bytes(b'X'*131072);report={}
    copy_game_file(src,dst,Path('Data/Picture/small.png'),report)
    assert dst.read_bytes()==src.read_bytes() and not os.path.samefile(src,dst)
    dst.write_bytes(b'changed');assert src.read_bytes()==b'X'*131072
    assert not media_candidate(Path('Data/R18_BasicData_EN.wolf')) and media_candidate(Path('Data/BGM.wolf'))
    (home/'Data/Unknown.txt').write_text('Please open the door.',encoding='utf8')
    (copy/'Data/Unknown.txt').write_text('Abre la puerta.',encoding='utf8')
    (home/'Data/Save').mkdir();(home/'Data/Save/private.txt').write_text('not included')
    result=support_bundle(types.SimpleNamespace(home=home,copy=copy,docs={},wolf_locale_sources={}),side)
    assert result['diagnostic_audit_resources']==1
    with zipfile.ZipFile(side/'wolf-diagnostico.zip') as z:
        assert set(z.namelist())=={'audit-original/Data/Unknown.txt','audit-private/Data/Unknown.txt','manifest.json'}
    print('WOLF_V17_INDIRECT_DISPLAY_ACTIVE_PAGES_AND_LITE_MEDIA_OK',flush=True)

def v18_my_tests(d):
    import hashlib
    from unittest.mock import patch
    import wolf_text as wt
    from wolf_archive import prepare_map_alias_update,legacy_media_aliases
    root=Path(d)/'v18-my';home=root/'home';copy=root/'copy';side=root/'side'
    for path in (home,copy):
        (path/'Data/MapData').mkdir(parents=True)
        (path/'Data/Picture').mkdir()
    side.mkdir()
    name=b'NeutralConfirm';hint=b'NeutralHint'
    args=[0,16789539,10,0,1,0,0,1600031]
    rows=[cmd(300,[name,b'Are you sure?',b'Yes\nNo'],args),
          cmd(300,[hint,b'Welcome to town.'],[0,4112,0]),
          cmd(300,[b'Unverified',b'Are you sure?',b'Yes\nNo'],args)]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90'
    digest=lambda b:hashlib.sha256(b).hexdigest()
    with patch.object(wt,'MY_CONFIRM_NAME',digest(name)),patch.object(wt,'MY_HINT_NAME',digest(hint)):
        assert not Resource(raw).slots
        doc=Resource(raw,indirect_display_profile='my-v210')
        assert [(r,t) for _,_,r,t in doc.slots]==[('dialogue','Are you sure?'),('choice','Yes\nNo'),('dialogue','Welcome to town.')]
        values={'Are you sure?':'¿Confirmas?','Yes\nNo':'Sí\nNo','Welcome to town.':'Bienvenido.'}
        changed,n,c=doc.build(lambda r,t:values.get(t,t))
        assert n==3 and c==1 and doc.same_structure(doc.reopen(changed))
        assert b'Unverified' in changed and b'Yes\nNo' in changed
        bad,n,c=doc.build(lambda r,t:'Sí / No' if t=='Yes\nNo' else t)
        assert bad==raw and n==0 and doc.misses['choice_layout']==1
    with closing(WolfBank(root,side,'neutral-v18',collections.defaultdict(int))) as bank:
        bank.my_ui=True
        assert bank.lookup('choice','Yes\nNo',preserve_breaks=True)=='Sí\nNo'
        assert bank.lookup('choice','Easy')=='Fácil'
        assert bank.lookup('choice','Hard')=='Difícil'
        assert bank.lookup('choice','Normal')=='Normal'
    # Windows refuses to unlink an SQLite database with an open handle.
    fixture_db=side/'memoria-3-neutral-v18.sqlite'
    assert fixture_db.is_file();fixture_db.unlink();assert not fixture_db.exists()
    # The alias is private, owned and validated. Refuse collisions.
    original=home/'Data/MapData/map.mps';original.write_bytes(b'original')
    canonical=copy/'Data/MapData/map.mps';canonical.write_bytes(b'old')
    alias=copy/'Data/MapData/map-alias.mps';alias.write_bytes(b'old')
    receipt=side/'wolf-path-aliases-v1.json'
    receipt.write_text(json.dumps({'files':{alias.name:digest(b'old')},'sources':{alias.name:canonical.name},'acp':1252}))
    sync=prepare_map_alias_update(copy,side,canonical,b'new')
    canonical.write_bytes(b'new');assert sync() and alias.read_bytes()==b'new' and original.read_bytes()==b'original'
    assert json.loads(receipt.read_text())['files'][alias.name]==digest(b'new')
    assert not prepare_map_alias_update(copy,side,canonical,b'new')()
    alias.write_bytes(b'unowned')
    try:prepare_map_alias_update(copy,side,canonical,b'next')
    except PermissionError:pass
    else:raise AssertionError('Unowned alias accepted')
    assert alias.read_bytes()==b'unowned' and canonical.read_bytes()==b'new'
    # Internal hardlink deduplication never shares an inode with the original.
    src=home/'Data/Picture/画像.png';src.write_bytes(b'X'*8192)
    private=copy/'Data/Picture/画像.png';shutil.copyfile(src,private)
    alternate=copy/'Data/Picture/alias.png';shutil.copyfile(src,alternate)
    report={};convert=lambda b:'alias.png' if b==src.name.encode('cp932') else b.decode('ascii')
    legacy_media_aliases(home,copy,side,report,convert,private_links=True)
    assert not os.path.samefile(src,private)
    if report['legacy_asset_link_files']:
        assert os.path.samefile(private,alternate) and report['legacy_asset_link_bytes']==8192
        private.write_bytes(b'changed');assert alternate.read_bytes()==b'changed' and src.read_bytes()==b'X'*8192
    print('WOLF_V18_VERIFIED_UI_CHOICE_LAYOUT_PRIVATE_ALIAS_OK',flush=True)

def v19_queue_coverage_tests(d):
    import hashlib,types
    from unittest.mock import patch
    import wolf_text as wt
    from wolf_launch import retired_dialogue_alternative,prioritize_failed_assemblies
    name=b'NeutralBubble'
    rows=[cmd(300,[name,b'Welcome to town.'],[0,4113,1,0]),cmd(103,[b'This is an editor note.']),
          cmd(300,[b'Internal event identifier',b'Not a display value.'],[0,4113,1,0]),
          cmd(300,[name,b'Wrong parameter mode.'],[0,4113,0,0])]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90'
    with patch.object(wt,'MY_BUBBLE_NAME',hashlib.sha256(name).hexdigest()):
        assert not Resource(raw).slots
        doc=Resource(raw,indirect_display_profile='my-v210')
        assert len(doc.slots)==1 and doc.slots[0][3]=='Welcome to town.'
        assert doc.field_inventory['verified_internal_fields']==4
        out,n,c=doc.build(lambda role,t:'Bienvenido.' if t=='Welcome to town.' else t)
        assert n==1 and c==0 and doc.same_structure(doc.reopen(out))
        assert b'This is an editor note.' in out and b'Wrong parameter mode.' in out and b'Internal event identifier' in out
        a=doc.slots[0][0];assert doc.applied_offsets=={a}
    p=Path(d)/'neutral-map.mps';q=Path(d)/'other-map.mps'
    k=('dialogue','Alternative sentence.');primary=('dialogue','Primary sentence.')
    docs={p:doc,q:types.SimpleNamespace(applied_offsets=set())}
    uses={k:[(p,a,'dialogue')]}
    assert retired_dialogue_alternative(k,{primary},uses,{p},docs)
    assert not retired_dialogue_alternative(k,{primary,k},uses,{p},docs)
    assert not retired_dialogue_alternative(k,{primary},uses,set(),docs)
    assert not retired_dialogue_alternative(k,{primary},{k:[(p,a,'dialogue'),(q,100,'dialogue')]},{p,q},docs)
    assert not retired_dialogue_alternative(k,{primary},{k:[(p,a,'picture')]},{p},docs)
    queued=[('dialogue','Other.'),k]
    assert prioritize_failed_assemblies(queued,[primary],{primary:{k:None}},{},set())==[k,queued[0]]
    assert prioritize_failed_assemblies(queued,[primary],{primary:{k:None}},{k:'Otro.'},set()) is None
    # Bulk path exercises the same candidate validation and persistence
    # using a deterministic neutral test model, never commercial assets.
    class Codec:
        def encode(self,t,out_type=None):return [t]
        def decode(self,h):return h[0]
    class Model:
        def __init__(self):self.calls=[]
        def translate_batch(self,inputs,**kwargs):
            self.calls.append((len(inputs),kwargs['beam_size'],kwargs['max_batch_size']))
            return [types.SimpleNamespace(hypotheses=[['Cierra la puerta.']]*3) for _ in inputs]
    b=Path(d)/'v19-bank';b.mkdir()
    bank=WolfBank(b,b,'neutral-v19',collections.defaultdict(int));bank.bulk_profile=True
    model=Model();codec=Codec();bank.load=lambda lang:(model,codec,codec,[])
    # Validate independently with ordinary test sentences; dictionary and
    # acceptance rules are intact.
    batch=[('dialogue','Please close the '+x+'.') for x in ('door','window','gate','drawer','box','lid','cabinet')]
    bank.infer(batch)
    assert model.calls[0]==(7,3,16)
    assert bank.stats['bulk_batches']==1 and bank.stats['bulk_items']==7
    bank.close()
    print('WOLF_V19_QUEUE_RETIREMENT_REPAIR_AND_BULK_OK',flush=True)


def v20_ui_audit_tests(d):
    import wolf_text as wt
    # Every level has an independent presentation column; the ID, cost,
    # and flags retain their native bytes. Neutral, synthetic resource only.
    names=['スキル名','参照フラグ','┣ レベル1 説明文','必要ポイント','┣ レベル2 説明文','┣ レベル3 説明文','内部ID']
    project=u(1)+st('スキル'.encode())+u(len(names))+b''.join(st(x.encode()) for x in names)+u(1)+st(b'Row')+st(b'')+u(0)*5
    values=[b'Self-Care',b'FlagID',b'Restore energy.',b'2',b'Restore more energy.',b'Gain two energy points.',b'InternalSkillID']
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(len(names))+b''.join(u(2000+i) for i in range(len(names)))+u(1)+b''.join(st(x) for x in values)+b'\xc2'
    doc=Resource(raw,project)
    assert [r for _,_,r,_ in doc.slots]==['choice','dialogue','dialogue','dialogue']
    assert all(a in doc.slots.priority for a,_,_,_ in doc.slots)
    changes={'Self-Care':'Autocuidado','Restore energy.':'Recupera energía.',
             'Restore more energy.':'Recupera más energía.','Gain two energy points.':'Gana dos puntos de energía.'}
    data,n,c=doc.build(lambda role,t:changes.get(t,t))
    assert n==4 and c==1 and doc.same_structure(doc.reopen(data))
    assert all(x in data for x in (b'FlagID',b'InternalSkillID',st(b'2')))
    assert wt.audit_candidate_kind('Skill Point')=='short'
    assert wt.audit_candidate_kind(r'\f[20]Skill Point')=='formatted'
    assert wt.audit_candidate_kind(r'\s[23]') is None
    assert wt.audit_candidate_kind(r'Picture\Save.png') is None
    assert wt.audit_candidate_kind('This is visible prose.')=='prose'
    assert wt.database_role('Unrelated','┣ レベル1 説明文') is None
    root=Path(d)/'v20-bank';root.mkdir()
    with closing(WolfBank(root,root,'neutral-v20',collections.defaultdict(int))) as bank:
        bank.my_ui=True
        bank.names.update(('self-care','skill point'))
        assert bank.lookup('choice','Self-Care')=='Autocuidado'
        assert bank.lookup('choice','Skill Point')=='Puntos hab.'
    print('WOLF_V20_SKILL_UI_TYPED_COLUMNS_AND_HIDDEN_AUDIT_OK',flush=True)


def v21_structural_audit_tests(d):
    import wolf_text as wt
    from wolf_inventory import metadata_inventory,header_hint
    from unittest.mock import patch
    root=Path(d)/'neutral-v21';root.mkdir()
    # Prefix-only probe: no unknown resource content is read beyond 64 bytes.
    files={'Data/BasicData/config.dat':b'\0W\0\0OL\0FM\0\x16'+b'x'*1000,
           'Data/MapData/map.mps':b'\0'*10+b'WOLFM\0'+b'x'*200,
           'Data/MapData/nested/unused.mps':bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0',
           'Data/BasicData/unknown.dat':b'\0W\0\0OLUFM\0\xc2'+b'x'*100,
           'Data/Extra/notes.txt':b'\xef\xbb\xbfneutral',
           'Data/Picture/shape.png':b'not an image fixture',
           'Data/Extra/custom.ini':b'neutral',
           'Save/old.txt':b'untouched'}
    for name,data in files.items():
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    selected={'Data/MapData/map.mps'}
    with patch.object(Path,'read_bytes',side_effect=AssertionError('whole file read')):
        report=metadata_inventory(root,selected,probe_unselected=True,audit_maps=True)
    assert report['selected_files']==1 and report['not_selected_files']==4
    assert report['unselected_header_hints']=={'wolf_fm_unknown_variant':1,'wolf_db_family_missing_schema':1,'utf8_bom':1,'wolf_map_family':1}
    assert report['map_audit_totals']['maps']==1 and report['map_audit_totals']['metadata_fields']==1
    assert report['map_audit_totals']['presentation_slots']==0
    assert any(x.get('map_audit_state')=='parsed_audit_only' and x.get('location')=='nested_map_folder' for x in report['unselected_header_records'])
    assert report['media_extensions']=={'.png':1} and report['ancillary_extensions']=={'.ini':1}
    assert all(len(v['path_id'])==16 for v in report['unselected_header_records'])
    assert 'config.dat' not in json.dumps(report) and 'neutral' not in json.dumps(report)
    capped=metadata_inventory(root,selected,probe_unselected=True,max_headers=1)
    assert capped['header_probe_limited'] and len(capped['unselected_header_records'])==1
    assert header_hint(b'DX\x08\0'+bytes(64),'.data')=='dx8_family'
    assert wt.database_role('Skill Tree','Level 2 Description')=='dialogue'
    assert wt.database_role('Skill Tree','Flag ID') is None
    assert wt.database_role('Menu Labels','Button Text')=='choice'
    assert wt.database_role('Other','Button Text') is None
    rows=[cmd(101,[br'\udb[3:77:2] \cdb[4:1:\v[10]]']),
          cmd(103,[b'Editor note.'])]
    event=b'\x8e'+u(0)+bytes(11)+st(b'Neutral Event')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(1)+event+b'\x90'
    doc=Resource(raw)
    assert doc.metadata_fields['common_event_name']==1 and doc.metadata_fields['nonempty']==1
    assert doc.metadata_fields['empty']==102
    assert doc.reference_routes=={'udb:3:2':1,'cdb:dynamic':1},doc.reference_routes
    assert doc.field_inventory['parsed_string_fields']==2
    assert doc.build(lambda role,text:text)[0]==raw
    bank=WolfBank(root,root,'neutral-v21',collections.Counter())
    assert bank.lookup('dialogue','Same as usual')=='Como siempre'
    assert bank.lookup('dialogue','Messages have been hidden.\nPress the confirm button to show them again.')=='Los mensajes están ocultos.\nPulsa confirmar para mostrarlos.'
    assert bank.lookup('choice',r'\f[20]Skill Points:')==r'\f[20]Puntos hab.:'
    bank.close()
    print('WOLF_V21_PREFIX_INVENTORY_METADATA_REFERENCE_AND_NEUTRAL_UI_OK',flush=True)


def v211_map_registry_tests(d):
    import wolf_text as wt
    from wolf_inventory import summarize_map_registry
    fields=['マップファイル名','内部ID']
    project=u(1)+st('マップ設定'.encode())+u(2)+b''.join(st(x.encode()) for x in fields)+u(0)+st(b'')+u(0)*5
    rows=[b'Area/Neutral.mps',b'MapData/Main.mps',b'Area/Neutral.mps',b'../outside.mps',b'']
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(len(rows))+b''.join(st(v)+st(b'Internal') for v in rows)+b'\xc2'
    doc=Resource(raw,project)
    assert not doc.slots
    assert doc.map_registry_counts=={'schema_verified':1,'rows':5,'valid_rows':3,'unrecognized_rows':1,'empty':1}
    a=wt.registered_map_id('Data/MapData/Area\\Neutral.mps');b=wt.registered_map_id('Main.mps')
    assert doc.map_registry_ids=={a,b};assert wt.registered_map_id('../outside.mps') is None
    assert wt.registered_map_id('C:\\Other\\map.mps') is None
    unregistered=wt.registered_map_id('Backup.mps')
    info=summarize_map_registry(doc.map_registry_counts,doc.map_registry_ids,{b,unregistered},
          {'unselected_header_records':[{'map_id':a,'map_audit_state':'parsed_audit_only'}]})
    assert info['registered_unique']==2 and info['registered_parsed']==1 and info['registered_not_parsed']==1
    assert info['parsed_unregistered']==1 and info['audit_only_registered']==1 and not info['runtime_verified']
    assert 'Neutral.mps' not in json.dumps(info)
    assert doc.build(lambda role,text:text)[0]==raw
    print('WOLF_V211_TYPED_MAP_REGISTRY_NO_WRITE_OK',flush=True)

def v22_ui_queue_tests(d):
    from wolf_bank import wolf_plain,price_display_tokens
    from wolf_text import database_ui_priority
    from wolf_launch import active_page_queue,event_page_queue
    folder=Path(d)/'neutral-ui-queue';folder.mkdir()
    bank=WolfBank(folder,folder,'ui-queue-neutral',collections.Counter())
    source=r'The shop price is \10,000 and the discount is 1/2.'
    translated=r'El precio de la tienda es \10,000 y el descuento es 1/2.'
    assert wolf_plain(source) and wolf_plain(translated)
    assert bank.acceptable(source,translated)
    for broken in (translated.replace('1/2','1/3'),translated.replace('1/2','12'),
                   translated.replace('\\10,000','10,000'),translated.replace('1/2','1-2')):
        assert not bank.acceptable(source,broken),broken
    assert price_display_tokens(source)==('\\10,000','1/2')
    assert wolf_plain('The original price is reduced by 25%.')
    assert wolf_plain('The minimum is 1/4 of the original price.')
    for code in (r'Price Data/1/2/Guide.dat',r'Price C:\Data\Guide.dat',
                 r'Price \v[15]',r'Price %s',r'Price 1/2/3','price_id = 1/2'):
        assert not wolf_plain(code),code
    keys=bank.segments('dialogue',source)
    assert keys and ('dialogue',source) in keys
    bank.known['dialogue',source]=translated
    assert bank.lookup('dialogue',source)==translated
    guide='Town travel information.\n○ Library\nRead books here.\n○ Station\nBuy train tickets here.'
    manual='A manual explaining the basics of the game.\nRead it from the menu.'
    assert database_ui_priority('メールデータ','本文',guide,'dialogue')=='help'
    assert database_ui_priority('アイテム','説明文[2行まで可]',manual,'dialogue')=='help'
    assert database_ui_priority('スキル','┣ レベル3 説明文',source,'dialogue')=='price'
    assert database_ui_priority('メールデータ','差出人',guide,'dialogue') is None
    assert database_ui_priority('メールデータ','本文','A person wrote a personal letter.','dialogue') is None
    assert database_ui_priority('menu labels','button text','Open map','choice')=='labels'
    opener=('dialogue','Opening');ui=('dialogue','Help');normal=('dialogue','Page');repair=('dialogue','Repair')
    secondary=('dialogue','Other locale')
    ordered=[normal,secondary,repair,ui,opener]
    primary=set(ordered);active=primary-{secondary}
    result=active_page_queue(primary,active,[[normal]],[[secondary]],[opener],[],[repair],[],ordered,[ui,secondary])
    assert result==[opener,ui,repair,normal,secondary],result
    assert event_page_queue(primary,[[normal]],[opener],[repair],[],ordered)[:3]==[opener,repair,normal]
    bank.db.close()
    print('WOLF_V22_NEUTRAL_PRICE_AND_REFERENCE_QUEUE_OK',flush=True)

def v22_neutral_nested_resource_tests(d):
    """Neutral fixture: two common events, nested command indentation,
    a typed guide and a numeric description. Not a native game execution."""
    folder=Path(d)/'neutral-nested-resource';folder.mkdir()
    bank=WolfBank(folder,folder,'neutral-nested-resource',collections.Counter())
    def at_depth(op,fields,args=(),depth=0):
        data=bytearray(cmd(op,fields,args))
        data[1+4*(1+len(args))]=depth
        return bytes(data)
    def event(index,rows):
        return (b'\x8e'+u(index)+bytes(11)+st(('NeutralEvent'+str(index)).encode())+
            u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+
            b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91')
    # Native visible commands nested at different indentation; identifier,
    # common call target, numeric operands and file-picture stay exact.
    first=[
        at_depth(101,[b'Welcome to the library.']),
        at_depth(102,[b'Continue',b'Back'],[19],1),
        at_depth(122,[b'InternalBranchIdentifier'],[3000000,0],2),
        at_depth(210,[],[500001,0],2),
        at_depth(150,[b'Picture/Library.png'],[48,0,0,1,1,1,255,0,0,100,0],2),
        at_depth(101,[br'\c[2]Please open the book.'],depth=3)
    ]
    second=[
        at_depth(101,[b'The reading room is open.'],depth=1),
        at_depth(101,[b'Please return the book.'],depth=2)
    ]
    raw=b'\0W\0\0OLUFC\0\x90'+u(2)+event(0,first)+event(1,second)+b'\x90'
    translations={
        'Welcome to the library.':'Bienvenido a la biblioteca.',
        'Please open the book.':'Abre el libro, por favor.',
        'The reading room is open.':'La sala de lectura esta abierta.',
        'Please return the book.':'Devuelve el libro, por favor.',
    }
    for src,dst in translations.items():
        assert bank.acceptable(src,dst),(src,dst)
        bank.known['dialogue',src]=dst
    d0=Resource(raw)
    assert d0.counts['events']==2 and d0.slots.calls=={0:{1}}
    assert len(d0.slots)==6 and {d0.slots.events[a] for a,_,_,_ in d0.slots}=={0,1}
    # The source is untouched. Every visible command is indexed, and all
    # localized bytes reopen with the original command structure.
    out,n,c=d0.build(bank.lookup)
    d1=d0.reopen(out)
    assert n==6 and c==2,(n,c,d0.counts)
    assert d0.same_structure(d1)
    assert d1.slots.calls=={0:{1}} and d1.counts['commands']==len(first)+len(second)
    assert b'InternalBranchIdentifier' in out and b'Picture/Library.png' in out
    assert b'NeutralEvent0' in out and b'NeutralEvent1' in out
    assert [ESCAPE.findall(t) for _,_,_,t in d0.slots]==[ESCAPE.findall(t) for _,_,_,t in d1.slots]
    assert b'Welcome to the library.' in raw and b'Welcome to the library.' not in out
    # A separate typed database contains a description and a logic string.
    # This exercises the actual static writer and reopens the resource.
    table='menu labels';fields=['help text','internal id']
    project=u(1)+st(table.encode())+u(2)+b''.join(st(f.encode()) for f in fields)+u(0)+st(b'')+u(0)*5
    src='The shop price is 1/2 of the original price.'
    dst='El precio de la tienda es 1/2 del precio original.'
    assert bank.acceptable(src,dst)
    bank.known['dialogue',src]=dst
    rawdb=(b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+
           st(src.encode())+st(b'InternalShopIdentifier')+b'\xc2')
    db=Resource(rawdb,project)
    assert len(db.slots)==1 and db.slots.ui_priority[db.slots[0][0]]=='help'
    dbout,applied,choices=db.build(bank.lookup)
    assert applied==1 and choices==0 and db.same_structure(db.reopen(dbout))
    assert b'1/2' in dbout and b'InternalShopIdentifier' in dbout and src.encode() not in dbout
    bank.db.close()
    print('WOLF_V22_NEUTRAL_NESTED_EVENTS_CALLS_AND_STATIC_READBACK_OK',flush=True)

def v23_neutral_menu_and_json_inventory(d):
    """Only ordinary menu labels and read-only JSON metadata, no game assets."""
    from wolf_inventory import metadata_inventory,header_hint,audit_unselected_json
    root=Path(d)/'neutral-menu-audit';root.mkdir()
    bank=WolfBank(root,root,'neutral-v23',collections.Counter())
    expected={'Items':'Objetos','Techniques':'Técnicas','Status':'Estado','Equipment':'Equipo',
              'Config':'Ajustes','Return to Office':'Volver a oficina','Title':'Título',
              'Objectives':'Objetivos'}
    for source,dst in expected.items():
        assert bank.lookup('choice',source)==dst,(source,bank.lookup('choice',source))
    assert bank.lookup('choice',r'\f[20]Status')==r'\f[20]Estado'
    bank.names.add('alex')
    assert bank.lookup('choice','Alex')=='Alex'
    # Verified menu columns only: internal identifier "Status" must remain.
    fields=['button text','internal id']
    project=u(1)+st(b'Menu Labels')+u(2)+b''.join(st(x.encode()) for x in fields)+u(0)+st(b'')+u(0)*5
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'Status')+st(b'Status')+b'\xc2'
    doc=Resource(raw,project)
    out,n,c=doc.build(bank.lookup)
    assert n==c==1 and out.count(st(b'Status'))==1 and doc.same_structure(doc.reopen(out))
    bank.db.close()
    folder=root/'Data'/'Other';folder.mkdir(parents=True)
    # Exercise inventory beyond the old 128-prefix limit. The JSON audit has
    # no translation lookup, no values in reports, and no write path.
    payload=json.dumps({'NeutralPrivateKey':'Do not expose this text','numbers':[0,1,2],'flag':True}).encode()
    for i in range(377):(folder/('%04d.json'%i)).write_bytes(payload)
    bad=folder/'other.json';bad.write_bytes(b'{"duplicate":1,"duplicate":2}')
    skipped=folder/'big.json';skipped.write_bytes(b' '*((128<<10)+1))
    report=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_seconds=15)
    counts=report['json_audit_totals']
    assert report['not_selected_extensions']['.json']==379
    assert counts['files']==377 and counts['string_values']==377 and counts['shape_object']==377
    assert counts['probed_bytes']>=377*len(payload) and not report['header_probe_limited']
    assert report['json_audit_failures']==1 and report['json_audit_limited']
    dump=json.dumps(report)
    assert 'NeutralPrivateKey' not in dump and 'Do not expose this text' not in dump and 'other.json' not in dump
    assert (folder/'0000.json').read_bytes()==payload
    assert header_hint(b'  [1,2,3]', '.json')=='json_array_prefix'
    assert header_hint(b'  {"x":1}', '.json')=='json_object_prefix'
    limited=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_headers=2,max_seconds=15)
    assert limited['header_probe_limited'] and limited['json_audit_limited']
    limited=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_json_bytes=1,max_seconds=15)
    assert limited['json_audit_limited'] and not limited['json_audit_totals'].get('files')
    print('WOLF_V23_NEUTRAL_MENU_AND_READONLY_JSON_COVERAGE_OK',flush=True)

def v24_worker_report_budget_tests(d):
    from wolf_inventory import metadata_inventory,compact_worker_report,WORKER_STATUS_BUDGET
    root=Path(d)/'neutral-v24-status';root.mkdir()
    for i in range(388):(root/('%04d.json'%i)).write_text('{"label":"Open map","id":1}',encoding='utf8')
    inventory=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_seconds=15)
    status=dict(schema='ia-wolf-worker-v3',revision='nativo-v4.37',motor=18,game_sha='neutral',
                profile='WOLF',started_unix=123,build_revision='V24-WOLF-StatusRecovery',
                pending=1000,state='prefetch',coverage_status='incomplete_or_unclassified',
                coverage_report='wolf-coverage-v1.json',metadata_inventory=inventory)
    serialize=lambda value:json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    preserved=serialize(status)
    assert len(preserved)>65536
    compact=compact_worker_report(status)
    assert len(serialize(compact))<WORKER_STATUS_BUDGET
    assert compact['pending']==1000 and compact['motor']==18 and compact['game_sha']=='neutral'
    meta=compact['metadata_inventory']
    assert meta['json_audit_totals']['files']==388 and meta['unselected_header_record_count']==388
    assert meta['unselected_header_records_omitted']==380 and len(meta['unselected_header_records'])==8
    assert meta['detail_report']=='wolf-coverage-v1.json'
    assert len(status['metadata_inventory']['unselected_header_records'])==388 and serialize(status)==preserved
    bigger=dict(status,unrelated_long_nested={'long':['x'*1024]*128},last_error='NEUTRAL_ERROR',
                diagnostic_bundle_file='wolf-diagnostico.zip')
    compact=compact_worker_report(bigger)
    assert len(serialize(compact))<=WORKER_STATUS_BUDGET and compact['worker_status_trimmed']
    assert compact['last_error']=='NEUTRAL_ERROR' and compact['pending']==1000
    assert compact['coverage_report']=='wolf-coverage-v1.json' and compact['diagnostic_bundle_file']=='wolf-diagnostico.zip'
    assert 'unrelated_long_nested' not in compact
    print('WOLF_V24_COMPACT_WORKER_REPORT_AND_FULL_AUDIT_PRESERVED_OK',flush=True)

def v25_resource_scope_and_budget_tests(d):
    from wolf_inventory import metadata_inventory,summarize_resource_kinds,compact_worker_report
    root=Path(d)/'neutral-v25-audit';root.mkdir()
    # Synthetic fixture matching a substantial file count, not a game.
    payload=json.dumps({'label':'Map information','padding':'x'*19000}).encode()
    for i in range(377):(root/('%04d.json'%i)).write_bytes(payload)
    old=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_seconds=15,max_json_bytes=4<<20)
    assert old['json_audit_totals']['files']<377 and old['json_audit_bounds']['total_bytes']>0
    assert old['json_audit_totals']['files']+old['json_audit_bounds']['total_bytes']==377
    new=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_seconds=15)
    assert new['json_audit_totals']['files']==377 and not new['json_audit_limited']
    assert new['json_audit_bounds']=={} and new['json_audit_totals']['probed_bytes']==len(payload)*377
    assert (root/'0000.json').read_bytes()==payload
    limited=metadata_inventory(root,set(),probe_unselected=True,audit_json=True,max_headers=5,max_seconds=15)
    assert limited['json_audit_bounds']['not_probed']==372 and limited['json_audit_limited']
    resources=[{'kind':'catalog','slots':5,'applied':2,'choices':0,'lookup_reasons':{'pending':3},'disk_verified':True},
               {'kind':'catalog','slots':8,'applied':3,'choices':0,'lookup_reasons':{'pending':5}},
               {'kind':'map','slots':1,'applied':1,'choices':1,'lookup_reasons':{},'disk_verified':True},
               {'kind':'database','slots':0,'applied':0,'choices':0,'audit_only':True}]
    groups=summarize_resource_kinds(resources)
    assert groups['catalog']['resources']==2 and groups['catalog']['slots']==13
    assert groups['catalog']['applied']==5 and groups['catalog']['lookup_pending']==8
    assert groups['database']['audit_only']==1 and groups['map']['disk_verified']==1
    compact=compact_worker_report({'motor':18,'pending':8,'coverage_by_kind':groups,'metadata_inventory':new})
    assert compact['coverage_by_kind']==groups and len(json.dumps(compact).encode())<65536
    print('WOLF_V25_READONLY_JSON_BUDGET_AND_RESOURCE_SCOPE_TOTALS_OK',flush=True)

def v26_plain_drawn_menu_tests(d):
    from wolf_text import plain_menu_rows,drawn_label_rows,width
    # Independently drawn neutral labels; preserve unknown title, whitespace,
    # CRLF/LF, order, command bytes, and original geometry.
    source='Save\r\n Equipment \nGuild\nConfig\r\nItems\nTitle\nReturn to Office'
    rows=plain_menu_rows(source)
    assert len(rows)==7 and rows[2]==('Guild','','','\n')
    assert ''.join(a+b+c+e for a,b,c,e in rows)==source
    assert not plain_menu_rows('Open the door.\nWait here.\nReturn later.\nSave')
    assert not plain_menu_rows('Save\nLoad\nConfig\nGuild\nMarket')
    assert not plain_menu_rows('Save\nLoad\nConfig\nSave')
    assert not plain_menu_rows('Save\nLoad\nConfig\nItems\n\\v[1]')
    assert not plain_menu_rows('Save\nLoad\nConfig\nItems\nPath/abc')
    assert plain_menu_rows(source+'\n') and not plain_menu_rows(source+'\n\n')
    with closing(WolfBank(d,d,'neutral-v26',collections.defaultdict(int))) as bank:
        keys=list(dict.fromkeys(k for _,label,_,_ in drawn_label_rows(source) if label for k in bank.segments('choice',label)))
        assert all(role=='choice' for role,_ in keys) and ('choice','Guild') not in keys and len(keys)==6
        rows=[cmd(150,[source.encode()],[32,0,0,1,1,1,255,0,0,100,0]),
              cmd(150,[source.encode()],[48,0,0,1,1,1,255,0,0,100,0]),
              cmd(122,[source.encode()],[1,0,0])]
        e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
        r=Resource(b'\0W\0\0OLUFC\0\x90'+u(1)+e+b'\x90')
        assert len(r.slots)==1 and r.slots[0][2]=='picture'
        localized,n,c=r.build(bank.lookup)
        target=r.reopen(localized)
        assert n==1 and c==0 and r.same_structure(target)
        assert target.slots[0][3]=='Guardar\r\n Equipo \nGuild\nAjustes\r\nObjetos\nTítulo\nVolver a oficina'
        assert width(target.slots[0][3])<=r.slots.limits[r.slots[0][0]]
        assert r.status_rows_applied==6 and r.status_rows_pending==0
        # Non-rendered same literal fields must remain unchanged.
        assert localized.count(source.encode())==2
    print('WOLF_V26_PICTURE_MENU_ROWS_OK',flush=True)

def v27_neutral_interface_catalog_audit_tests(d):
    from wolf_inventory import summarize_catalog_families,compact_worker_report
    from wolf_bank import WolfBank
    with closing(WolfBank(d,d,'neutral-v27',collections.defaultdict(int))) as bank:
        expected={'Use the arrow keys to move.':'Usa las flechas para moverte.',
                  'Select an item from the list.':'Selecciona un objeto de la lista.',
                  'Your progress has been saved.':'Se ha guardado tu progreso.'}
        for src,dst in expected.items():
            assert bank.lookup('dialogue',src)==dst
        assert bank.lookup('choice','Map')=='Mapa' and bank.lookup('choice','Help')=='Ayuda'
        # Never change a command; synthetic catalog, no game content or model.
        raw=b'/wait\r\nUse the arrow keys to move.\r\n/wait\r\nSelect an item from the list.\r\n'
        doc=ExternalCatalog(raw,'legacy_evtext')
        out,n,c=doc.build(bank.lookup)
        assert n==2 and doc.same_structure(doc.reopen(out)) and out.count(b'/wait\r\n')==2
        assert b'Usa las flechas para moverte.' in out and b'Selecciona un objeto de la lista.' in out
        rows=[dict(kind='catalog',catalog_family='evtext',slots=10,applied=4,disk_verified=True,lookup_reasons={'pending':5,'rejected':1},unmodified={'incomplete_page':2}),
              dict(kind='catalog',catalog_family='evtext',slots=3,applied=0,disk_verified=True),
              dict(kind='catalog',catalog_family='evtext2',slots=8,applied=8,disk_verified=True),
              dict(kind='catalog',catalog_family='evtext2',slots=9,applied=0,disk_verified=False),
              dict(kind='catalog',catalog_family='private arbitrary name',slots=3,applied=0,disk_verified=False),
              dict(kind='map',slots=99,applied=99)]
        a=summarize_catalog_families(rows)
        assert a['evtext']['files']==2 and a['evtext']['applied']==4 and a['evtext']['zero_applied_files']==1
        assert a['evtext']['lookup_pending']==5 and a['evtext']['lookup_rejected']==1 and a['evtext']['unmodified_incomplete_page']==2
        assert a['evtext2']['all_slots_changed_files']==1 and a['evtext2']['unverified_files']==1 and a['evtext2']['zero_applied_files']==0
        assert a['other']['files']==1 and 'private arbitrary name' not in json.dumps(a)
        assert compact_worker_report({'motor':18,'coverage_by_catalog_family':a})['coverage_by_catalog_family']==a
    print('WOLF_V27_NEUTRAL_INTERFACE_CATALOG_AUDIT_OK',flush=True)

def v28_neutral_short_notice_tests(d):
    from wolf_bank import WolfBank
    # Exact ordinary phrases, including punctuation and case. Retain control
    # and physical page delimiters; never assemble an incomplete mixed page.
    with closing(WolfBank(d,d,'neutral-v28',collections.defaultdict(int))) as bank:
        expected={'Okay!':'¡De acuerdo!','OF COURSE!':'¡POR SUPUESTO!',
                  'Thank you very much.':'Muchas gracias.','Excuse me...':'Disculpa...',
                  'See you tomorrow!':'¡Hasta mañana!','Good luck…':'Buena suerte…'}
        for src,dst in expected.items():
            assert bank.lookup('dialogue',src)==dst,(src,bank.last_lookup_reason)
            assert bank.segments('dialogue',src) and bank.prior('dialogue',src)==dst
        for source in ('Hmm...','Ah...','Ah...!!','Alice'):
            assert bank.lookup('dialogue',source)==source
        raw=b'/wait\r\nOkay!\r\n/wait\r\nOf course!\r\n/wait\r\nThank you very much.\r\n/wait\r\nUnknown ordinary test phrase.\r\n'
        doc=ExternalCatalog(raw,'legacy_evtext');out,n,_=doc.build(bank.lookup)
        assert n==3 and doc.same_structure(doc.reopen(out))
        assert b'De acuerdo!\r\n' in out and b'Por supuesto!\r\n' in out and b'Muchas gracias.\r\n' in out
        assert b'Unknown ordinary test phrase.\r\n' in out and out.count(b'/wait\r\n')==4
        # A valid cached version wins over the neutral fallback.
        bank.known['dialogue','Okay!']='¡Está bien!'
        assert bank.lookup('dialogue','Okay!')=='¡Está bien!'
        # Unresolved adjacent line retains the whole original page.
        raw=b'/wait\r\nOkay!\r\nUnknown ordinary test phrase.\r\n'
        doc=ExternalCatalog(raw,'legacy_evtext')
        class Lookup:
            def __call__(self,role,text):return bank.lookup(role,text)
            def needs_translation(self,role,text):return bank.needs_translation(role,text)
        out,n,_=doc.build(Lookup());assert n==0 and out==raw
    print('WOLF_V28_NEUTRAL_SHORT_NOTICES_PUNCTUATION_AND_PAGE_GUARD_OK',flush=True)

def v29_neutral_question_punctuation_tests(d):
    # Exact standalone ordinary confirmations and apologies, including the
    # native punctuation. Existing memory, unrecognized text, commands,
    # names and all-or-nothing page guards retain their existing behavior.
    bank=WolfBank(d,d,'neutral-v29-confirmation',collections.defaultdict(int))
    expected={'Okay?':'¿De acuerdo?', 'OKAY?!':'¿¡DE ACUERDO?!',
              'Okay!!?':'¡¿De acuerdo!!?', 'Okay...?':'¿De acuerdo...?',
              'Okay...!':'¡De acuerdo...!', 'All right?':'¿De acuerdo?',
              'Got it?':'¿Entendido?', 'Sorry.':'Lo siento.'}
    for src,dst in expected.items():
        assert bank.lookup('dialogue',src)==dst,(src,bank.last_lookup_reason)
    assert bank.lookup('dialogue','Alice?')=='Alice?'
    assert bank.lookup('dialogue','Unknown question?')=='Unknown question?'
    assert bank.lookup('dialogue','Hmm...?')=='Hmm...?'
    assert bank.lookup('dialogue',r'\c[1]Okay?')==r'\c[1]¿De acuerdo?'
    raw=b'/wait\r\nOkay?\r\n/wait\r\nSorry.\r\n'
    doc=ExternalCatalog(raw,'legacy_evtext')
    output,n,_=doc.build(bank.lookup)
    assert n==2 and doc.same_structure(doc.reopen(output))
    assert output.count(b'/wait\r\n')==2
    class Lookup:
        def __call__(self,role,text):return bank.lookup(role,text)
        def needs_translation(self,role,text):return bank.needs_translation(role,text)
    raw=b'/wait\r\nOkay?\r\nUnknown ordinary test question?\r\n'
    doc=ExternalCatalog(raw,'legacy_evtext')
    assert doc.build(Lookup())==(raw,0,0)
    bank.known['dialogue','Okay?']='¿Está bien?'
    assert bank.lookup('dialogue','Okay?')=='¿Está bien?'
    bank.close()
    print('WOLF_V29_NEUTRAL_CONFIRMATION_PUNCTUATION_AND_GUARDS_OK',flush=True)

def v30_queue_preparation_tests(d):
    from unittest.mock import patch
    from wolf_export_runtime import WolfExportAdapter
    from wolf_launch import requested_queue_pass
    import hashlib,types,time,threading
    root=Path(d).resolve()/'queue-v30';home=root/'original';side=root/'private'
    for directory in ('BasicData','MapData','EVtext','EVtext2'):
        (home/'Data'/directory).mkdir(parents=True)
    side.mkdir()
    assert not requested_queue_pass(side,lambda:0)
    assert requested_queue_pass(side,lambda:-32768)
    cfg=side/'wolf-preparation.txt'
    for name in ('full','30s','fast','cached'):
        cfg.write_text(name,'ascii')
        assert not requested_queue_pass(side,lambda:1)
    cfg.write_bytes(b'complete\r\n')
    assert requested_queue_pass(side,lambda:0)
    cfg.unlink()
    game=home/'Game.exe';game.write_bytes(b'neutral v30 fixture, never executed')
    sha=hashlib.sha256(game.read_bytes()).hexdigest()
    core=common(143)
    (home/'Data/BasicData/CommonEvent.dat').write_bytes(core)
    (home/'Data/MapData/Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(85)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
    paths=[]
    for i in range(12):
        path=home/'Data'/('EVtext' if i<8 else 'EVtext2')/(f'{i:02d}_開始_01.txt' if not i else f'{i:02d}_test.txt')
        paths.append(path)
        path.write_bytes(b''.join((f'/wait\r\nJordan:\r\nOpen the window in room {i*24+j}.\r\n\r\n').encode() for j in range(24)))
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    calls=[]
    def make():
        session=types.SimpleNamespace(slug='WOLF',worker={},live={},session={},opus=collections.defaultdict(int),
                        common={'revision':'neutral'},done=threading.Event(),preparation_early=threading.Event())
        session.persist=lambda *args:None
        def fail(phase,e):raise e
        session.error=fail
        return WolfExportAdapter(session,game,side,sha,side/'exchange')
    class Codec:
        def encode(self,s,out_type=None):return [s]
        def decode(self,h):return h[0]
    class Model:
        def translate_batch(self,inputs,**kw):
            if kw['beam_size']!=6:calls.append([row[0] for row in inputs])
            def translate(v):
                if v.startswith('Open the window in room '):return v.replace('Open the window in room ','Abre la ventana del cuarto ')
                return 'Abre la puerta.'
            return [types.SimpleNamespace(hypotheses=[[translate(row[0])]]) for row in inputs]
    model=Model();codec=Codec()
    def decode(b):return b.decode('cp1252',errors='replace')
    with patch('wolf_catalog.LEGACY_EVTEXT_CORE',hashlib.sha256(core).hexdigest()),patch('wolf_archive.ansi_codec',return_value=(1252,decode)),patch.object(WolfBank,'load',lambda self,lang:(model,codec,codec,[])),patch('adaptadores.preparation_budget',return_value=0.0):
        # Ordinary zero-budget install stays bounded. Explicit mode works
        # regardless of that budget. Test interruption after one real batch.
        ad=make();ad.prepare();ad.work(warm=True)
        from wolf_fast_start import save_ready
        assert not calls and ad.worker['pending']>=288 and save_ready(ad)
        early=make();early.prepare_fast(time.monotonic()+15)
        def interrupt(*args):
            if calls:early.s.preparation_early.set()
        early.s.persist=interrupt
        early.prepare_all_indexed()
        assert len(calls)==1 and len(calls[0])==16 and early.worker['offline_phase']=='paused',(list(map(len,calls)),early.worker['offline_phase'],early.worker.get('offline_initial'),early.worker.get('evtext_files'))
        assert 0<early.worker['offline_remaining']<early.worker['offline_initial']
        old=set(calls[0]);calls.clear()
        final=make();final.prepare_fast(time.monotonic()+15);final.prepare_all_indexed()
        assert final.worker['offline_remaining']==0 and final.worker['offline_phase']=='processed'
        assert final.worker['evtext_applied']==288 and final.worker['evtext_pending_keys']==0
        assert final.worker['offline_translated']>=272
        final.prepare_fast(time.monotonic()+15)
        assert final.worker['prelaunch_applied']==final.worker['offline_applied']
        with patch('adaptadores.Adapter.work') as background:
            final.work()
            assert background.called and final.s.opus['translated']==0 and final.s.opus['cached']==0
        assert not old.intersection(v for group in calls for v in group)
        assert not final.worker['presentation_verified']
        for i,path in enumerate(paths):
            target=final.copy/path.relative_to(home);data=target.read_bytes()
            doc=ExternalCatalog(originals[path],'legacy_evtext')
            assert doc.same_structure(doc.reopen(data)) and data.count(b'Abre la ventana del cuarto ')==24
            assert data.count(b'Jordan:\r\n')==24 and data.count(b'/wait\r\n')==24
            if not i:assert target.with_name(decode(path.name.encode('cp932'))).read_bytes()==data
        assert final.worker['legacy_script_aliases']==1
        assert all(path.read_bytes()==raw for path,raw in originals.items())
        reload=make();reload.prepare_fast(time.monotonic()+15)
        assert reload.worker['prelaunch_applied']==final.worker['offline_applied']
        reload.wolf_running=True
        try:reload.prepare_all_indexed()
        except ValueError:pass
        else:raise AssertionError('offline pass accepted a running game')
    print('WOLF_V30_QUEUE_FULL_EARLY_RESUME_CACHE_ALIASES_READBACK_OK',flush=True)


def v30_rejection_tests(d):
    import types
    class Codec:
        def encode(self,text,out_type=None):return [text]
        def decode(self,h):return h[0]
    class Model:
        def translate_batch(self,inputs,**kwargs):
            fixed={'Open the window!':'¡Abre la ventana!', 'Where is the train?':'¿Dónde está el tren?',
                   'Wait for Jordan!':'Espera un momento!', 'Read page 32!!':'Lee la página 33!!'}
            return [types.SimpleNamespace(hypotheses=[[fixed.get(row[0],row[0])]]) for row in inputs]
    with closing(WolfBank(d,d,'v30-rejections',collections.defaultdict(int))) as bank:
        model=Model();codec=Codec()
        bank.load=lambda lang:(model,codec,codec,[])
        bank.names.add('jordan')
        a,b,c,e=[('dialogue',k) for k in ('Open the window!!','Where is the train...?','Wait for Jordan!!','Read page 32!!')]
        bank.infer([a,b,c,e])
        assert bank.stats['terminal_recovered']==2 and bank.stats['rejected']==2
        assert bank.prior(*a)=='¡Abre la ventana!!' and bank.prior(*b)=='¿Dónde está el tren...?'
        assert bank.rejected=={c,e} and bank.rejected_reasons[e]=='numbers'
        assert not bank.prior(*c) and not bank.prior(*e)
    print('WOLF_V30_RETRY_MARKS_KEEP_NAMES_AND_NUMBERS_OK',flush=True)

def v30_windows_local_opus(d):
    # The Windows build already provides this verified local reference.
    # No downloads, real game data, original resources or other engines.
    if os.name!='nt' or not os.environ.get('CN_SERVER'):return
    import hashlib
    base=Path(os.environ['CN_SERVER'])
    with base.open('rb') as source:
        assert hashlib.file_digest(source,'sha256').hexdigest()=='371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8'
        source.seek(0)
        with zipfile.ZipFile(source) as z:
            root=Path(d)/'v30-local-model';folder=root/'models'/'opus_en_es'
            folder.mkdir(parents=True)
            for name in ('model.bin','config.json','shared_vocabulary.json','source_vocabulary.json','target_vocabulary.json','vocabulary.json',
                         'shared_vocabulary.txt','source_vocabulary.txt','target_vocabulary.txt','source.spm','target.spm'):
                key='models/opus_en_es/'+name
                if key in z.namelist():(folder/name).write_bytes(z.read(key))
    rows=['Please open the window.', 'The shop is closed.', 'Where is the station?', 'Save the game.',
          'I need a map.', 'The house is blue.', 'The train is late.', 'The village is safe.',
          'The door is locked.', 'Go to the castle.', 'Take the key.', 'Talk to the guard.',
          'Choose a destination.', 'Press the button.', 'Read the book.', 'Wait for the bus.']
    raw=''.join('/wait\r\n'+t+'\r\n' for t in rows).encode('cp932')
    with closing(WolfBank(root,root,'neutral-v30-real',collections.defaultdict(int))) as bank:
        bank.bulk_profile=True
        bank.infer([('dialogue',t) for t in rows])
        doc=ExternalCatalog(raw,'legacy_evtext')
        data,n,_=doc.build(bank.lookup)
        assert bank.stats['bulk_items']>=7 and n>=8 and doc.same_structure(doc.reopen(data))
        assert data.count(b'/wait\r\n')==len(rows)
        print('WOLF_V30_LOCAL_OPUS_VERIFIED_TXT',n,'OF',len(rows),flush=True)
    del bank
    shutil.rmtree(root)


def v31_interaction_tests(d):
    import wolf_text as wt
    from wolf_launch import automatic_queue_pass
    from wolf_export_runtime import evtext_queue
    schema=[];binary=[]
    tables=[
        ('NPC',['名前','会話内容','Internal'],[2000,2001,2002],['Jordan','/b 12\r\nJordan:\r\n\\c[1]Open the window.\\c[0]\r\n\\i[2]Take the key.\n\n/a 5\nRead the book.\nEND','Keep internal']),
        ('道具',['名前','説明','価格','使用時文章','File'],[2000,2001,1000,2002,2003],['Silver key','Opens a locked door.',150,'You used the key.','Data/ key.txt']),
        ('技能',['名前','説明','発動時文章'],[2000,2001,2002],['Quick step','Move to a safe place.','You move quickly.']),
        ('敵',['敵の名前','登場時台詞','敵が敗北した時の台詞'],[2000,2001,2002],['Jordan','Watch the gate.','The guard has left.']),
        ('クイズ',['問','正解','1','2','3','4'],[2000,1000,2001,2002,2003,2004],['Which color is the sky?',2,'Green','Blue','Red','Yellow']),
        ('NPC',['名前','Internal'],[2000,2001],['Jordan','Open the door.']),
        ('Internal',['名前','会話内容'],[2000,2001],['Unchanged label','Open the door.']),
    ]
    for table,names,ids,values in tables:
        schema.append(st(table.encode())+u(len(names))+b''.join(st(n.encode()) for n in names)+u(0)+st(b'')+u(0)*5)
        row=b''.join(u(v) for i,v in zip(ids,values) if i//1000==1)+b''.join(st(v.encode()) for i,v in zip(ids,values) if i//1000==2)
        binary.append(u(0xfffffffe)+u(0)+u(len(ids))+b''.join(u(n) for n in ids)+u(1)+row)
    project=u(len(tables))+b''.join(schema)
    raw=b'\0W\0\0OLUFM\0\xc2'+u(len(tables))+b''.join(binary)+b'\xc2'
    doc=Resource(raw,project)
    by_cat=collections.Counter(doc.slots.interaction_fields.values())
    assert by_cat=={'npc':1,'shop_labels':2,'shop_help':4,'battle':2,'quiz':5},by_cat
    assert len(doc.slots.typed_npc_scripts)==1
    src=next(text for a,_,_,text in doc.slots if a in doc.slots.typed_npc_scripts)
    pages=[v for active,v in wt.npc_script_parts(src,True) if active]
    assert pages==['\\c[1]Open the window.\\c[0]\r\n\\i[2]Take the key.','Read the book.'],pages
    tr={pages[0]:'\\c[1]Abre la ventana.\\c[0]\r\n\\i[2]Toma la llave.',pages[1]:'Lee el libro.',
        'Silver key':'Llave de plata','Opens a locked door.':'Abre una puerta cerrada.','You used the key.':'Usaste la llave.',
        'Quick step':'Paso rapido','Move to a safe place.':'Ve a un lugar seguro.','You move quickly.':'Te mueves rapido.',
        'Watch the gate.':'Vigila la puerta.','The guard has left.':'El guardia se fue.','Which color is the sky?':'De que color es el cielo?',
        'Green':'Verde','Blue':'Azul','Red':'Rojo','Yellow':'Amarillo'}
    out,n,c=doc.build(lambda role,text:tr.get(text,text))
    assert n==len(doc.slots)==14 and c==6 and doc.same_structure(doc.reopen(out))
    assert doc.npc_script_pages_applied==2 and not doc.npc_script_pages_pending
    assert out.count(b'Jordan')==raw.count(b'Jordan') and out.count(b'Open the door.')==raw.count(b'Open the door.')
    assert all(t in out for t in (b'/b 12',b'/a 5',b'END',b'Data/ key.txt',b'Keep internal',u(150)))
    assert b'Llave de plata' in out and b'Abre la ventana.' in out
    bad,nn,cc=doc.build(lambda role,text:'\\c[9]Invalid\r\n\\i[2]Changed' if text==pages[0] else text)
    assert bad==raw and nn==cc==0
    # Installation and explicit native preparation both prioritize all typed
    # interactions even when a large external script queue is present.
    a=Path('Data/EVtext/00.txt');b=Path('Data/BasicData/DataBase.dat')
    scripts=ExternalCatalog(b'/wait\r\nOpen the window.\r\n','legacy_evtext')
    x=('dialogue','Open the window.');y=('choice','Silver key');z=('dialogue','Read the book.')
    assert evtext_queue([x,y,z],{x:[a],y:[b],z:[b]},{a:scripts,b:doc},interaction_priority=[z,y])[0]==[z,y,x]
    side=Path(d)/'v31-settings';side.mkdir()
    w=dict(legacy_evtext_state='validated_reader',pending=5500,interaction_scan_revision=31)
    assert automatic_queue_pass(side,w)
    assert not automatic_queue_pass(side,{**w,'pending':0})
    assert automatic_queue_pass(side,{**w,'pending':0,'interaction_scan_revision':0})
    assert not automatic_queue_pass(side,{**w,'legacy_evtext_state':'absent'})
    assert automatic_queue_pass(side,{**w,'legacy_evtext_state':'absent','interaction_pending_keys':14})
    (side/'wolf-preparation.txt').write_bytes(b'fast\r\n')
    assert not automatic_queue_pass(side,w)
    from wolf_launch import requested_queue_pass
    assert requested_queue_pass(side,lambda:-32768)
    print('WOLF_V31_NPC_SHOP_BATTLE_QUIZ_STRUCTURAL_AND_AUTOMATIC_PREPARATION_OK',flush=True)

def v32_verified_catalog_and_diagnostics_tests(d):
    import hashlib,threading,types
    from wolf_catalog import catalog_kind,verified_evtext_contract
    from wolf_export_runtime import WolfExportAdapter,evtext_queue
    from wolf_launch import automatic_queue_pass
    from wolf_diagnostics import write_fallos
    root=Path(d).resolve()/'v32-neutral'
    data=root/'Data';basic=data/'BasicData';basic.mkdir(parents=True)
    game=root/'Game.exe';game.write_bytes(b'neutral fixture, never executed')
    h=hashlib.sha256(game.read_bytes()).hexdigest()
    def common_with(rows):
        e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral reader')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
        return b'\0W\0\0OL\0FC\0\x8f'+u(1)+e+b'\x8f'
    route=cmd(122,[br'Data/Evtext/\cself[5]'],[3000001,1280])
    control=cmd(112,[b'/',b'',b'',b''],[17,1600005])
    display=cmd(101,[br'\cself[9]'])
    native=basic/'CommonEvent.dat'
    native.write_bytes(common_with([route,control]))
    assert not verified_evtext_contract(root,'BasicData')
    native.write_bytes(common_with([route,control,display]))
    assert verified_evtext_contract(root,'BasicData')
    from wolf_text import interaction_database_role
    assert interaction_database_role('道具','説明(1行)')==('dialogue','shop_help')
    assert interaction_database_role('道具','解説(2行)')==('dialogue','shop_help')
    assert interaction_database_role('コンフィグ','項目10')==('choice','menu_labels')
    assert interaction_database_role('コンフィグ','数値10') is None
    assert interaction_database_role('NPC','盗み失敗時台詞')==('dialogue','conversation')
    assert interaction_database_role('NPC','名前') is None
    assert catalog_kind(Path('Evtext/scene_a.txt')) is None
    assert catalog_kind(Path('Evtext/scene_a.txt'),verified_reader=True)=='verified_evtext'
    assert catalog_kind(Path('Other/scene_a.txt'),verified_reader=True) is None
    assert catalog_kind(Path('Evtext/sub/scene_a.txt'),verified_reader=True) is None
    raw=b'/wait\r\nJordan:\r\nPlease open the window.\r\n\r\n\x81\r\n\r\nRead the book.\r\n* internal marker\r\n'
    doc=ExternalCatalog(raw,'verified_evtext')
    assert doc.bad_lines==[5] and len(doc.slots)==2
    dst,n,c=doc.build(lambda role,text:{'Please open the window.':'Abre la ventana.','Read the book.':'Lee el libro.'}.get(text,text))
    assert n==2 and c==0 and len(doc.applied_offsets)==2
    assert b'\x81\r\n' in dst and b'Jordan:\r\n' in dst and b'* internal marker\r\n' in dst and b'/wait\r\n' in dst
    assert doc.same_structure(doc.reopen(dst)) and b'Abre la ventana.' in dst
    try:ExternalCatalog(b'Plain documentation with no control.','verified_evtext');raise AssertionError('non-script recognized')
    except ValueError:pass
    try:ExternalCatalog(b'/wait\n\x81\n\x81\n\x81\n','verified_evtext');raise AssertionError('ambiguous damaged file recognized')
    except ValueError:pass
    # Imported and loose use the same safe reader. Source stays byte-identical.
    pack=data/'Evtext.wolf';pack.write_bytes(b'neutral archive identity')
    side=root/'IA Traductora'/'.local'/'WOLF';side.mkdir(parents=True)
    private=side/'juego';(private/'Data').mkdir(parents=True);(private/'Data'/pack.name).write_bytes(pack.read_bytes())
    with zipfile.ZipFile(side/'wolf-aux-Evtext.zip','w') as z:
        z.writestr('Evtext/scene_a.txt',raw)
        z.writestr('Evtext/notes.txt',b'Ordinary documentation.')
    (side/'wolf-aux-receipt-v1.json').write_text(json.dumps({'Evtext':{'identity':{'archive':sha(pack)},'status':{'state':'catalog_unverified','files':2}}}))
    w={};source=install_catalogs(root,private,side,w,verified_reader=True)
    assert source and w['catalog_imports']['Evtext']['slots']==2 and w['catalog_imports']['Evtext']['encoding_lines_isolated']==1
    assert (source/'Data/Evtext/scene_a.txt').read_bytes()==raw and pack.read_bytes()==b'neutral archive identity'
    # Use a real adapter and bank against the private imported catalog,
    # without launching any executable or obtaining an external model.
    (private/'Data'/'BasicData').mkdir();shutil.copyfile(native,private/'Data'/'BasicData'/'CommonEvent.dat')
    session=types.SimpleNamespace(slug='WOLF',worker=w,live={},opus=collections.defaultdict(int),common={'revision':'neutral'},done=threading.Event())
    session.persist=lambda *args:None
    ad=WolfExportAdapter(session,game,side,h,side/'exchange')
    ad.wolf_catalog_source=source
    ad.bank=WolfBank(root,side,h,ad.s.opus,h)
    ad.bank.known['dialogue','Please open the window.']='Abre la ventana.'
    ad.index()
    target=private/'Data/Evtext/scene_a.txt'
    assert w['verified_evtext_reader'] and w['verified_evtext_files']==1 and w['verified_evtext_slots']==2,w
    assert target in ad.docs and w['evtext_encoding_lines_isolated']==1
    assert not automatic_queue_pass(side,dict(w,pending=30000,interaction_pending_keys=50))
    report=root/'IA Traductora'/'Fallos'/'WOLF'/h[:12]
    assert (report/'Resumen.txt').is_file() and (report/'Campos.jsonl').is_file() and (report/'Recursos.json').is_file(),w.get('local_diagnostics_error')
    result=json.loads((report/'Recursos.json').read_text('utf8'))
    row=next(x for x in result['resources'] if x['path']=='Data/Evtext/scene_a.txt')
    assert row['reason_counts']['encoding_invalid_line_preserved']==1 and row['reason_counts']['translation_pending']>=1
    assert any(x['path']=='Data/Evtext/notes.txt' and x.get('parse_error')=='CATALOGO_EVENTO' for x in result['resources'])
    fields=(report/'Campos.jsonl').read_text('utf8')
    assert 'Please open the window.' not in fields and 'Read the book.' not in fields
    assert '"line":5' in fields and 'encoding_invalid_line_preserved' in fields
    ad.bank.close()
    print('WOLF_V32_VERIFIED_READER_PARTIAL_ENCODING_ARCHIVE_AND_LOCAL_DIAGNOSTICS_OK',flush=True)


def v33_verified_mixed_scene_pipeline_tests(d):
    import hashlib,threading,types,time
    from wolf_catalog import verified_evtext_contract
    from wolf_export_runtime import WolfExportAdapter,evtext_queue,observed_target,evtext_move_to_front
    from wolf_launch import retained_slot_coverage,preparation_budget,background_wait_seconds
    from wolf_runtime import scene_names
    from wolf_diagnostics import write_session_fallos
    root=Path(d).resolve()/'v33-neutral';home=root/'game'
    basic=home/'Data'/'BasicData';events=home/'Data'/'Evtext';maps=home/'Data'/'MapData'
    for folder in (basic,events,maps):folder.mkdir(parents=True)
    game=home/'Game.exe';game.write_bytes(b'neutral v33 fixture, never executed')
    digest=hashlib.sha256(game.read_bytes()).hexdigest()
    route=cmd(122,[br'Data/Evtext/\cself[5]'],[3000001,1280])
    control=cmd(112,[b'/',b'',b'',b''],[17,1600005])
    display=cmd(101,[br'\cself[9]'])
    rows=[route,control,display,cmd(102,[b'Open the library',b'Close the library'],[19]),cmd(101,[b'Please take the blue notebook, and then read its first page.'])]
    event=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    (basic/'CommonEvent.dat').write_bytes(b'\0W\0\0OL\0FC\0\x8f'+u(1)+event+b'\x8f')
    assert verified_evtext_contract(home,'BasicData')
    (maps/'Map001.mps').write_bytes(bytes(10)+b'WOLFM\0'+u(85)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0')
    texts={}
    for i in range(24):
        name=f'scene_{i:02d}.txt'
        raw=b''.join((f'/wait\r\nJordan:\r\nPlease open the window in room {i*10+j}.\r\n\r\n').encode() for j in range(1 if i==0 else 5))
        (events/name).write_bytes(raw);texts[name]=raw
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    side=home/'IA Traductora'/'.local'/'WOLF';side.mkdir(parents=True)
    sess=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),
           common={'revision':'neutral'},session={'state':'running','duration_ms':61000,'window_ready':True,'private_copy':True},
           done=threading.Event(),preparation_early=threading.Event(),game_exited=threading.Event())
    sess.persist=lambda *args:None
    ad=WolfExportAdapter(sess,game,side,digest,side/'exchange');ad.prepare()
    ad.bank=WolfBank(root,side,digest,ad.s.opus,ad.wolf_content_id);ad.index()
    assert ad.worker['verified_mixed_page_queue'] and ad.worker['page_queue_enabled'] and ad.bank.bulk_profile
    assert ad.worker['verified_unchanged_catalogs']==24
    assert len(ad.pending)>100 and ad.wolf_page_primary
    assert preparation_budget('verified-entry',False,True)==45
    assert preparation_budget('verified-entry',True,True)==15
    assert preparation_budget('cached',True)==0
    assert background_wait_seconds({'verified_evtext_reader':True})==8 and background_wait_seconds({})==45
    # All primary keys must stay ahead of alternate segmentations; active
    # file takes priority over first-file heuristics and other resources.
    a=ad.copy/'Data'/'Evtext'/'scene_00.txt';b=ad.copy/'Data'/'Evtext'/'scene_23.txt'
    common_path=ad.copy/'Data'/'BasicData'/'CommonEvent.dat'
    pri1=('dialogue','primary one');pri2=('dialogue','primary two')
    alt=('dialogue','alternative fragment');native=('choice','native label')
    pending=[alt,native,pri1,pri2]
    by={alt:[b],native:[common_path],pri1:[a],pri2:[b]}
    order,allkeys=evtext_queue(pending,by,ad.docs,(),b,[native],{pri1,pri2,native})
    assert order[0]==pri2 and order[-1]==alt and set(order)==set(pending) and alt in allkeys[b],order
    assert evtext_move_to_front(pending,[alt,pri2],{},set(),{pri2})[0]==pri2
    assert observed_target({b:[]},b.name)==b and observed_target({b:[]},'../'+b.name) is None
    m=ad.copy/'Data'/'MapData'/'Map001.mps'
    assert observed_target({m:[]},'Map001.mps')==m
    assert scene_names(b'Data/MapData/Map001.mps\0',{'map001.mps'})=={'map001.mps'}
    assert scene_names(r'Data\MapData\Map001.mps'.encode('utf-16-le'),{'map001.mps'})=={'map001.mps'}
    assert not scene_names(b'Data/NotMapData/Map001.mps.bak',{'map001.mps'})
    # Direct actual worker write-order check. A long active script must not
    # sit behind a one-line script. Reopen both after the atomic commit.
    ad.wolf_running=True;ad.wolf_active_target=b
    for p in (a,b):
        for _,_,role,v in ad.docs[p].slots:
            ad.bank.known[role,v]=v.replace('Please open the window in room ','Por favor abre la ventana del cuarto ')
    ad.dirty.update((a,b));ad.wolf_recent_dirty={a,b}
    ad.flush(limit=1)
    assert b.read_bytes()!=texts[b.name] and a.read_bytes()==texts[a.name]
    assert ad.docs[b].same_structure(ad.docs[b].reopen(b.read_bytes())) and ad.ready[b][0]==5
    assert retained_slot_coverage(ad.docs[b],b.read_bytes())=={a for a,_,_,_ in ad.docs[b].slots}
    assert retained_slot_coverage(ad.docs[b],b.read_bytes().replace(b'/wait',b'/fout',1)) is None
    assert retained_slot_coverage(ad.docs[b],b.read_bytes().replace(b'Por favor',br'\c[1]Por favor',1)) is None
    # Rebuild after cache loss must not reset an already verified scene.
    previous=b.read_bytes()
    for _,_,role,v in ad.docs[b].slots:ad.bank.known.pop((role,v),None)
    ad.dirty.add(b);ad.wolf_recent_dirty.add(b);ad.flush(limit=1)
    assert b.read_bytes()==previous and ad.worker['prior_coverage_preserved']>=1 and ad.ready[b][0]==5
    assert write_session_fallos(ad)
    report=home/'IA Traductora'/'Fallos'/'WOLF'/digest[:12]/'Sesion.json'
    payload=json.loads(report.read_text('utf8'))
    assert payload['session']['window_ready'] and payload['session']['duration_ms']==61000
    assert payload['active_resource']=='Data/Evtext/scene_23.txt' and payload['native_replacements']==0
    assert not payload['presentation_verified'] and 'Please open the window' not in report.read_text('utf8')
    ad.bank.close()
    assert all(path.read_bytes()==raw for path,raw in originals.items())
    # Simulate identical archive installation twice: the second one must
    # keep the exact verified localized private file and pristine source.
    pack=home/'Data'/'Evtext.wolf';pack.write_bytes(b'neutral pack identity')
    with zipfile.ZipFile(side/'wolf-aux-Evtext.zip','w') as z:
        z.writestr('Evtext/scene_23.txt',texts[b.name])
    (side/'wolf-aux-receipt-v1.json').write_text(json.dumps({'Evtext':{'identity':{'archive':sha(pack)},'status':{'state':'catalog_unverified','files':1}}}))
    w={};source=install_catalogs(home,ad.copy,side,w,verified_reader=True)
    assert source and b.read_bytes()==texts[b.name]
    b.write_bytes(previous)
    source=install_catalogs(home,ad.copy,side,w,verified_reader=True)
    assert b.read_bytes()==previous and source.joinpath('Data/Evtext/scene_23.txt').read_bytes()==texts[b.name]
    assert w['catalog_imports']['Evtext']['preserved_localized_files']==1 and pack.read_bytes()==b'neutral pack identity'
    print('WOLF_V33_MIXED_PRIMARY_ACTIVE_WRITE_PRESERVATION_AND_LOCAL_SESSION_OK',flush=True)

def v35_mixed_reader_tests(d):
    import hashlib,wolf_text as w
    from unittest.mock import patch
    from wolf_launch import automatic_queue_pass,background_wait_seconds
    worker=dict(indirect_display_contract='mixed-v35',verified_evtext_reader=True,pending=3)
    folder=Path(d)/'mixed35';folder.mkdir()
    assert automatic_queue_pass(folder,worker) and background_wait_seconds(worker)==1.0
    assert not automatic_queue_pass(folder,dict(worker,mixed_prepared_v35=True))
    assert not automatic_queue_pass(folder,dict(worker,pending=0))
    assert not automatic_queue_pass(folder,dict(worker,indirect_display_contract='absent'))
    (folder/'wolf-preparation.txt').write_text('fast')
    assert not automatic_queue_pass(folder,worker)
    def select(profile,name=b'neutral',msg=b'Welcome to town.',mode=4114):
        review=Slots();review.indirect_display_profile=profile
        commands(Reader(u(1)+cmd(300,[name,msg],[0,mode,1,2,3])),collections.Counter(),'cp932',False,review)
        return review
    with patch.dict(w.MIXED_CALLS,{hashlib.sha256(b'neutral').hexdigest():((4114,5),)}):
        rows=select('mixed-v35')
        assert len(rows)==1 and rows[0][3]=='Welcome to town.' and rows[0][0] in rows.preserve_breaks
        assert not select(None) and not select('mixed-v35',mode=4115)
        assert not select('mixed-v35',b'other') and not select('mixed-v35',msg=b'Picture/image.png')
    labels=Slots();labels.indirect_display_profile='mixed-v35';labels.event=159;labels.common_event=True
    assert w.mixed_label(labels,18,122,[1600005,0],[(0,1,b'Quantity')],0)
    assert not w.mixed_label(labels,17,122,[1600005,0],[(0,1,b'Quantity')],0)
    labels.common_event=False
    assert not w.mixed_label(labels,18,122,[1600005,0],[(0,1,b'Quantity')],0)
    raw='/wait\r\nVisitor:\r\n*Knock* Open the door.\r\n/end'
    result,n,missing,_=w.npc_script_value(raw,lambda text:'*Toc* Abre la puerta.','cp932',True,True)
    assert (n,missing)==(1,0) and result==raw.replace('*Knock* Open the door.','*Toc* Abre la puerta.')
    assert w.npc_script_value(raw,lambda text:'/skip','cp932',True,True)[0]==raw
    text=b'/wait\r\nSi\r\n'
    catalog=ExternalCatalog(text,'verified_evtext')
    assert catalog.slots and catalog.build(lambda *a:'Sí')==(text,0,0) and not catalog.applied_offsets
    from wolf_launch import merge_mixed_coverage,retained_slot_coverage
    text=b'/wait\r\nOpen the gate.\r\n/wait\r\nRead the book.\r\n'
    catalog=ExternalCatalog(text,'verified_evtext')
    old=text.replace(b'Open the gate.',b'Abre la puerta.')
    prior=retained_slot_coverage(catalog,old)
    proposal=catalog.build(lambda role,s:'Lee el libro.' if 'book' in s else s)[0]
    merged,offsets=merge_mixed_coverage(catalog,old,proposal,prior)
    assert len(offsets)==2 and merged==old.replace(b'Read the book.',b'Lee el libro.')
    assert not merge_mixed_coverage(catalog,old,proposal.replace(b'/wait',b'/fin'),prior)
    bank=WolfBank(folder,folder,'3'*64,collections.defaultdict(int))
    marked=b'/wait\r\nVisitor:\r\n*Knock* *Slam*!\r\n*label\r\n'
    try:
        assert not ExternalCatalog(marked,'verified_evtext').slots
        bank.mixed_display=True
        annotated=ExternalCatalog(marked,'verified_evtext',mixed=True)
        assert len(annotated.slots)==1
        assert annotated.build(bank.lookup)==(marked.replace(b'*Knock* *Slam*!',b'*Toc* *Pum*!'),1,0)
        assert not annotated.build(lambda *args:'*ok* /pause')[1]
        assert not annotated.build(lambda *args:'*ok*')[1]
        assert bank.lookup('dialogue','[Endings] hint')=='[Finales] pista'
        bank.known['dialogue','Old gate']='Puerta vieja'
        assert bank.lookup('dialogue','[S04: Old gate] hint')=='[S04: Puerta vieja] pista'
        assert bank.lookup('dialogue',r'Obtained \c[1]\cself[5]\c[0]!')==r'Obtenido \c[1]\cself[5]\c[0]!'
        assert not bank.segments('dialogue','[Private_ID] hint')
    finally:bank.close()
    print('WOLF_V35_1_MIXED_HINT_AND_PAIRED_MARKS_OK',flush=True)
    print('WOLF_V35_MIXED_READER_NPC_CONTROLS_AND_READBACK_OK',flush=True)

def v34_legacy_native_read_path_tests(d):
    import ctypes
    from wolf_runtime import (executable_profile,address_limit,scan_committed,
                              bare_scene_names,patterns,match_chunk,legacy_scene_names)
    from wolf_export_runtime import evtext_accept_observation,observed_target,legacy_map_targets
    from wolf_legacy_native_lab import append_neutral_reader,append_neutral_common_reader,native_read_command
    path=Path(d)/'neutral-pe32.exe'
    # Authored PE headers only; not an executable program.
    data=bytearray(2048);data[:2]=b'MZ';struct.pack_into('<I',data,60,128)
    data[128:132]=b'PE\0\0';struct.pack_into('<HHIIIHH',data,132,0x14c,1,0,0,0,224,0)
    struct.pack_into('<H',data,152,0x10b)
    at=152+224;data[at:at+8]=b'.rsrc\0\0\0';struct.pack_into('<II',data,at+16,512,1024)
    struct.pack_into('<13I',data,1050,0xfeef04bd,0x10000,(2<<16)|291,(2022<<16)|402,*([0]*9))
    path.write_bytes(data);profile=executable_profile(path)
    assert profile['file_version']=='2.291.2022.402' and profile['family']=='wolf_2x' and profile['architecture']=='x86'
    assert address_limit(profile)==0x100000000 and profile['presentation']=='not_validated'
    path.write_bytes(b'bad');assert executable_profile(path)['state']=='unavailable'
    # Bounded rotation: a second pass must visit the next committed region,
    # not keep reading the same low-address bytes.
    class MBI(ctypes.Structure):
        _fields_=[('BaseAddress',ctypes.c_void_p),('RegionSize',ctypes.c_size_t),
                  ('State',ctypes.c_uint32),('Type',ctypes.c_uint32),('Protect',ctypes.c_uint32)]
    class FakeKernel:
        def VirtualQueryEx(self,h,addr,m,n):
            if addr>=24:return 0
            z=m._obj;z.BaseAddress=addr//8*8;z.RegionSize=8
            z.State=0x1000;z.Type=0x20000;z.Protect=4;return n
        def ReadProcessMemory(self,h,addr,buf,n,got):
            ctypes.memmove(buf,bytes([65+addr//8])*n,n);got._obj.value=n;return 1
    k=FakeKernel();seen=[]
    for pos,expected in ((0,8),(8,16),(16,0)):
        used,next_at=scan_committed(k,1,MBI(),ctypes.create_string_buffer(8),ctypes.c_size_t(),
            lambda b:seen.append(b) or False,pos,24,8,1)
        assert used==8 and next_at==expected
    assert seen==[b'A'*8,b'B'*8,b'C'*8]
    assert bare_scene_names(b'\0scene_42.txt\0',{'scene_42.txt'})=={'scene_42.txt'}
    assert bare_scene_names('scene_42.txt\0'.encode('utf-16-le'),{'scene_42.txt'})=={'scene_42.txt'}
    assert not bare_scene_names(b'Other/scene_42.txt\0 scene_42.txt.bak\0',{'scene_42.txt'})
    japanese='ソの公園.mps';allowed={japanese,'escena uno.txt'}
    assert legacy_scene_names(('Data/MapData/'+japanese+'\0').encode('cp932'),allowed)=={japanese}
    assert legacy_scene_names(('Data\\Evtext2\\escena uno.txt\0').encode('utf-16-le'),allowed)=={'escena uno.txt'}
    assert not legacy_scene_names(('Data/MapData/'+japanese+'.bak\0').encode('cp932'),allowed)
    root=Path(d)/'neutral-private';one=root/'Data/Evtext/scene.txt';two=root/'Data/Evtext2/scene.txt'
    assert observed_target({one:[],two:[]},'scene.txt',root) is None
    assert observed_target({one:[],two:[]},'Data/Evtext2/scene.txt',root)==two
    assert observed_target({one:[],two:[]},'../Data/Evtext2/scene.txt',root) is None

    last=(None,0)
    for i in range(3):
        last,hit=evtext_accept_observation(last,'resident_basename','scene_42.txt')
        assert bool(hit)==(i==2)
    sig=patterns([('Inventory','Inventario')]);src=set();dst=set()
    match_chunk(b'InventoryPlus\0Inventario\0',sig,src,dst);assert not src and dst=={0}
    # General legacy closed local flow: only a verified visible value is
    # selected, not the control variable name or an unknown comparison.
    def resource(rows):
        body=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
        return b'\0W\0\0OL\0FC\0\x8f'+u(1)+body+b'\x8f'
    rows=[cmd(122,[b'Please open the library.'],[1600005,0]),cmd(101,[br'\cself[5]']),cmd(0,[])]
    doc=Resource(resource(rows))
    assert any(x[3]=='Please open the library.' for x in doc.slots)
    out,n,c=doc.build(lambda role,t:'Abre la biblioteca.' if t=='Please open the library.' else t)
    assert n==1 and doc.same_structure(doc.reopen(out)) and br'\cself[5]' in out
    bad=Resource(resource(rows[:1]+[cmd(112,[b'Please open the library.',b'',b'',b''],[17,1600005])]+rows[1:]))
    assert not any(x[3]=='Please open the library.' for x in bad.slots)
    raw=bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(3)+u(3)+u(0)+u(0xffffffff)+b'f'
    relative='Data/IaWolfLegacyLab/'+'a'*32+'.txt'
    changed=append_neutral_reader(raw,relative,3)
    assert Resource(changed).counts['map_events']==1 and Resource(changed).counts['commands']==3
    assert relative.encode() in changed and br'\s[0]' in changed
    visual_map=Resource(changed);mp=root/'Data/MapData'/japanese
    assert legacy_map_targets(profile,root,{mp:visual_map})=={mp}
    assert legacy_map_targets({'family':'wolf_3x','architecture':'x86'},root,{mp:visual_map})==set()

    new_common,new_id=append_neutral_common_reader(resource(rows),relative)
    assert new_id==1 and Resource(new_common).counts['events']==2
    assert br'\cself[5]' in new_common
    from wolf_legacy_visual_lab import text_present
    assert text_present([[[], "JARDIN AZUL LISTO", .93]],"Jardin azul listo")
    assert not text_present([[[], "JARDIN AZUL LISTO", .10]],"Jardin azul listo")
    assert not text_present([[[], "GREEN GARDEN OPEN", .99]],"Jardin azul listo")
    assert br"\f[28]\E\s[0]" in append_neutral_reader(raw,relative,2,visual=True)
    new_dialogue,_=append_neutral_common_reader(resource(rows),relative,visual=True,dialogue=True)
    assert Resource(new_dialogue).counts["commands"]==8
    call_map=append_neutral_reader(raw,relative,2,common_id=new_id)
    assert Resource(call_map).counts['commands']==2 and u(500001) in call_map
    try:native_read_command('../outside.txt');raise AssertionError('path allowed')
    except ValueError:pass
    from wolf_legacy_runtime_plan import plan_plain_message,payload
    plan=plan_plain_message('Please read the notice.',5,'b'*32)
    assert plan['initial']==b'Please read the notice.' and len(plan['commands'])==2
    original_commands=plan['commands']
    assert payload(plan,'Lee el aviso, por favor.')==b'Lee el aviso, por favor.'
    assert payload(plan,r'\cself[8]') is None and plan['commands']==original_commands
    try:plan_plain_message('Data/hidden.txt',5,'b'*32);raise AssertionError('path became a message')
    except ValueError:pass
    print('WOLF_V34_LEGACY_PE_ROTATING_READ_CLOSED_DISPLAY_AND_NEUTRAL_EVENT_OK',flush=True)


def run():
    with tempfile.TemporaryDirectory() as d:
        # Match lectura.py: its executable directory is already resolved.
        # GitHub Windows may return the DOS short alias RUNNER~1 from TEMP.
        # Canonicalize the fixture root, without weakening any path check.
        d=str(Path(d).resolve())
        v17_indirect_and_storage_tests(d)
        v18_my_tests(d)
        v19_queue_coverage_tests(d)
        v20_ui_audit_tests(d)
        v21_structural_audit_tests(d)
        v211_map_registry_tests(d)
        v22_ui_queue_tests(d)
        v22_neutral_nested_resource_tests(d)
        v23_neutral_menu_and_json_inventory(d)
        v24_worker_report_budget_tests(d)
        v25_resource_scope_and_budget_tests(d)
        v26_plain_drawn_menu_tests(d)
        v27_neutral_interface_catalog_audit_tests(d)
        v28_neutral_short_notice_tests(d)
        v29_neutral_question_punctuation_tests(d)
        v30_queue_preparation_tests(d)
        v30_rejection_tests(d)
        v31_interaction_tests(d)
        v32_verified_catalog_and_diagnostics_tests(d)
        v33_verified_mixed_scene_pipeline_tests(d)
        v34_legacy_native_read_path_tests(d)
        v35_mixed_reader_tests(d)
        v30_windows_local_opus(d)
        stats=collections.defaultdict(int);bank=WolfBank(d,d,'neutral',stats)
        assert bank.lookup('choice','Start')=='Jugar'
        assert bank.lookup('choice','Continue')=='Seguir'
        assert bank.lookup('choice','Game End')=='Salir'
        assert bank.lookup('dialogue','Tomoya\n"Open the door."').startswith('Tomoya\n')
        assert bank.lookup('choice',r'\f[20]Save')==r'\f[20]Guardar'
        assert compatible('PACÍFICA — ¡Sí! 日本語')=='PACIFICA - Si! 日本語'
        for marker in (143,144,147):
            raw=common(marker);doc=Resource(raw);assert doc.counts['commands']==5 and len(doc.slots)==5
            out,n,c=doc.build(bank.lookup);assert c==3 and n>=3
            reread=doc.reopen(out);assert doc.same_structure(reread)
            assert b'Image/Save.png' in reread.body and b'Game End' not in reread.body
            assert reread.body.count(b'Save')>=2
            try:Resource(raw[:-1]);raise AssertionError('truncated accepted')
            except ValueError:pass
        # HUD assignment selection is by verified event/command identity, not by
        # English text, so the translated copy retains exactly the same schema.
        for label in (b'Condition:',b'Estado:'):
            slots=Slots(True);slots.event=250
            commands(Reader(u(4)+cmd(0,[])*3+cmd(122,[label],[1600005,0,0])),collections.Counter(),'utf8',False,slots)
            assert len(slots)==1 and slots[0][2]=='hud'
        raw,project=database();doc=Resource(raw,project)
        out,n,c=doc.build(bank.lookup);assert (n,c)==(1,1)
        assert b'Objetos' in out and b'Item' in out and doc.same_structure(doc.reopen(out))
        try:Resource(raw);raise AssertionError('database without schema')
        except ValueError:pass
        empty,shape=empty_field_database();assert Resource(empty,shape).counts['tables']==1
        try:Resource(empty,shape.replace(st(b'')+u(0)+st(b''),st(b'internal')+u(0)+st(b''),1));raise AssertionError('nonempty phantom field')
        except ValueError:pass
        assert database_role('【Txt13】イベント会話','英語')=='dialogue'
        assert database_role('【Txt06】メニュー名','英語')=='choice'
        assert database_role('【Txt02】キャラ名','英語') is None
        assert database_role('【Txt13】イベント会話','日本語') is None
        # Verified newer metadata ID-count variant; preserve the extra string.
        raw,project=database()
        body=raw[11:];body=body[:8]+u(120000)+body[12:16]+st(b'NeutralID')+body[16:-1]+b'\xc4'
        block=compress(body,store_size=False)
        d4=Resource(raw[:10]+b'\xc4'+u(len(body))+u(len(block))+block,project)
        localized,n,c=d4.build(bank.lookup);assert n==1 and d4.same_structure(d4.reopen(localized))
        assert database_role('ゲーム内テキスト','Language2')=='choice'
        assert database_role('ゲーム内テキスト','Language2',0)=='choice'
        assert database_role('ゲーム内テキスト','Language2',1) is None
        bank.known[('choice','ENG')]='ESG'
        for role in ('choice','dialogue'):
            for token in ('ENG','JPN','ZH-cn','ZH-tw'):
                assert bank.lookup(role,token)==token and not bank.segments(role,token)
        assert database_role('ゲーム内テキスト','説明1_Language2')=='dialogue'
        assert database_role('ゲーム内テキスト','Language1') is None
        assert database_role('名称テキスト','言語2') is None
        # Additional argument is a second numeric parameter, not a speaker.
        slots=Slots(True);slots.event=231
        commands(Reader(u(1)+cmd(210,[b'Name',b'Please rest.'],[500246,4114,3,0,0])),collections.Counter(),'utf8',False,slots)
        assert len(slots)==1 and slots[0][2:] == ('dialogue','Please rest.')
        slots=Slots(True);slots.event=245
        commands(Reader(u(37)+cmd(0,[])*36+cmd(122,[b'You have nothing.'],[1600005,0,0])),collections.Counter(),'utf8',False,slots)
        assert len(slots)==1 and bank.lookup('choice',slots[0][3])=='No tienes nada.'
        assert database_role('曜日、時間帯','曜日、時間帯0')=='choice'
        assert database_role('主人公状態変化・ヒロイン気持ち','段階1')=='choice'
        assert database_role('アイテム','説明文[2行まで可]')=='dialogue'
        assert database_role('アイテム','内部スクリプト') is None
        assert bank.lookup('choice',r'\c[5]Mon')==r'\c[5]Lun'
        # Prefer a complete sentence, retaining speaker and existing line breaks.
        text='\\c[1]Alex\n"We went to the park\nand saw a bird."'
        bank.known[('dialogue','"We went to the park and saw a bird."')]='"Fuimos al parque y vimos un pájaro."'
        translated=bank.lookup('dialogue',text)
        assert translated.startswith('\\c[1]Alex\n') and 'pájaro' in translated and translated.count('\n')==2,(text,translated)
        assert ('dialogue','"We went to the park and saw a bird."') in bank.segments('dialogue',text)
        # The single guarded presentation operand is never altered without the
        # verified profile; tampering with any other operand still fails re-read.
        original=layout_common();doc=Resource(original,center_choices=True)
        assert Resource(original).build(lambda r,t:t)[0]==original
        out,n,c=doc.build(lambda r,t:t)
        assert n==c==0 and doc.layout_applied==1 and doc.same_structure(doc.reopen(out))
        assert out!=original and doc.reopen(out).normalized_body()==doc.reopen(out).body
        assert out.count(u(9000003)+u(0xffffffff)+u(0)+u(0))==1
        try:doc.reopen(out.replace(u(9000003)+u(0xffffffff),u(9000003)+u(123)));raise AssertionError('unknown layout accepted')
        except ValueError:pass
        # Consecutive variable-to-display with exact IDs and indentation.
        slots=Slots(variable_dialogue=True)
        rows=[cmd(122,[b'Open the door.'],[3000000,0]),cmd(210,[],[500027,0]),
              cmd(122,[b'Internal identifier'],[3000000,0]),cmd(210,[],[500029,0]),
              cmd(122,[b'Other variable'],[3000001,0]),cmd(210,[],[500028,0])]
        commands(Reader(u(len(rows))+b''.join(rows)),collections.Counter(),'utf8',False,slots)
        assert len(slots)==1 and slots[0][2:]==('dialogue','Open the door.')
        slots=Slots(variable_dialogue=True)
        a=cmd(122,[b'Not the same branch'],[3000000,0]);b=bytearray(cmd(210,[],[500027,0]));b[13]=1
        commands(Reader(u(2)+a+bytes(b)),collections.Counter(),'utf8',False,slots)
        assert not slots
        # Script-level choice fields: only the exact verified resource profile.
        slots=Slots(variable_dialogue=True)
        rows=[cmd(250,[b'Go for delivery',b'',b'',b''],[0,0,33,2]),
              cmd(250,[b'Stop',b'',b'',b''],[0,0,34,2]),
              cmd(250,[b'Internal name',b'',b'',b''],[0,0,37,2]),
              cmd(250,[b'Internal data',b'ID',b'',b''],[0,0,33,2])]
        c=collections.Counter()
        commands(Reader(u(4)+b''.join(rows)),c,'utf8',False,slots)
        assert c['variable_choice']==2 and [t[3] for t in slots]==['Go for delivery','Stop']
        assert bank.lookup('choice','Go for delivery')=='Ir a entrega'
        assert bank.lookup('choice','Stop')=='Parar'
        assert database_role('ﾒｲﾝ','選択肢文字①')=='choice'
        key=('dialogue','You cannot open this door')
        bank.known[key]='No puedes abrir esta puerta'
        phrase=r'\c[1] [You cannot open this door]'
        assert key in bank.segments('dialogue',phrase)
        assert bank.lookup('dialogue',phrase)==r'\c[1] [No puedes abrir esta puerta]'
        assert ESCAPE.findall(r'\v2[1] \-[5] \udb[19:1:\v[10]]')==[r'\v2[1]',r'\-[5]',r'\udb[19:1:\v[10]]']
        assert translation_role('picture','Save')=='choice' and translation_role('picture','First line\nSecond line')=='dialogue'
        bank.close()
        packed_tests(d);packed_locale_c3_ca_tests(d);active_locale_page_queue_tests(d);native_route_display_regressions(d);dual_native_locale_tests(d);start_tests(d);alias_tests(d);catalog_tests(d);recovery_tests(d);generalized425_tests(d);regression427(d);regression428(d);regression429(d);regression430(d);regression431(d);regression432(d);regression434(d);regression435(d);regression436(d);regression437(d);regression_v11(d);regression_v12(d);regression_v13(d);regression_v14(d);regression_v15(d);regression_v16(d);translation_list_tests(d);translatorpp_tests(d);bound_native_database_tests(d);display_numeric_page_tests(d);native_basic_locale_tests(d);native_basic_scoped_export_tests(d);native_csv_contract_tests(d);evtext_family_tests(d);evtext_page_priority_tests(d);evtext_auto_priority_tests(d);native_bare_e_menu_tests(d);native_startup_tests(d);deferred_tests(d);regression426(d);real_provider_smoke(d);prep_window_smoke()
    print('WOLF432_DETECTION_BUDGET_STORAGE_COVERAGE_OK')
def regression434(d):
    from wolf_bank import english_residual
    from wolf_inventory import metadata_inventory
    from unittest.mock import patch
    assert english_residual('There are books on the table.','There hay libros en la mesa.')
    assert english_residual('He brought the book.','He ella trajo el libro.')
    assert not english_residual('I have read the book.','He leído el libro.')
    assert not english_residual('There are books on the table.','Hay libros en la mesa.')
    assert not english_residual('We went with Where.','Fuimos con Where.',{'where'})
    folder=Path(d)/'neutral434'
    folder.mkdir()
    bank=WolfBank(folder,folder,'abcd'*16,collections.Counter())
    src='There are books on the table.'
    bad='There hay libros en la mesa.'
    good='Hay libros en la mesa.'
    key=bank.key('dialogue',src)
    bank.db.execute('INSERT INTO traduccion VALUES (?,?)',(key,bad))
    assert bank.prior('dialogue',src) is None
    assert bank.stats['cache_language_rejected']==1
    assert bank.prior('dialogue',src) is None and bank.stats['cache_language_rejected']==1
    assert bank.db.execute('SELECT dst FROM traduccion WHERE k=?',(key,)).fetchone()[0]==bad
    bank.known.pop(('dialogue',src),None)
    bank.db.execute('UPDATE traduccion SET dst=? WHERE k=?',(good,key))
    assert bank.prior('dialogue',src)==good
    bank.close()
    root=folder/'dummy'
    for fn in ('Data/MapData/neutral.mps','Data/BasicData/test.dat','Data/BasicData/test.project','Data/Extras/note.txt','Data/Extras/catalog.json','Data/Picture/shape.png','Save/old.json','IA Traductora/internal.json'):
        file=root/fn
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(b'neutral fixture')
    selected={'Data/MapData/neutral.mps','Data/BasicData/test.dat','Data/BasicData/test.project'}
    with patch.object(Path,'read_bytes',side_effect=AssertionError('content read')):
        report=metadata_inventory(root,selected)
    assert report['selected_files']==3 and report['not_selected_files']==2
    assert report['not_selected_extensions']=={'.txt':1,'.json':1}
    assert not report['limited'] and 'note.txt' not in json.dumps(report)
    bounded=metadata_inventory(root,selected,max_entries=1)
    assert bounded['limited'] and bounded['entries_examined']<=1
    print('WOLF434_NEUTRAL_VALIDATION_AND_INVENTORY_OK',flush=True)


def regression435(d):
    from wolf_bank import english_residual
    from wolf_launch import background_needed, preparation_budget
    from adaptadores import Adapter
    import types
    folder=Path(d)/'neutral435';folder.mkdir()
    bank=WolfBank(folder,folder,'435a'*16,collections.Counter())
    fixtures=[
        ('Please open the window.','Por favor, abre la ventana.','Lantern','Linterna'),
        ('Please close the door.','Por favor, cierra la puerta.','Compass','Brújula'),
        ('The room is ready.','La habitación está lista.','Curtain','Cortina'),
    ]
    for source,target,short,translated in fixtures:
        block=source+'\n'+short
        bank.known['dialogue',source]=target
        assert bank.acceptable(short,translated)
        assert set(bank.segments('dialogue',block))=={('dialogue',source),('dialogue',short)}
        assert bank.lookup('dialogue',block)==block
        assert bank.last_lookup_reason=='pending'
        assert sum(not bank.prior(*k) for k in bank.segments('dialogue',block))==1
        bank.known['dialogue',short]=translated
        assert bank.lookup('dialogue',block)==target+'\n'+translated
        assert all(bank.prior(*k) for k in bank.segments('dialogue',block))
    # Unknown leading names are not automatically translated; known actors
    # remain intact even with punctuation and control codes.
    source,target=fixtures[0][:2]
    assert ('dialogue','Orion') not in bank.segments('dialogue','Orion')
    assert ('dialogue','Orion') not in bank.segments('dialogue','Orion\n'+source)
    bank.names.add('orion')
    assert bank.lookup('dialogue',source+'\nOrion!')==target+'\nOrion!'
    assert bank.lookup('dialogue','Orion:\n'+source)=='Orion:\n'+target
    assert bank.lookup('dialogue',r'\c[1]'+source)==r'\c[1]'+target
    assert english_residual('Please open the window.','Por favor, abre the ventana.')
    assert english_residual('What is in the box?','What hay en la caja?')
    bank.names.add('the lighthouse')
    assert bank.acceptable('Visit The Lighthouse.','Visita The Lighthouse.')
    assert not bank.acceptable('Visit The Lighthouse.','Visita el faro.')
    assert english_residual('Visit The Lighthouse with us.','Visita The Lighthouse with nosotros.',bank.names)
    assert not english_residual('I have read the book.','He leído el libro.')
    # Revalidation of assembled outputs closes gaps even if a bad value
    # was injected into the in-process cache.
    bank.known['dialogue',source]='Por favor, abre the ventana.'
    assert bank.lookup('dialogue',source)==source and bank.last_lookup_reason=='mixed_language'
    bank.known['dialogue',source]=target
    # Real structural re-read of a neutral synthetic common event; unknown
    # strings and paths must not change.
    block=source+'\nLantern'
    raw=common(144).replace(st(b'Please open the door.'),st(block.encode('utf8')),1)
    doc=Resource(raw)
    out,n,c=doc.build(bank.lookup)
    assert n>0 and doc.same_structure(doc.reopen(out))
    assert any(r=='dialogue' and t==target+'\nLinterna' for _,_,r,t in doc.reopen(out).slots)
    assert b'Image/Save.png' in out
    # Layout work carries over after the warm bank closes. The narrower
    # rectangle takes precedence; never retry a persisted exact attempt.
    choice=('choice','Open the map')
    other=('choice','Close the map')
    bank.queue_fit(choice,32);bank.queue_fit(choice,12)
    assert bank.fit_requests[choice]==12
    handoff=dict(bank.fit_requests)
    handoff[other]=9
    bank.close()
    bank=WolfBank(folder,folder,'435a'*16,collections.Counter())
    assert bank.resume_fit(handoff,{choice})==1
    assert bank.fit_requests=={choice:12}
    bank.fit_requests.clear()
    bank.db.execute('INSERT INTO wolf_fit_attempt VALUES (?,?)',(bank.key(*choice),12))
    assert bank.resume_fit(handoff,{choice})==0
    bank.queue_fit(choice,10)
    assert bank.fit_requests=={choice:10}
    bank.close()
    assert background_needed({'state':'resources','prelaunch_pending':0,'fit_retry_pending':1})
    assert background_needed({'state':'resources','prelaunch_pending':2,'fit_retry_pending':0})
    assert not background_needed({'state':'resources','prelaunch_pending':0,'fit_retry_pending':0})
    assert not background_needed({'state':'unsupported','prelaunch_pending':2,'fit_retry_pending':2})
    assert preparation_budget('static',True)==15
    # A quiet queue and a resolved key are not a claim of complete scope.
    key=('dialogue','Neutral text.')
    fake=types.SimpleNamespace(slug='WOLF',wolf_keys={key},wolf_all_static=set(),wolf_coverage_next=0,
        bank=types.SimpleNamespace(known={key:'Texto neutral.'},rejected=set()),
        worker={'pending':0,'fit_retry_pending':1,'metadata_inventory':{'not_selected_files':3,'limited':False}},
        docs={},ready={},copy=folder,side=folder,wolf_doc_misses={},wolf_deferred=set(),wolf_audit_only={},live={'skipped_fit':1},
        s=types.SimpleNamespace(common={'revision':'development-neutral'}))
    Adapter.coverage(fake,True)
    report=json.loads((folder/'wolf-coverage-v1.json').read_text())
    assert report['coverage_status']=='incomplete_or_unclassified'
    assert report['coverage_signals']['queue']==0 and report['coverage_signals']['not_selected_files']==3
    assert report['coverage_signals']['fit_retry_pending']==1 and not report['presentation_verified']
    print('WOLF435_NEUTRAL_COMPLETE_BLOCKS_HANDOFF_AND_COVERAGE_OK',flush=True)


def regression436(d):
    import codecs,types,threading
    from unittest.mock import patch
    from adaptadores import Adapter
    source='// note\r\n/evcg,1/0\r\nAlex:\r\nThe menu is ready.\r\n/fin\r\n'
    for bom,codec in ((codecs.BOM_UTF8,'utf8'),(codecs.BOM_UTF16_LE,'utf-16-le'),(codecs.BOM_UTF16_BE,'utf-16-be')):
        original=bom+source.encode(codec)
        doc=ExternalCatalog(original,'evtext')
        assert len(doc.slots)==1 and doc.slots[0][3]=='The menu is ready.'
        out,n,c=doc.build(lambda r,t:'El menú está listo.')
        assert (n,c)==(1,0) and out.startswith(bom)
        assert out[len(bom):].decode(codec)==source.replace('The menu is ready.','El menú está listo.')
        assert doc.same_structure(doc.reopen(out))
        if codec!='utf8':assert not doc.same_structure(ExternalCatalog(codecs.BOM_UTF8+source.encode('utf8'),'evtext'))
    for raw in (codecs.BOM_UTF32_LE+source.encode('utf-32-le'),source.replace('menu','menu\0').encode('utf8')):
        try:ExternalCatalog(raw,'evtext');raise AssertionError('unsupported catalog encoding accepted')
        except ValueError:pass
    folder=Path(d).resolve()/'neutral436';folder.mkdir()
    original,project=database();target=folder/'DataBase.dat';target.write_bytes(original)
    doc=Resource(original,project)
    ad=types.SimpleNamespace(slug='WOLF',wolf_running=False,dirty={target},docs={target:doc},worker={'skipped':0},live={},
        wolf_deferred=set(),wolf_doc_misses={},wolf_doc_fit={},copy=folder,s=types.SimpleNamespace(done=threading.Event(),game_exited=threading.Event()),
        ready={},bank=types.SimpleNamespace(lookup=lambda r,t:'Objetos' if t=='Item' else t))
    Adapter.flush(ad)
    verified=target.read_bytes()
    assert verified!=original and doc.same_structure(doc.reopen(verified))
    assert ad.worker['disk_verified_resources']==1 and ad.live['resource_replacements']==1
    # Simulate an unsuccessful atomic commit while a previous count exists.
    target.write_bytes(original);ad.dirty.add(target)
    with patch('wolf_launch.atomic_resource_replace',return_value=None):Adapter.flush(ad)
    assert target.read_bytes()==original and target not in ad.ready
    assert ad.worker['disk_readback_failures']==1 and ad.worker['resource_write_errors']==1
    assert ad.worker['disk_verified_resources']==0 and ad.live['resource_replacements']==0
    ad.dirty.add(target);Adapter.flush(ad)
    assert target.read_bytes()==verified and ad.worker['disk_verified_resources']==1
    assert ad.live['resource_replacements']==1
    print('WOLF436_NEUTRAL_BOM_AND_DISK_READBACK_OK',flush=True)

def regression437(d):
    from test_wolf_dx8 import regression437 as test_open_dx8
    test_open_dx8(d,common,database,u,st)


def translation_list_tests(d):
    import csv,io
    from wolf_translation_list import PREFIX,plan,translate,encode_column
    header=PREFIX+('Translated text 1 / English','Translated text 2 / European','Text 3')
    def row(n,source,flag='',dest='',info='文章の表示',code=None):
        details='CEv2 [index'+str(n)+']('+info+')'
        return (code or 'COMMON-2-'+str(n)+'-0',flag,'',details,'','テスト',source,dest)
    rows=[header,row(1,'Save',info='選択肢',code='MAP-1-Ev001-Page2-0-1'),
          row(2,'Keep this.',dest='Texto ya revisado.'),
          row(3,'Save','COPY-FROM-COMMON-2-1-0'),
          row(4,'Image/Start.png','<FILENAME>'),row(5,'New Game',info='文字列操作'),
          row(6,'Save',code='BASICDATA-0'),row(7,r'Open \v[5]'),
          row(8,'Mia:\nPlease open the door.'),row(9,'There is a problem.'),
          row(10,'=1+2'),row(11,'Please open the door.')]
    expected=tuple(rows)
    values,todo,stats=plan(rows,2,1)
    assert [i for i,_,_ in todo]==[0,7,8,10] and stats['controles_distintos']==1
    class Stub:
        names={'mia'}
        def segments(self,*args):return []
        def lookup(self,role,text):
            return {'Save':'Guardar','Mia:\nPlease open the door.':'Mia:\nAbre la puerta.',
                    'There is a problem.':'There hay un problema.',
                    'Please open the door.':'=unsafe'}[text]
    translate(Stub(),values,todo,stats)
    assert stats['nuevas']==2 and stats['revisar']==2
    assert values==['Guardar','Texto ya revisado.']+['']*5+['Mia:\nAbre la puerta.']+['']*3
    assert list(csv.reader(io.StringIO(encode_column(values).decode('utf-8-sig'),newline=''),delimiter='\t'))==[[x] for x in values]
    assert tuple(rows)==expected
    for bad,dst,src in [(rows,1,None),(rows,3,None),(rows,2,2),
                        ([header,row(2,'Test',dest='=A1')],2,1),([('Invalid',),row(2,'Test')],2,1)]:
        try:plan(bad,dst,src)
        except ValueError:continue
        raise AssertionError('WOLF_TRANSLATION_LIST_ACCEPTED_INVALID_INPUT')
    print('WOLF_OFFICIAL_TRANSLATION_LIST_NEUTRAL_OK',flush=True)



def translatorpp_tests(d):
    import csv,io,json
    from wolf_translatorpp import ExportIndex,output_bytes,parse,project_rows,read_dump
    root=Path(d)/'translatorpp-open';root.mkdir()
    for sub in ('common','db','mps'):(root/sub).mkdir()
    def cmd(code,kind,strings,args=()):
        return dict(code=code,codeStr=kind,stringArgs=strings,intArgs=list(args))
    common_doc=dict(id=1,name='Save here',description='Fixture',commands=[
        cmd(101,'Message',['Please open the door.']),
        cmd(102,'Choices',['Save here','Continue']),
        cmd(103,'Comment',['Do not translate this comment.']),
        cmd(150,'Picture',['Blue sign'],[32]+[0]*10),
        cmd(150,'Picture',['Picture/example.png'],[48]+[0]*10)])
    db_doc=dict(types=[dict(name='GeneralEv基本情報',
        fields=[dict(name='表示メッセージ'),dict(name='画像ファイル')],
        data=[dict(name='neutral',data=[dict(name='表示メッセージ',value='There is a message.'),
                    dict(name='画像ファイル',value='Picture/example.png')])]),
        dict(name='特殊処理設定(汎用)',fields=[dict(name='選択肢1')],
             data=[dict(name='neutral',data=[dict(name='選択肢1',value='Go outside')])])])
    map_doc=dict(events=[dict(name='Fixture',pages=[dict(list=[
        cmd(101,'Message',[r'Look at \v[5].']),
        cmd(101,'Message',['Mia:\nWelcome to the town.']),
        cmd(101,'Message',['Please wait here.'])
    ])])])
    originals={}
    for rel,doc in [('common/1.json',common_doc),('db/DataBase.json',db_doc),('mps/1.json',map_doc)]:
        raw=json.dumps(doc,ensure_ascii=False).encode('utf-8')
        (root/rel).write_bytes(raw);originals[rel]=raw
    idx=read_dump(root)
    assert idx.stats['campos_dialogue']==5 and idx.stats['campos_choice']==3
    assert idx.stats['campos_picture']==1
    assert ('choice','Save here') not in list(idx.pairs())
    def resource(rows,refs,tags=None):
        return dict(data=rows,context=refs,tags=tags or [],metadata={'preserved':17})
    project={'project':{'gameEngine':'wolfrpg','parser':'wolfTL','files':{
        'common/1.json':resource([['Please open the door.',''],['Save here',''],['Continue','Ya revisado']],
        [['common/1.json/commands/0/Message/stringArgs/0'],
         ['common/1.json/commands/1/Choices/stringArgs/0'],
         ['common/1.json/commands/1/Choices/stringArgs/1']]),
        'db/DataBase.json':resource([['There is a message.',''],['Picture/example.png','']],
        [['db/DataBase.json/types/0/data/0/data/0/value'],
         ['db/DataBase.json/types/0/data/0/data/1/value']]),
        'mps/1.json':resource([[r'Look at \v[5].',''],['Mia:\nWelcome to the town.',''],['Please wait here.','']],
        [['dump/mps/1.json/events/0/pages/0/list/0/Message/stringArgs/0'],
         ['mps/1.json/events/0/pages/0/list/1/Message/stringArgs/0'],
         ['mps/1.json/events/0/pages/0/list/99/Message/stringArgs/0']])}}}
    catalog={'Please open the door.':'Abre la puerta.', 'There is a message.':'Hay un mensaje.',
             'Continue':'Continuar', 'Blue sign':'Cartel azul', 'Go outside':'Salir',
             r'Look at \v[5].':r'Mira \v[5].','Mia:\nWelcome to the town.':'Mia:\nBienvenida al pueblo.',
             'Please wait here.':'Please espera aquí.'}
    class Stub:
        names={'mia'}
        def segments(self,*args):return []
        def lookup(self,role,src):return catalog.get(src,src)
    plan=list(project_rows(idx,project,1))
    assert len(plan)==4 and idx.stats['proyecto_contexto_distinto']==1
    output=json.loads(output_bytes(idx,Stub(),project))
    files=output['project']['files']
    assert files['common/1.json']['data']==[['Please open the door.','Abre la puerta.'],['Save here',''],['Continue','Ya revisado']]
    assert files['db/DataBase.json']['data'][0][1]=='Hay un mensaje.'
    assert files['mps/1.json']['data'][0][1]==r'Mira \v[5].'
    assert files['mps/1.json']['data'][1][1]=='Mia:\nBienvenida al pueblo.'
    assert files['mps/1.json']['data'][2][1]=='' and files['mps/1.json']['metadata']=={'preserved':17}
    idx=read_dump(root)
    pairs=dict(csv.reader(io.StringIO(output_bytes(idx,Stub()).decode('utf-8-sig'),newline='')))
    assert pairs['There is a message.']=='Hay un mensaje.' and 'Save here' not in pairs
    assert 'Please wait here.' not in pairs and 'Picture/example.png' not in pairs
    assert all((root/rel).read_bytes()==raw for rel,raw in originals.items())
    assert idx.inspect()['presentacion_verificada'] is False
    # The same new schema role is usable by the existing native writer on
    # an open WOLF database. Internal text must stay byte-identical.
    enc=lambda value:st(value.encode('utf-8'))
    schema=u(1)+enc('GeneralEv基本情報')+u(2)+enc('表示メッセージ')+enc('内部ID')+u(1)+enc('Row')+enc('')+u(0)*5
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'There is a message.')+st(b'There is a message.')+b'\xc2'
    native=Resource(raw,schema)
    assert len(native.slots)==1 and native.slots[0][2]=='dialogue'
    rebuilt,n,c=native.build(lambda role,text:'Hay un mensaje.')
    assert n==1 and c==0 and rebuilt.count(b'There is a message.')==1
    checked=Resource(rebuilt,schema)
    assert checked.slots[0][3]=='Hay un mensaje.' and native.same_structure(checked)
    try:parse(b'{"key":1,"key":2}')
    except ValueError:pass
    else:raise AssertionError('TPLUS_DUPLICATE')
    print('WOLF_TRANSLATORPP_OPEN_CONTEXT_AND_CSV_OK',flush=True)

    # Server integration: detect an already-open export but leave startup
    # alone, append only unprepared keys after the native work, and never
    # increment native resource or presentation counters for export-only text.
    from wolf_export_runtime import ExportPrefetch, export_location
    from wolf_launch import background_needed
    home=Path(d)/'export-preview';home.mkdir();shutil.copytree(root,home/'dump')
    shared=collections.deque([('dialogue','Native first.')])
    class PreBank:
        def __init__(self):self.known={};self.rejected=set()
        def segments(self,role,text):return [(role,text)]
        def prior(self,*key):return self.known.get(key)
    stub=PreBank()
    counters={'state':'resources','prelaunch_pending':0,'fit_retry_pending':0}
    export=ExportPrefetch(home,counters)
    assert counters['export_state']=='detected' and background_needed(counters)
    assert len(shared)==1 and not export.keys
    export.load(stub,{'Data/BasicData/DataBase.dat':native},shared)
    assert shared[0]==('dialogue','Native first.')
    assert counters['export_files']==3 and counters['export_source_matches']==1
    assert counters['export_source_without_match']>0 and counters['export_pending_keys']>0
    assert counters['export_native_verified'] is False and 'resource_replacements' not in counters
    key=next(iter(export.keys))
    for k in export.keys:stub.known[k]='Texto neutro'
    export.report(stub,force=True)
    assert counters['export_state']=='memory_ready' and counters['export_memory_keys']==len(export.keys)
    assert counters['export_native_verified'] is False
    assert not background_needed(counters)
    assert all((home/'dump'/rel).read_bytes()==raw for rel,raw in originals.items())
    # Multiple candidate roots must not be guessed or merged.
    (home/'DataTL').mkdir();shutil.copytree(root,home/'DataTL'/'dump')
    assert export_location(home)==(None,'ambiguous')
    # A cancelled scan leaves the native queue unchanged.
    shutil.rmtree(home/'DataTL')
    aborted=ExportPrefetch(home, {})
    untouched=collections.deque([('choice','Start')])
    aborted.load(PreBank(), {}, untouched, cancelled=lambda:True)
    assert aborted.worker['export_state']=='cancelled' and len(untouched)==1
    print('WOLF_SERVER_EXPORT_BACKGROUND_NEUTRAL_OK',flush=True)



def bound_native_database_tests(d):
    import copy
    from wolf_text import bind_open_database
    from wolf_export_runtime import open_native_database
    from adaptadores import candidates
    home=Path(d)/'bound-open-db'
    basic=home/'Data'/'BasicData';basic.mkdir(parents=True)
    exported=home/'dump'/'db';exported.mkdir(parents=True)
    path=basic/'DataBase.dat'
    json_path=exported/'DataBase.json'
    fields=['表示メッセージ','Counter','内部ID']
    source='Please open the door.'
    export={'types':[{'name':'GeneralEv基本情報','fields':[{'name':f} for f in fields],
                    'data':[{'data':[{'name':f,'value':v} for f,v in zip(fields,[source,-2,source])]}]}]}
    enc=lambda value:st(value.encode('utf-8'))
    # Numeric storage order is independent of string field order.
    def fixture(fmt):
        body=(u(1)+u(0xfffffffe)+u(120000 if fmt==196 else 0)+u(3)+
              (enc('Native ID metadata') if fmt==196 else b'')+
              u(2000)+u(1000)+u(2001)+u(1)+u(0xfffffffe)+enc(source)+enc(source)+bytes([fmt]))
        header=b'\0W\0\0OLUFM\0'+bytes([fmt])
        if fmt==196:
            block=compress(body,store_size=False)
            return header+u(len(body))+u(len(block))+block
        return header+body
    def reject(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('DB_EXPORT_MISMATCH_ACCEPTED')
    for fmt in (194,196):
        original=fixture(fmt)
        path.write_bytes(original)
        json_raw=json.dumps(export,ensure_ascii=False).encode('utf-8')
        json_path.write_bytes(json_raw)
        assert path in list(candidates(home,'WOLF')) # missing .project is supported
        for unreadable_project in (None,b'unknown schema'):
            doc=open_native_database(original,unreadable_project,path,home)
            assert doc.export_schema_bound and len(doc.slots)==1
            out,n,c=doc.build(lambda role,text:'Abre la puerta.')
            reopened=doc.reopen(out)
            assert (n,c)==(1,0) and doc.same_structure(reopened)
            assert reopened.export_schema_bound and reopened.slots[0][3]=='Abre la puerta.'
            assert reopened.body.count(source.encode())==1 # internal ID stays identical
            assert path.read_bytes()==original and json_path.read_bytes()==json_raw
        for kind in ('string','numeric','boolean','field','rows','types'):
            wrong=copy.deepcopy(export)
            table=wrong['types'][0]
            values=table['data'][0]['data']
            if kind=='string':values[2]['value']='Changed internal key'
            elif kind=='numeric':values[1]['value']=-3
            elif kind=='boolean':values[1]['value']=True
            elif kind=='field':values[0]['name']='Different field'
            elif kind=='rows':table['data'].append(table['data'][0])
            elif kind=='types':wrong['types'].append(table)
            reject(lambda:bind_open_database(original,wrong))
        reject(lambda:bind_open_database(original[:-1],export))
        reject(lambda:bind_open_database(b'UNKNOWN'+original[7:],export))
        # Even a perfect export cannot produce a replacement for an
        # unreadable native container.
        reject(lambda:open_native_database(b'UNKNOWN'+original[7:],None,path,home))
    # A readable original project wins; the fallback cannot override its schema.
    native,schema=database()
    assert not open_native_database(native,schema,path,home).export_schema_bound
    reject(lambda:open_native_database(native[:-1],schema,path,home))
    # Exercise Servidor's actual WOLF indexing and atomic private-copy writer,
    # rather than only calling the low-level proof function.
    import types,threading
    from adaptadores import Adapter
    side=Path(d)/'bound-private';side.mkdir()
    target=side/'juego'/'Data'/'BasicData'/'DataBase.dat';target.parent.mkdir(parents=True)
    original=fixture(194);path.write_bytes(original);target.write_bytes(original)
    session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),
                                  common={'revision':'neutral'},done=threading.Event())
    ad=Adapter(session,home/'Game.exe',side,'test-open-db',side/'exchange')
    ad.bank=WolfBank(home,side,'test-open-db',session.opus)
    ad.bank.known[('dialogue',source)]='Abre la puerta.'
    ad.index()
    assert ad.worker['database_export_bound']==1 and ad.worker['database_files']==1, (ad.worker['database_export_bound'],ad.worker['database_files'],ad.worker.get('skip_reasons'))
    assert ad.live['resource_replacements']==1 and ad.worker['disk_verified_resources']==1
    assert path.read_bytes()==original and target.read_bytes()!=original
    assert ad.docs[target].same_structure(ad.docs[target].reopen(target.read_bytes()))
    ad.bank.db.close()
    # Wrong roots or an ambiguous export are not guessed.
    (home/'DataTL').mkdir()
    shutil.copytree(home/'dump',home/'DataTL'/'dump')
    reject(lambda:open_native_database(fixture(194),None,path,home))
    print('WOLF_NATIVE_DB_EXPORT_EXACT_BIND_AND_READBACK_OK',flush=True)


def display_numeric_page_tests(d):
    bank=WolfBank(d,d,'numeric-neutral',collections.defaultdict(int))
    bank.known[('dialogue','Please check this.')]='Revisa esto.'
    for label,localized in (('値','Valor'),('x','x')):
        for number in ('10','+5','-3'):
            source='Please check this.\n'+label+' = '+number
            expected='Revisa esto.\n'+localized+' = '+number
            assert bank.lookup('dialogue',source)==expected
    assert bank.lookup('dialogue','Please check this.\npath = assets/file')=='Please check this.\npath = assets/file'
    bank.db.close()
    print('WOLF_NUMERIC_DISPLAY_PAGE_PRESERVES_OPERANDS_OK',flush=True)

def native_basic_locale_tests(d):
    import threading, types
    from adaptadores import Adapter, candidates, digest
    from wolf_launch import native_basic_folder, verify_native_basic, NATIVE_CORE
    from wolf_memory import content_identity
    home=Path(d)/'locale-original';home.mkdir()
    game=home/'GamePro.exe';game.write_bytes(b'Neutral launcher fixture')
    h=digest(game)
    ini=home/'Game.ini'
    selected='BasicData_EN'
    cfg=(f'[DEFAULT]\r\r\nNextBoot_BasicFolder={selected}\r\n').encode()
    ini.write_bytes(cfg)
    assert native_basic_folder(home)==selected
    native_common=common(144)
    native_db,schema=database()
    def create(folder):
        folder.mkdir(parents=True)
        (folder/'CommonEvent.dat').write_bytes(native_common)
        for name in NATIVE_CORE[1:]:
            p=folder/name;p.write_bytes(native_db);p.with_suffix('.project').write_bytes(schema)
        for name in ('Game.dat','TileSetData.dat'):(folder/name).write_bytes(b'Neutral metadata fixture')
    default=home/'Data'/'BasicData';active=home/'Data'/selected
    create(default);create(active)
    core=verify_native_basic(home,selected)
    assert core==active
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    assert set(p.parent for p in candidates(home,'WOLF',selected))=={active}
    assert content_identity(home,h)!=content_identity(home,h,selected)
    side=Path(d)/'locale-private';side.mkdir()
    def new_adapter():
        session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),common={'revision':'neutral'},done=threading.Event())
        return Adapter(session,game,side,h,side/'exchange')
    ad=new_adapter();ad.prepare()
    assert ad.worker['native_basic_mode']=='game_selected_loose' and ad.worker['state']=='index'
    ad.bank=WolfBank(home,side,h,ad.s.opus,ad.wolf_content_id)
    ad.bank.known[('dialogue','Please open the door.')]='Abre la puerta.'
    ad.index()
    target=ad.copy/'Data'/selected/'CommonEvent.dat'
    assert target in ad.docs and ad.live['resource_replacements']>0
    assert ad.worker['native_core_files']==dict.fromkeys(NATIVE_CORE,'parsed')
    assert ad.worker['native_core_unparsed']==0
    assert ad.docs[target].same_structure(ad.docs[target].reopen(target.read_bytes()))
    assert 'Abre la puerta.' in [slot[3] for slot in Resource(target.read_bytes()).slots]
    assert (ad.copy/'Data'/'BasicData'/'CommonEvent.dat').read_bytes()==native_common
    assert (ad.copy/'Game.ini').read_bytes()==cfg
    for p,raw in originals.items():assert p.read_bytes()==raw
    ad.bank.db.close()
    # In-game language choice belongs to the next private launch, not source.
    (ad.copy/'Game.ini').write_bytes(b'[DEFAULT]\nNextBoot_BasicFolder=\n')
    next_ad=new_adapter();next_ad.prepare()
    assert next_ad.wolf_basic_folder=='BasicData' and next_ad.wolf_content_id!=ad.wolf_content_id
    assert ini.read_bytes()==cfg
    # Unsafe, duplicate, missing and unsupported native selections fail closed.
    for value in ('../outside','C:\\outside','a/b','NUL','BasicData_EN.wolf',''):
        raw=f'[DEFAULT]\nNextBoot_BasicFolder={value}\n'.encode()
        ini.write_bytes(raw)
        if not value:
            assert native_basic_folder(home)=='BasicData'
            continue
        try:native_basic_folder(home)
        except ValueError:pass
        else:raise AssertionError('WOLF_BASIC_UNSAFE_ACCEPTED')
    ini.write_bytes(b'[DEFAULT]\nNextBoot_BasicFolder=BasicData_EN\nNextBoot_BasicFolder=BasicData\n')
    try:native_basic_folder(home)
    except ValueError:pass
    else:raise AssertionError('WOLF_BASIC_AMBIGUOUS_ACCEPTED')
    ini.write_bytes(cfg)
    bad=active/'CommonEvent.dat';bad.write_bytes(b'Unknown native format')
    (ad.copy/'Game.ini').write_bytes(cfg)
    blocked=new_adapter();blocked.prepare()
    assert blocked.worker['state']=='unsupported' and blocked.worker['reason']=='WOLF_BASIC_ESTRUCTURA'
    assert bad.read_bytes()==b'Unknown native format'
    # Default game with an unreadable core may still have readable maps; it
    # must show the actual native parse gap rather than "all resolved".
    ini.write_bytes(b'[DEFAULT]\nNextBoot_BasicFolder=\n')
    (ad.copy/'Game.ini').write_bytes(ini.read_bytes())
    bad=default/'CommonEvent.dat';bad.write_bytes(b'Unknown native format')
    partial=new_adapter();partial.prepare()
    partial.bank=WolfBank(home,side,h,partial.s.opus,partial.wolf_content_id)
    partial.index()
    assert partial.worker['native_core_files']['CommonEvent.dat']=='unsupported'
    assert partial.worker['native_core_unparsed']==1
    assert partial.worker['coverage_signals']['native_core_unparsed']==1
    assert partial.worker['coverage_status']=='incomplete_or_unclassified'
    partial.bank.db.close()
    print('WOLF_NATIVE_LOCALE_SELECTION_AND_CORE_GAP_OK',flush=True)

def native_basic_scoped_export_tests(d):
    import copy, threading, types
    from adaptadores import digest
    from wolf_launch import verify_native_basic, NATIVE_CORE
    from wolf_export_runtime import WolfExportAdapter, open_native_database, export_location
    home=Path(d)/'scoped-native-original';home.mkdir()
    game=home/'GamePro.exe';game.write_bytes(b'Neutral locale test launcher')
    h=digest(game);selected='BasicData_EN'
    cfg=f'[DEFAULT]\nNextBoot_BasicFolder={selected}\n'.encode()
    (home/'Game.ini').write_bytes(cfg)
    active=home/'Data'/selected;active.mkdir(parents=True)
    source='Please open the door.'
    known='Abre la puerta.'
    fields=['表示メッセージ','Counter','内部ID']
    evidence={'types':[{'name':'GeneralEv基本情報','fields':[{'name':f} for f in fields],
                        'data':[{'data':[{'name':f,'value':v} for f,v in zip(fields,[source,7,source])]}]}]}
    enc=lambda value:st(value.encode('utf8'))
    db_raw=b'\0W\0\0OLUFM\0'+bytes([194])+u(1)+u(0xfffffffe)+u(0)+u(3)+u(2000)+u(1000)+u(2001)+u(1)+u(7)+enc(source)+enc(source)+bytes([194])
    (active/'CommonEvent.dat').write_bytes(common(144))
    for name in NATIVE_CORE[1:]:
        (active/name).write_bytes(db_raw)
    # .project absent for two DBs; unreadable for one. No schema fabricated.
    (active/'CDataBase.project').write_bytes(b'unknown schema')
    for name in ('Game.dat','TileSetData.dat'):
        (active/name).write_bytes(b'Neutral metadata fixture')
    rootdump=home/'dump'/'db';rootdump.mkdir(parents=True)
    locale=home/'DataTL'/selected/'dump'/'db'
    def write_export(folder, obj):
        folder.mkdir(parents=True,exist_ok=True)
        for name in NATIVE_CORE[1:]:
            (folder/Path(name).with_suffix('.json')).write_text(json.dumps(obj,ensure_ascii=False),'utf8')
    def reject(fn):
        try:fn()
        except (ValueError,IndexError):return
        raise AssertionError('WOLF_LOCALE_PROOF_WEAK')
    # A matching but unscoped dump is not enough.
    write_export(rootdump,evidence)
    assert export_location(home,selected)==(None,'absent')
    reject(lambda:verify_native_basic(home,selected))
    mismatch=copy.deepcopy(evidence)
    mismatch['types'][0]['data'][0]['data'][1]['value']=8
    write_export(locale,mismatch)
    reject(lambda:verify_native_basic(home,selected))
    # A correctly scoped export establishes all three schema proofs.
    write_export(locale,evidence)
    assert verify_native_basic(home,selected)==active
    assert export_location(home,selected)==(locale.parent,'detected')
    # Ambiguous scoped exports are not guessed.
    second=active/'dump'/'db';write_export(second,evidence)
    assert export_location(home,selected)==(None,'ambiguous')
    reject(lambda:verify_native_basic(home,selected))
    shutil.rmtree(second.parent)
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    side=Path(d)/'scoped-native-private';side.mkdir()
    def make_adapter():
        session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),common={'revision':'neutral'},done=threading.Event())
        session.persist=lambda *a:None
        return WolfExportAdapter(session,game,side,h,side/'exchange')
    ad=make_adapter();ad.prepare()
    assert ad.worker['state']=='index'
    assert ad.open_export.folder==locale.parent
    ad.bank=WolfBank(home,side,h,ad.s.opus,ad.wolf_content_id)
    ad.bank.known[('dialogue',source)]=known
    ad.index()
    assert ad.worker['native_core_validation']=='all_parsed'
    assert ad.worker['native_core_files']==dict.fromkeys(NATIVE_CORE,'parsed')
    assert ad.worker['database_export_bound']==3 and ad.worker['native_core_unparsed']==0
    assert ad.worker['disk_verified_resources']==4
    for name in NATIVE_CORE:
        target=ad.copy/'Data'/selected/name
        doc=ad.docs[target]
        reread=doc.reopen(target.read_bytes())
        assert doc.same_structure(reread)
        assert known in [slot[3] for slot in reread.slots]
        if name!='CommonEvent.dat':
            assert reread.export_schema_bound and reread.body.count(source.encode('utf8'))==1
    assert not ad.worker['presentation_verified']
    for path,raw in originals.items():assert path.read_bytes()==raw
    ad.bank.db.close()
    # The exact original schema proof can reopen already translated files.
    # It would be incorrect to require the private Spanish strings to match
    # the English export on the second launch.
    second_ad=make_adapter();second_ad.prepare()
    assert second_ad.worker['state']=='index'
    assert verify_native_basic(home,selected,private=ad.copy)==active
    # A structural/private mutation is still rejected.
    target=ad.copy/'Data'/selected/'DataBase.dat';good=target.read_bytes()
    target.write_bytes(good[:-1])
    reject(lambda:verify_native_basic(home,selected,private=ad.copy))
    target.write_bytes(good)
    assert verify_native_basic(home,selected,private=ad.copy)==active
    # A perfect JSON dump never legitimizes an unknown native header.
    path=active/'DataBase.dat';path.write_bytes(b'Unknown native format')
    reject(lambda:verify_native_basic(home,selected))
    path.write_bytes(db_raw)
    for path,raw in originals.items():assert path.read_bytes()==raw
    print('WOLF_ALL_FOUR_OPEN_CORE_SCOPED_SCHEMA_AND_RELAUNCH_OK',flush=True)

def native_csv_contract_tests(d):
    import copy, threading, types, hashlib
    from wolf_export_runtime import native_csv_contracts
    from wolf_catalog import NativeDatabaseCSV,preview_native_csv,preview_native_csv_replacements,csv_row_spans
    from adaptadores import Adapter, digest
    home=Path(d)/'native-csv-source';basic=home/'Data'/'BasicData';basic.mkdir(parents=True)
    game=home/'GamePro.exe';game.write_bytes(b'Neutral launcher fixture');h=digest(game)
    field_names=['Internal Name','Counter','表示メッセージ','Internal ID']
    source='Please open the door.'
    translated='Abre la puerta, por favor.'
    table={'name':'GeneralEv基本情報','fields':[{'name':f} for f in field_names],
           'data':[{'data':[{'name':f,'value':v} for f,v in zip(field_names,['Key',7,source,'Immutable'])]}]}
    csv_path=home/'Data'/'Localization'/'Messages.csv';csv_path.parent.mkdir()
    csvraw=('"Internal Name","Counter","表示メッセージ","Internal ID",\r\n"Key",7,"'+source+'","Immutable",\r\n').encode('utf8')
    csv_path.write_bytes(csvraw)
    loader=basic/'CommonEvent.dat'
    # Direction and operands were emitted by the official 3.396 editor;
    # this neutral fixture is not a claim of runtime execution.
    rows=[cmd(251,[b'Data/Localization/Messages.csv',b'',b'',b''],[0,0,0,512,1])]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral CSV reference')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    loadraw=b'\0W\0\0OLUFC\0'+bytes([144])+u(1)+e+bytes([144])
    loader.write_bytes(loadraw)
    assert Resource(loadraw).slots.csv_io_refs=={'data/localization/messages.csv'}
    assert Resource(loadraw).slots.csv_input_refs=={'data/localization/messages.csv':{(0,0,1)}}
    export=home/'dump'/'db'/'DataBase.json';export.parent.mkdir(parents=True)
    export.write_text(json.dumps({'types':[table]},ensure_ascii=False),'utf8')
    def reject(fn):
        try:fn()
        except (ValueError,IndexError):return
        raise AssertionError('WOLF_NATIVE_CSV_UNSAFE')
    preview,report=preview_native_csv(table)
    assert preview.source==csvraw
    assert report=={'rows':1,'columns':4,'cells':4,'visible_cells':1,'eligible_single_line':1,
                    'visible_multiline':0,'multiline_rows':0,'csv_bytes':len(csvraw),
                    'structural_verified':True,'runtime_verified':False}
    # Preserve exact typed values, commas, double quotes, accented letters,
    # empty cells, literal controls and multiline rows without inventing
    # the native runtime's newline rules.
    complex_table=copy.deepcopy(table)
    complex_table['data'].append(copy.deepcopy(table['data'][0]))
    complex_table['data'][1]['data'][0]['value']='Second, "key"'
    complex_table['data'][1]['data'][1]['value']=-2147483648
    complex_table['data'][1]['data'][2]['value']='Please, "wait".\nNext line, café.'
    complex_table['data'][1]['data'][3]['value']=''
    original=copy.deepcopy(complex_table)
    preview2,report2=preview_native_csv(complex_table)
    assert complex_table==original and report2['cells']==8 and report2['visible_multiline']==1
    assert report2['multiline_rows']==1 and report2['eligible_single_line']==1
    assert b'"Second, ""key""",-2147483648,' in preview2.source
    rebuilt,n,c=preview2.build(lambda r,t:translated)
    assert n==1 and c==0 and preview2.same_structure(preview2.reopen(rebuilt))
    assert b'"Please, ""wait"".\nNext line, caf' in rebuilt
    for bad in ('row','number','header','zero'):
        wrong=copy.deepcopy(table)
        if bad=='row':wrong['data'][0]['data'].pop()
        elif bad=='number':wrong['data'][0]['data'][1]['value']=1<<32
        elif bad=='header':wrong['fields'][0]['name']='Internal\nName';wrong['data'][0]['data'][0]['name']='Internal\nName'
        else:wrong['data'][0]['data'][0]['value']='Key\0'
        reject(lambda:preview_native_csv(wrong))
    # Preview only: preserve exact physical line breaks and controls in each
    # selected data cell, protect adjacent columns, and validate all cells.
    multi_fixture=copy.deepcopy(complex_table)
    multi_fixture['data'][1]['data'][2]['value']='First, "wait".\\c[1]\r\nNext line.\nLast line.'
    before=copy.deepcopy(multi_fixture)
    target_text='Primero, "espera".\\c[1]\r\nSiguiente línea.\nÚltima línea.'
    raw,verified=preview_native_csv_replacements(multi_fixture,{(0,2):translated,(1,2):target_text})
    assert multi_fixture==before and verified['replaced_cells']==2 and verified['replaced_multiline']==1
    assert verified['structural_verified'] and not verified['runtime_verified']
    cells=csv_row_spans(raw.decode('utf8'))
    assert cells[1][2][2]==translated and cells[2][2][2]==target_text
    assert [c[2] for c in cells[2]][:2]==['Second, "key"','-2147483648']
    assert [c[2] for c in cells[2]][3:]==['','']
    for replacements in (
        {(1,0):'Not an identity'}, {(1,1):'999'}, {(1,3):'Hidden text'},
        {(1,2):target_text.replace('\r\n','\n')},
        {(1,2):target_text.replace('\\c[1]','\\c[2]')},
        {(1,2):target_text.replace('Siguiente línea.','')},
        {(1,2):target_text.replace('Siguiente línea.','@command')},
        {(1,2):target_text.replace('Siguiente línea.','Invalid\0control')},
        {(1,2):target_text.replace('Siguiente línea.','Invalid\tcontrol')},
    ):
        reject(lambda:preview_native_csv_replacements(multi_fixture,replacements))
    print('WOLF_NATIVE_CSV_MULTILINE_PREVIEW_NO_RUNTIME_CLAIM_OK',flush=True)
    print('WOLF_NATIVE_CSV_OPEN_TABLE_PREVIEW_ROUND_TRIP_OK',flush=True)
    doc=NativeDatabaseCSV(csvraw,table)
    assert len(doc.slots)==1 and doc.slots[0][3]==source
    output,n,c=doc.build(lambda r,t:translated)
    assert (n,c)==(1,0) and doc.same_structure(doc.reopen(output))
    assert b'7,"Abre la puerta, por favor.","Immutable",' in output
    assert b'"Key",7,' in output
    reject(lambda:NativeDatabaseCSV(csvraw.replace(b',7,',b',8,'),table))
    reject(lambda:NativeDatabaseCSV(csvraw.replace(b'Immutable',b'Wrong'),table))
    reject(lambda:NativeDatabaseCSV(csvraw.replace(b'Internal ID',b'Counter'),table))
    # A native multiline source is inventoried, but untouched until the
    # runtime's actual CSV parser and multiline rendering are verified.
    multiline_table=copy.deepcopy(table)
    multiline_table['data'][0]['data'][2]['value']='First line.\nSecond line.'
    multiline_raw=csvraw.replace(source.encode(),b'First line.\nSecond line.')
    multi=NativeDatabaseCSV(multiline_raw,multiline_table)
    assert multi.unsupported_multiline==1 and not multi.slots
    assert multi.build(lambda r,t:translated)==(multiline_raw,0,0)
    mismatched=copy.deepcopy(table)
    mismatched['data'][0]['data'][1]['value']='7'
    mismatched['data'].append(copy.deepcopy(table['data'][0]))
    reject(lambda:NativeDatabaseCSV(csvraw+csvraw.split(b'\r\n')[1]+b'\r\n',mismatched))

    worker={}
    assert native_csv_contracts(home,'BasicData',worker)==[] and worker['native_csv_state']=='absent'
    manifest=home/'DataTL'/'native-csv-v1.json';manifest.parent.mkdir()
    contract={'schema':'ia-wolf-native-csv-v1','entries':[{'mode':'input','csv':'Data/Localization/Messages.csv',
            'loader':'Data/BasicData/CommonEvent.dat','loader_sha256':hashlib.sha256(loadraw).hexdigest(),
            'csv_sha256':hashlib.sha256(csvraw).hexdigest(),'database':'DataBase.json','table':0}]}
    def put(obj):
        manifest.write_text(json.dumps(obj),'utf8')
    put(contract)
    assert len(native_csv_contracts(home,'BasicData',worker))==1
    assert worker['native_csv_state']=='declared_resource_verified' and not worker['native_csv_runtime_verified']
    # Additional neutral fixture representing a v3 compressed map page.
    # It proves the parser sees the reference in open maps as well as common
    # events; it does NOT prove WOLF executes this synthetic opcode as import.
    cmdref=cmd(251,[b'Data/Localization/Messages.csv',b'',b'',b''],[0,0,0,512,1],extra=True)
    page=b'y'+u(0)+st(b'')+bytes(47)+u(0)+u(1)+cmdref+u(4)+bytes(4)+b'z'
    event=b'o9\x30\0\0'+u(0)+st(b'Neutral event')+bytes(8)+u(1)+bytes(4)+page+b'p'
    map_body=st(b'Neutral map')+u(0)+u(1)+u(1)+u(1)+u(3)+u(3)+u(0xffffffff)+event+b'f'
    packed=compress(map_body,store_size=False)
    map_raw=bytes(10)+b'WOLFM\0'+u(85)+u(103)+bytes([105])+u(len(map_body))+u(len(packed))+packed
    map_loader=home/'Data'/'MapData'/'Neutral.mps';map_loader.parent.mkdir();map_loader.write_bytes(map_raw)
    assert Resource(map_raw).slots.csv_io_refs=={'data/localization/messages.csv'}
    map_contract=copy.deepcopy(contract)
    map_contract['entries'][0].update(loader='Data/MapData/Neutral.mps',loader_sha256=hashlib.sha256(map_raw).hexdigest())
    put(map_contract)
    assert len(native_csv_contracts(home,'BasicData',worker))==1
    put(contract)

    for key,bad in (('mode','output'),('csv','../outside.csv'),('loader_sha256','0'*64),('csv_sha256','0'*64),('table',1)):
        wrong=copy.deepcopy(contract);wrong['entries'][0][key]=bad;put(wrong)
        assert native_csv_contracts(home,'BasicData',worker)==[] and worker['native_csv_state']=='unverified_contract'
    put(contract)
    # An arbitrary I/O reference or wrong range must not authorize a rewrite,
    # even with a matching path, hash and declared import mode.
    needle=rows[0]
    for operands in ([0,0,0,0,1],[1,0,0,512,1],[0,1,0,512,1],[0,0,0,512,2]):
        wrong_cmd=cmd(251,[b'Data/Localization/Messages.csv',b'',b'',b''],operands)
        wrong_raw=loadraw.replace(needle,wrong_cmd,1)
        assert wrong_raw!=loadraw
        loader.write_bytes(wrong_raw)
        wrong=copy.deepcopy(contract)
        wrong['entries'][0]['loader_sha256']=hashlib.sha256(wrong_raw).hexdigest()
        put(wrong)
        assert native_csv_contracts(home,'BasicData',worker)==[] and worker['native_csv_state']=='unverified_contract'
    loader.write_bytes(loadraw);put(contract)
    print('WOLF_EDITOR_3396_CSV_INPUT_MODE_AND_RANGE_VERIFIED_OK',flush=True)
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    side=Path(d)/'native-csv-private';side.mkdir()
    session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),common={'revision':'neutral'},done=threading.Event())
    ad=Adapter(session,game,side,h,side/'exchange');ad.prepare()
    assert ad.worker['state']=='index'
    ad.bank=WolfBank(home,side,h,ad.s.opus,ad.wolf_content_id)
    ad.bank.known[('dialogue',source)]=translated
    ad.index()
    target=ad.copy/'Data'/'Localization'/'Messages.csv'
    assert target in ad.docs and ad.worker['native_csv_resources']==1
    assert ad.live['resource_replacements']==1 and target.read_bytes()==output
    assert not ad.worker['native_csv_runtime_verified'] and not ad.worker['presentation_verified']
    # Native database import is static. During play the writer must defer it.
    ad.wolf_running=True;ad.dirty.add(target);ad.flush()
    assert target in ad.wolf_deferred and target.read_bytes()==output
    assert (ad.copy/'Data'/'BasicData'/'CommonEvent.dat').read_bytes()==loadraw
    for p,b in originals.items():assert p.read_bytes()==b
    ad.bank.db.close()
    print('WOLF_DECLARED_NATIVE_CSV_EXACT_TABLE_PRIVATE_STATIC_OK',flush=True)


def evtext_family_tests(d):
    # Neutral loose-script fixtures with all six audited filename families.
    # No commercial game text, images or other assets are included.
    import hashlib,threading,types
    from wolf_catalog import catalog_kind
    from wolf_export_runtime import WolfExportAdapter
    home=Path(d).resolve()/'evtext-families'
    events=home/'Data'/'Evtext';events.mkdir(parents=True)
    basic=home/'Data'/'BasicData';basic.mkdir()
    game=home/'Game.exe';game.write_bytes(b'neutral fixture, never executed')
    (basic/'CommonEvent.dat').write_bytes(common(144))
    h=hashlib.sha256(game.read_bytes()).hexdigest()
    names=[f'hev_{i//6:02d}_{1+i%6:02d}h.txt' for i in range(179)]
    names += [f'hev_etc{i}_01h.txt' for i in (1,2)]
    names += [f'{prefix}_{i:03d}h.txt' for prefix in ('hevn','hevt') for i in range(10)]
    names += [f'npcy_{i:03d}.txt' for i in range(30)]
    names += [f'end_{i:02d}h.txt' for i in range(2,8)]
    assert len(names)==len(set(names))==237
    assert catalog_kind(Path('Evtext/000_01.txt'))=='evtext'
    assert catalog_kind(Path('evtext/HEV_00_01H.TXT'))=='evtext'
    for name in ('notes.txt','hev_1_1h.txt','npcy_1.txt','end_00h.txt.exe','hev_00_01h.txt.bak'):
        assert catalog_kind(Path('Evtext')/name) is None
    assert catalog_kind(Path('Other/hev_00_01h.txt')) is None
    assert catalog_kind(Path('Evtext/sub/hev_00_01h.txt')) is None
    raw=('/fin\r\nJordan:\r\nPlease open the window.\r\nPlease wait here.\r\n\r\n/evcg,12/0\r\n// neutral note\r\n').encode('cp932')
    for name in names:(events/name).write_bytes(raw)
    ignored=events/'notes.txt';ignored.write_bytes(b'Neutral documentation, not a script.')
    malformed=events/'hev_99_99h.txt';malformed.write_bytes(b'No recognized command grammar.')
    originals={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    side=Path(d).resolve()/'evtext-private';side.mkdir()
    session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),
                            common={'revision':'neutral'},done=threading.Event())
    session.persist=lambda *args:None
    ad=WolfExportAdapter(session,game,side,h,side/'exchange');ad.prepare()
    assert ad.worker['state']=='index'
    ad.bank=WolfBank(home,side,h,ad.s.opus,ad.wolf_content_id)
    ad.bank.known['dialogue','Please open the window.']='Abre la ventana, por favor.'
    ad.bank.known['dialogue','Please wait here.']='Espera aqui, por favor.'
    ad.index()
    assert ad.worker['external_catalog_files']==237 and ad.worker['external_catalog_slots']==474,ad.worker
    private=ad.copy/'Data'/'Evtext'
    for name in names:
        source=events/name;target=private/name
        assert catalog_kind(source.relative_to(home/'Data'))=='evtext'
        assert target in ad.docs and ad.ready[target]==(2,0),name
        doc=ExternalCatalog(raw,'evtext')
        changed=target.read_bytes()
        assert doc.same_structure(doc.reopen(changed))
        assert b'Abre la ventana, por favor.' in changed and b'Espera aqui, por favor.' in changed
        assert b'Jordan:\r\n' in changed and b'/evcg,12/0\r\n// neutral note\r\n' in changed
    assert ad.worker['skip_reasons'].get('CATALOGO_EVENTO')==1
    assert (private/ignored.name).read_bytes()==originals[ignored]
    assert (private/malformed.name).read_bytes()==originals[malformed]
    assert all(p.read_bytes()==b for p,b in originals.items())
    assert opening_slots(Path('Evtext/hev_00_01h.txt'),ExternalCatalog(raw,'evtext'))
    assert not opening_slots(Path('Evtext/hev_21_01h.txt'),ExternalCatalog(raw,'evtext'))
    assert not ad.worker['presentation_verified']
    ad.bank.db.close()
    print('WOLF_EVTEXT_237_SIX_FAMILIES_PRIVATE_WRITE_AND_GRAMMAR_OK',flush=True)


def evtext_page_priority_tests(d):
    from wolf_export_runtime import WolfExportAdapter,evtext_queue,evtext_focus
    from wolf_launch import startup_mode,preparation_budget
    import hashlib,threading,types
    raw=b'/fin\r\nLook, the trail is here:\r\nThen walk beside the river.\r\n\r\nJordan:\r\nPlease open the window.\r\nPlease wait by the gate.\r\n'
    doc=ExternalCatalog(raw,'evtext')
    assert len(doc.slots)==4
    words={'Look, the trail is here:':'Mira el sendero:', 'Then walk beside the river.':'Luego camina junto al rio.',
           'Please open the window.':'Abre la ventana, por favor.', 'Please wait by the gate.':'Espera junto a la puerta.'}
    def lookup(role,text):return words.get(text,text)
    lookup.needs_translation=lambda role,text: True
    localized,n,c=doc.build(lookup)
    assert n==4 and c==0 and doc.actor_collision_adjusted==1
    assert b'Mira el sendero -\r\n' in localized and b'Jordan:\r\n' in localized
    assert doc.same_structure(doc.reopen(localized))
    # Lack of one page line preserves that page, but not unrelated pages.
    words.pop('Then walk beside the river.')
    localized,n,c=doc.build(lookup)
    assert n==2 and b'Look, the trail is here:' in localized and b'Abre la ventana' in localized
    # Verified catalog only; the selected target must already be indexed.
    root=Path(d).resolve()/'evtext-pages'
    events=root/'Data'/'Evtext';events.mkdir(parents=True)
    basic=root/'Data'/'BasicData';basic.mkdir()
    (basic/'CommonEvent.dat').write_bytes(common(144))
    game=root/'Game.exe';game.write_bytes(b'neutral fixture, never executed')
    scripts={'hev_00_01h.txt':b'/fin\r\nJordan:\r\nOpen the red door.\r\nClose the red door.\r\n',
             'hev_23_01h.txt':b'/fin\r\nJordan:\r\nFind the blue book.\r\nRead the blue book.\r\n',
             'npcy_001.txt':b'/fin\r\nJordan:\r\nWalk past the station.\r\nWait for the train.\r\n'}
    for name,data in scripts.items():(events/name).write_bytes(data)
    source={p:p.read_bytes() for p in root.rglob('*') if p.is_file()}
    side=Path(d).resolve()/'evtext-page-private';side.mkdir()
    session=types.SimpleNamespace(slug='WOLF',worker={},live={},opus=collections.defaultdict(int),
                            common={'revision':'neutral'},done=threading.Event())
    session.persist=lambda *args:None
    sha=hashlib.sha256(game.read_bytes()).hexdigest()
    ad=WolfExportAdapter(session,game,side,sha,side/'exchange');ad.prepare()
    (side/'wolf-focus.txt').write_text('hev_23_01h.txt','ascii')
    ad.bank=WolfBank(root,side,sha,ad.s.opus,ad.wolf_content_id);ad.native_warm_launch=True;ad.index()
    focus=ad.copy/'Data'/'Evtext'/'hev_23_01h.txt'
    assert ad.evtext_focus_target==focus and ad.worker['evtext_focus_active']
    keys=[('dialogue','Find the blue book.'),('dialogue','Read the blue book.')]
    assert list(ad.pending)[:2]==keys and ad.wolf_policy=='evtext',list(ad.pending)[:2]
    assert ad.worker['evtext_focus_pending']==2
    assert startup_mode(ad.wolf_policy,len(ad.pending),0)=='evtext'
    assert preparation_budget('evtext',True)==15
    assert preparation_budget('opening',True)==15 and preparation_budget('cached',True)==0
    ad.bank.known[keys[0]]='Encuentra el libro azul.'
    ad.dirty.add(focus);ad.flush()
    assert focus.read_bytes()==scripts[focus.name]
    ad.bank.known[keys[1]]='Lee el libro azul.'
    ad.dirty.add(focus);ad.flush();ad.evtext_report(force=True)
    assert b'Encuentra el libro azul.\r\nLee el libro azul.' in focus.read_bytes()
    assert ad.worker['evtext_focus_pending']==0 and ad.worker['evtext_focus_applied']==2
    assert all(p.read_bytes()==data for p,data in source.items())
    (side/'wolf-focus.txt').write_text('../hev_23_01h.txt','ascii')
    assert evtext_focus(side,ad.docs) is None
    (side/'wolf-focus.txt').unlink()
    # No manual focus: native opening priority remains bounded; remaining
    # Evtext keys are grouped per file rather than round robin.
    order,by_file=evtext_queue(ad.pending,ad.slots,ad.docs,(),None)
    assert order[:2]==[('dialogue','Open the red door.'),('dialogue','Close the red door.')]
    assert set(order)==set(ad.pending)
    ad.bank.db.close()
    print('WOLF_EVTEXT_PAGE_PRIORITY_15S_COLLISION_SAFE_PRIVATE_OK',flush=True)


def evtext_auto_priority_tests(d):
    import hashlib
    from wolf_export_runtime import (choose_evtext_focus,evtext_queue,evtext_move_to_front,
         EVTEXT_REPRO_FOCUS,evtext_accept_observation,evtext_read_hint)
    from wolf_runtime import scene_names
    root=Path(d).resolve()/'evtext-auto';root.mkdir()
    side=root/'private';side.mkdir()
    a=side/'Data'/'Evtext'/'hev_00_01h.txt'
    b=side/'Data'/'Evtext'/'hev_23_01h.txt'
    docs={a:ExternalCatalog(b'/fin\r\nJordan:\r\nOpen the window.\r\n','evtext'),
          b:ExternalCatalog(b'/fin\r\nJordan:\r\nRead the blue book.\r\nWait by the gate.\r\n','evtext')}
    k1=('dialogue','Open the window.')
    k2=('dialogue','Read the blue book.')
    k3=('dialogue','Wait by the gate.')
    keys={k1:[a],k2:[b],k3:[b]};pending=[k1,k2,k3]
    sha='1'*64;identity='2'*64
    profile=(sha,identity);EVTEXT_REPRO_FOCUS[profile]=(b.name,hashlib.sha256(docs[b].source).hexdigest())
    try:
        target,source=choose_evtext_focus(side,docs,sha,identity,keys,pending)
        assert target==b and source=='verified_profile'
        order,_=evtext_queue(pending,keys,docs,(),target)
        assert order==[k2,k3,k1] and len(set(order))==3
        assert choose_evtext_focus(side,docs,'3'*64,identity,keys,pending)==(None,'automatic_order')
        assert choose_evtext_focus(side,docs,sha,'3'*64,keys,pending)==(None,'automatic_order')
        assert choose_evtext_focus(side,docs,sha,identity,keys,[k1])==(None,'automatic_order')
        wrong=dict(docs);wrong[b]=ExternalCatalog(b'/fin\r\nPlease open the gate.\r\n','evtext')
        assert choose_evtext_focus(side,wrong,sha,identity,keys,pending)==(None,'automatic_order')
        (side/'wolf-focus.txt').write_text(a.name,'ascii')
        assert choose_evtext_focus(side,docs,sha,identity,keys,pending)==(a,'manual')
        (side/'wolf-focus.txt').unlink()
    finally:EVTEXT_REPRO_FOCUS.pop(profile,None)
    hint=dict(schema='ia-wolf-evtext-active-v1',game=sha,content=identity,name=b.name,source=hashlib.sha256(docs[b].source).hexdigest())
    state=side/'wolf-evtext-active-v1.json';state.write_text(json.dumps(hint),'utf8')
    assert choose_evtext_focus(side,docs,sha,identity,keys,pending)==(b,'observed_previous')
    hint['source']='0'*64;state.write_text(json.dumps(hint),'utf8')
    assert evtext_read_hint(side,docs,sha,identity) is None
    allowed={a.name,b.name}
    assert scene_names(b'Data/Evtext/HEV_23_01H.TXT\0',allowed)=={b.name}
    assert scene_names('Data\\Evtext\\hev_00_01h.txt'.encode('utf-16-le')+b'\0\0',allowed)=={a.name}
    assert scene_names(b'Other/NotEvtext/hev_23_01h.txt\0 Evtext/hev_00_01h.txt.bak\0 Evtext/foreign.txt\0',allowed)==set()
    assert scene_names(b'Data/Evtext/hev_00_01h.txt\0 Data/Evtext/hev_23_01h.txt\0',allowed)==allowed
    last,accepted=evtext_accept_observation((None,0),'resident_path',b.name)
    assert accepted is None
    last,accepted=evtext_accept_observation(last,'resident_path',b.name)
    assert accepted==b.name
    last,accepted=evtext_accept_observation(last,'ambiguous',None)
    assert accepted is None and last==(None,0)
    _,accepted=evtext_accept_observation(last,'open_file',a.name)
    assert accepted==a.name
    assert evtext_move_to_front(pending,[k2,k3],{},set())==[k2,k3,k1]
    assert evtext_move_to_front(pending,[k2,k3],{k2:'known'},set())==[k3,k1,k2]
    if os.name=='nt':
        import sys,time
        from wolf_runtime import scene_observation
        a.parent.mkdir(parents=True);a.write_bytes(docs[a].source)
        ready=root/'observer-ready'
        child=subprocess.Popen([sys.executable,'-c',
            'import sys,time,pathlib; f=open(sys.argv[1],"rb"); pathlib.Path(sys.argv[2]).touch(); time.sleep(20)',
            str(a),str(ready)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+5
            while not ready.exists() and child.poll() is None and time.monotonic()<deadline:time.sleep(.05)
            assert ready.exists(),'neutral observation fixture did not start'
            observation=('unavailable',None)
            for _ in range(3):
                observation=scene_observation(child.pid,Path(sys.executable),[a],seconds=1.2)
                if observation[1]:break
            if observation[1]:
                assert observation[1]==a.name and observation[0] in ('open_file','resident_path')
                print('WOLF_EVTEXT_OBSERVER_REAL_NEUTRAL_OK',observation[0],flush=True)
            else:print('WOLF_EVTEXT_OBSERVER_REAL_NEUTRAL_UNCONFIRMED',observation[0],flush=True)
        finally:
            child.terminate();child.wait(timeout=5)
    print('WOLF_EVTEXT_AUTOMATIC_PROFILE_OBSERVATION_QUEUE_OK',flush=True)


def native_bare_e_menu_tests(d):
    from wolf_bank import parts,english_residual
    from wolf_text import MENU_SHAPES,VISUAL_LOCAL_SHAPES,bound_menu_groups
    import hashlib
    stats=collections.defaultdict(int);bank=WolfBank(d,d,'neutral-bare-e',stats)
    # Bare E is a separate native message control, never a language word.
    assert ESCAPE.findall(r'\ENow, look. \E[1] \Effect[2] \c[0]')==[r'\E',r'\E[1]',r'\Effect[2]',r'\c[0]']
    assert list(parts(r"\ENow, open the window."))==[(False,r'\E'),(True,'Now, open the window.')]
    assert english_residual("Now, open the window.","Now, abre la ventana.")
    assert english_residual("About time to begin.","About es hora de comenzar.")
    assert not english_residual("Now, open the window.","Ahora, abre la ventana.")
    old='Now, open the window.'
    bank.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(bank.key('dialogue',old),'Ahora, abre la ventana.'))
    assert ('dialogue',old) in bank.segments('dialogue',r'\E'+old)
    assert bank.lookup('dialogue',r'\E'+old)==r'\EAhora, abre la ventana.'
    assert bank.lookup('choice',r'\f[20]Take a Bath')==r'\f[20]Bañarse'
    # A color-coded term must be translated between controls, not used as
    # an unclassified capitalized name.
    for src,dst in [('You can restore','Puedes recuperar'),('by resting.','descansando.')]:
        bank.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(bank.key('dialogue',src),dst))
    picture=r'\EYou can restore \c[2]Energy\c[0] by resting.'
    out=bank.lookup('dialogue',picture)
    assert out!=picture and 'Energía' in out and ESCAPE.findall(out)==ESCAPE.findall(picture)
    # Neutral local menu variables, literal assignment, display, comparison.
    rows=[(122,(1600005,0),[b'Talk']),(122,(1600005,0),[b'Wait']),
          (122,(1600006,0),[b'Search']),
          (102,(2,),[br'\cself[5]',br'\cself[6]']),
          (112,(2,1600005,1600005),[b'Talk',b'Wait',b'',b'']),
          (103,(),[b'Immutable note'])]
    shape=[(op,args,0,len(fields),0,0) for op,args,fields in rows]
    fingerprint=hashlib.sha256(repr(shape).encode('utf8')).hexdigest()
    def event(n,r):
        return b'\x8e'+u(n)+bytes(11)+st(b'Neutral')+u(len(r))+b''.join(cmd(op,fields,args) for op,args,fields in r)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    raw=b'\0W\0\0OLUFC\0\x90'+u(246)+b''.join(event(i,rows if i==245 else []) for i in range(246))+b'\x90'
    assert Resource(raw).counts['variable_choice']==0
    VISUAL_LOCAL_SHAPES.add(fingerprint)
    try:
        observed=Resource(raw)
        assert observed.counts['variable_choice']==1
        assert any(v=='Search' and r=='choice' for _,_,r,v in observed.slots)
        assert not any(v=='Talk' and r=='choice' for _,_,r,v in observed.slots)
    finally:VISUAL_LOCAL_SHAPES.remove(fingerprint)
    assert database_role('目標テキスト','目標')=='dialogue'
    assert database_role('目標テキスト','期限')=='dialogue'
    assert database_role('探索ふきだし','開始')=='dialogue'
    assert database_role('探索ふきだし','内部ID') is None
    assert database_role('状態設定','回復時の文章[(人名)～]')=='dialogue'
    MENU_SHAPES.add(fingerprint)
    try:
        doc=Resource(raw);assert doc.counts['variable_choice']==5 and len(doc.slots.menu_groups)==2
        def loc(mapping):return lambda role,text:mapping.get(text,text)
        a,n,_=doc.build(loc({'Talk':'Hablar','Search':'Buscar'}))
        assert n==1 and b'Talk' in a and b'Hablar' not in a and b'Buscar' in a
        a,n,_=doc.build(loc({'Talk':'Igual','Wait':'Igual','Search':'Buscar'}))
        assert n==1 and b'Igual' not in a
        a,n,_=doc.build(loc({'Talk':'Hablar','Wait':'Esperar','Search':'Buscar'}))
        reread=doc.reopen(a)
        assert n==5 and doc.same_structure(reread) and b'Immutable note' in a
        assert a.count(b'Hablar')==2 and a.count(b'Esperar')==2 and a.count(b'Buscar')==1
        assert doc.menu_groups_applied==2 and doc.menu_groups_pending==0
        # Unknown use or unmatched comparison must block the variable.
        z=[(op,args,0,[(i*100+j,i*100+j+1,v) for j,v in enumerate(fields)],0,0) for i,(op,args,fields) in enumerate(rows)]
        assert len(bound_menu_groups(z,'utf8'))==2
        z.append((250,(1600005,),0,[],0,0));assert [g for g,_ in bound_menu_groups(z,'utf8')]==[6]
    finally:MENU_SHAPES.remove(fingerprint)
    bank.close()
    print('WOLF_BARE_E_CONTROL_AND_BOUND_MENU_ATOMIC_OK',flush=True)


def native_startup_tests(d):
    from wolf_native_startup import append_event,csv_cmd,table_plan,row_digest,exact_table_rows
    from wolf_catalog import preview_native_csv,preview_native_csv_replacements
    import copy
    # Neutral empty map with full tile stream, both ordinary and compressed.
    head=b'\0'*10+b'WOLFM\0'+u(85)
    payload=st(b'Neutral')+u(0)+u(4)+u(4)+u(0)+bytes(4*4*3*4)+b'f'
    z=compress(payload,store_size=False)
    maps=[head+u(100)+b'\x66'+payload,head+u(101)+b'\x67'+u(len(payload))+u(len(z))+z]
    prefix='Data/IaWolfNativeV2/'+'a'*32+'/test.csv'
    for raw in maps:
        proposed=append_event(raw,[csv_cmd(0,0,3,prefix,True),csv_cmd(0,1,1,prefix)],trigger=2)
        doc=Resource(proposed)
        assert doc.counts['map_events']==1 and doc.slots.csv_input_refs=={prefix.casefold():{(0,1,1)}}
        assert not doc.slots and Resource(raw).counts['map_events']==0
        try:append_event(raw[:-1],[csv_cmd(0,0,1,prefix)],trigger=2)
        except ValueError:pass
        else:raise AssertionError('truncated map accepted')
    fields=['Key','Counter','表示メッセージ','Other']
    before=['Open the door.','Do not modify.','Please wait.\r\nTry again.']
    table={'name':'NeutralEv基本情報','fields':[{'name':f} for f in fields],
           'data':[{'data':[{'name':f,'value':v} for f,v in zip(fields,[str(i),i,txt,'Immutable'])]} for i,txt in enumerate(before)]}
    tr={before[0]:'Abre la puerta.',before[2]:'Espera, por favor.\r\nInténtalo otra vez.'}
    class Memory:
        def lookup(self,role,text):return tr.get(text,text)
    original=copy.deepcopy(table)
    baseline,_=preview_native_csv(table)
    ranges,cells,expected=table_plan(table,baseline.source,Memory())
    assert [(start,num) for start,num,_ in ranges]==[(0,1),(2,1)] and cells==2 and table==original
    translated,_=preview_native_csv_replacements(table,{(0,2):tr[before[0]],(2,2):tr[before[2]]})
    assert row_digest(translated)==expected
    try:table_plan(table,baseline.source.replace(b'Immutable',b'Other',1),Memory())
    except ValueError:pass
    else:raise AssertionError('mismatched native snapshot accepted')
    # Same native int32 bits may be signed in WOLF CSV but unsigned in a
    # typed export. All other cells, including stringified numbers, stay exact.
    unsigned=copy.deepcopy(table)
    signed=copy.deepcopy(table)
    for i,v in enumerate((4294967295,2147483648,2147483647)):
        unsigned['data'][i]['data'][1]['value']=v
        signed['data'][i]['data'][1]['value']=v-(1<<32) if v>=(1<<31) else v
        unsigned['data'][i]['data'][3]['value']=signed['data'][i]['data'][3]['value']='4294967295'
    unsigned_original=copy.deepcopy(unsigned)
    actual,_=preview_native_csv(signed)
    normalized,proof,count=exact_table_rows(unsigned,b'\xef\xbb\xbf'+actual.source)
    assert normalized==signed and count==2 and unsigned==unsigned_original
    info={}
    pieces,changed,expected=table_plan(unsigned,b'\xef\xbb\xbf'+actual.source,Memory(),info)
    assert info==dict(signed32_equivalences=2,aligned_cells=12,eligible_cells=3)
    assert changed==2 and unsigned==unsigned_original
    complete,_=preview_native_csv_replacements(signed,{(0,2):tr[before[0]],(2,2):tr[before[2]]})
    assert row_digest(complete)==expected
    from wolf_catalog import csv_row_spans
    for first,number,raw in pieces:
        values=[[v for _,_,v in row] for row in csv_row_spans(raw.decode('utf8'))][1:]
        for row,got in enumerate(values,first):
            assert got[1]==str(signed['data'][row]['data'][1]['value']) and got[3]=='4294967295'
    for corrupted in (actual.source.replace(b',-1,',b',-2,',1),actual.source.replace(b'"4294967295"',b'"-1"',1)):
        try:table_plan(unsigned,corrupted,Memory())
        except ValueError:pass
        else:raise AssertionError('Non-equivalent integer or text accepted')
    # A fragmented table must not silently stop at the original 120 ranges.
    fragmented=copy.deepcopy(table);fragmented['data']=[]
    for i in range(245):
        value='Open the door.' if i%2==0 else 'Do not modify.'
        fragmented['data'].append({'data':[{'name':f,'value':v} for f,v in zip(fields,[str(i),-i,value,'Immutable'])]})
    baseline,_=preview_native_csv(fragmented)
    pieces,changed,expected=table_plan(fragmented,baseline.source,Memory())
    assert changed==123 and len(pieces)<=120
    for start,number,raw in pieces:
        values=[[v for _,_,v in row] for row in csv_row_spans(raw.decode('utf8'))][1:]
        assert len(values)==number
        for i,got in enumerate(values,start):
            assert got[:2]==[str(i),str(-i)] and got[3]=='Immutable'
            assert got[2]==('Abre la puerta.' if i%2==0 else 'Do not modify.')
    complete,_=preview_native_csv_replacements(fragmented,{(i,2):'Abre la puerta.' for i in range(0,245,2)})
    assert row_digest(complete)==expected
    print('WOLF_NATIVE_STARTUP_SIGNED32_AND_COMPLETE_RANGES_OK',flush=True)
    print('WOLF_NATIVE_STARTUP_MAP_AND_EXACT_SNAPSHOT_OK',flush=True)

def isolated_test_run():
    # Each regression process gets its own recovery vault. On Windows,
    # LOCALAPPDATA otherwise persists SQLite rows across CI runs.
    previous=os.environ.get('LOCALAPPDATA')
    with tempfile.TemporaryDirectory(prefix='wolf-neutral-localappdata-') as root:
        os.environ['LOCALAPPDATA']=root
        try:
            run()
        finally:
            if previous is None:os.environ.pop('LOCALAPPDATA',None)
            else:os.environ['LOCALAPPDATA']=previous
    print('WOLF433_ISOLATED_TEST_VAULT_OK',flush=True)

if __name__=='__main__':isolated_test_run()

