"""Neutral structural, safety and layout regressions; no commercial game assets."""
import collections,struct,tempfile,errno,shutil,subprocess,os,zipfile,json
from pathlib import Path
from wolf_text import Resource,compatible,ESCAPE,Reader,Slots,commands,database_role,translation_role
from wolf_archive import obtain,apply_export,verify,legacy_aliases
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
    body=u(1)+e+bytes([{144:144,147:146,143:143}[marker]])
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
    session=TestSession();window=PreparationWindow(session)
    try:
        limit=time.monotonic()+8
        while not session.session and time.monotonic()<limit:time.sleep(.1)
        assert session.session.get('preparation_ui_ready') and not session.session.get('preparation_ui_error'),session.session
    finally:window.close()
    assert not window.thread.is_alive()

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
def start_tests(d):
    calls=[]
    clock=[0.]
    def wait(v):clock[0]+=v
    def action():
        calls.append(1)
        if len(calls)<3:raise PermissionError(errno.EACCES,'sharing')
        return 'ok'
    assert retry_start(action,clock=lambda:clock[0],sleep=wait)=='ok' and len(calls)==3
    locks=[]
    def lock(f,release):
        locks.append(release)
        if len(locks)==1:raise PermissionError(errno.EACCES,'sharing')
    with session_lock(Path(d)/'neutral.lock',locking=lock,seconds=1):assert locks==[False,False]
    assert locks[-1] is True
    assert startup_mode('auto',8532,12464)=='full'
    assert startup_mode('auto',2000,12464)=='full'
    assert startup_mode('auto',8001,0)=='full'
    assert startup_mode('full',99999,123)=='full'
    assert startup_mode('30s',1,0)=='30s'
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
def run():
    with tempfile.TemporaryDirectory() as d:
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
        assert database_role('ゲーム内テキスト','Language2')=='choice'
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
        packed_tests(d);start_tests(d);alias_tests(d);real_provider_smoke(d);prep_window_smoke()
    print('WOLF422_TYPED_DATABASE_CUSTOM_CHOICES_LEGACY_PATHS_AND_FULL_PREPARATION_OK')
if __name__=='__main__':run()
