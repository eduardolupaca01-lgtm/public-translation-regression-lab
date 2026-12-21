"""Datos neutrales, un solo juego de prueba, y F10 cerrado por defecto."""
from pathlib import Path
import os,sys,subprocess,json,time,struct,hashlib,re
from wolf_text import Resource
from regiones import Locale
def u(n):return struct.pack('<I',n)
def string(s):return u(len(s)+1)+s+b'\0'
def command(n,*fields):return b'\x01'+u(n)+bytes([0,len(fields)])+b''.join(string(t) for t in fields)+b'\0'
def sample():
    prefix=bytes(10)+b'WOLFM\0'+u(85)+u(100)+b'f'+string(b'')+u(0)+u(1)*3+bytes(12)
    event=b'o'+u(12345)+u(1)+string(b'name')+u(0)*2+u(1)+u(0)
    page=b'y'+u(0)+string(b'')+bytes(51)+u(4)
    return prefix+event+page+command(101,b'Please open the door.')+command(102,b'Continue',b'Go back')+command(103,b'Continue')+command(101,br'run(a) \V[2]')+u(3)+bytes(3)+b'zpf'
def check():
    from memoria import Bank
    import tempfile,collections,lz4.block
    with tempfile.TemporaryDirectory() as td:
        b=Bank(td,td,'x',collections.defaultdict(int))
        assert b.lookup('dialogue',"What's your name?")=='¿Cómo te llamas?'
        assert b.lookup('choice',r'\C[2]Continue\C[0]')==r'\C[2]Continuar\C[0]'
        assert b.lookup('dialogue','[Tomoya]\nContinue')=='[Tomoya]\nContinuar'
        for text in ['if(x)','<tag>',r'\cself[1]','$player','%d','{name}','@1','x.js','goto Help','function test()','Set a = 3']:
            assert b.lookup('dialogue',text)==text
        raw=sample()
        block=lz4.block.compress(raw[25:],store_size=False)
        for src in (raw,raw[:20]+u(101)+b'g'+u(len(raw)-25)+u(len(block))+block):
            result,n,c=Resource(src).build(b.lookup)
            assert c==n==2 and Resource(result).body.count(b'Continue')==1
            for bad in (src[:-1],src+b'\0',b'X'+src[1:]):
                try:Resource(bad)
                except ValueError:continue
                raise AssertionError('TRUNCADO')
        src=b'{"speaker":"Continue","script":{"text":"Continue"},"options":["Continue","Go back"],"key":2,"id":"Continue","callback":"Continue"}'
        result,n,c=Locale(src).build(b.lookup)
        assert n==c==2 and result==src.replace(b'["Continue","Go back"]',b'["Continuar","Volver"]')
        b.close()
def test_bakin_profiles():
    from bakin_inicio import PROFILES, recognize, CONFIG,make_config
    from bakin_texto import LABELS, valid_visible, expansion_limit
    # Probar las combinaciones reales de PE/CLR, no inferir la arquitectura
    # del reproductor por el ejecutable que lo inicia.
    from bakin_probe import managed_arch,runtime_architecture
    def image(machine=0x14c,magic=0x10b,flags=1,clr=4):
        return dict(machine=machine,pe_magic=magic,clr_flags=flags,refs={'mscorlib':(clr,0,0,0)})
    anycpu=image();x86=image(flags=3);prefer32=image(flags=0x20003);x64=image(0x8664,0x20b)
    assert managed_arch(anycpu)=='anycpu'
    assert managed_arch(x86,True)=='x86'
    assert managed_arch(prefer32,True)=='x86' and managed_arch(prefer32) is None
    for launcher in (x64,x86,prefer32,anycpu):
        for player in (x64,x86,prefer32,anycpu):
            runtime=managed_arch(player,True)
            target=x64 if runtime in ('x64','anycpu') else x86
            info,reason=runtime_architecture(player,target,anycpu,launcher)
            assert info and not reason,(info,reason)
            assert info['player_arch']==managed_arch(target)
    assert runtime_architecture(x64,x86,anycpu,prefer32)[1]=='BAKIN_BIBLIOTECA_ARQUITECTURA'
    assert runtime_architecture(x86,x64,anycpu,prefer32)[1]=='BAKIN_BIBLIOTECA_ARQUITECTURA'
    assert runtime_architecture(x64,x64,x86,prefer32)[1]=='BAKIN_BIBLIOTECA_ARQUITECTURA'
    assert runtime_architecture(x64,x64,anycpu,image(flags=0x10))[1]=='BAKIN_LANZADOR_ARQUITECTURA'
    assert runtime_architecture(x64,x64,anycpu,image(clr=2))[0]['launcher_arch']=='anycpu'
    assert runtime_architecture(image(0x8664,0x20b,clr=2),x64,anycpu,prefer32)[1]=='BAKIN_CLR_NO_COMPATIBLE'
    print('BAKIN_ARQUITECTURAS_CLR_X86_X64_ANYCPU_OK',flush=True)
    assert {p['version'] for p in PROFILES.values()}=={'2.6.0.4','2.7.0.4'}
    assert {p['lang'] for p in PROFILES.values()}=={'en','ja'}
    for launcher,profile in PROFILES.items():
        files=dict(profile['files'])
        fake=lambda path:files[path.name]
        result,reason=recognize(Path('data'),launcher,fake)
        assert result==profile and reason=='' and profile['config']==CONFIG
        for name,initial in tuple(files.items()):
            files[name]='0'*64
            assert recognize(Path('data'),launcher,fake)==(None,'BAKIN_COMPONENTE_DISTINTO_'+name)
            files[name]=initial
        assert recognize(Path('data'),'0'*64,fake)==(None,'BAKIN_EDICION_NO_VERIFICADA')
        # No admitir un conjunto mixto de bibliotecas 2.6/2.7.
        other=next(x for x in PROFILES.values() if x is not profile)
        for name in files:assert files[name]!=other['files'][name]
        files['common.dll']=other['files']['common.dll']
        assert recognize(Path('data'),launcher,fake)[0] is None
    asm="IA.Bakin.Managed, Version=1.0.0.0, Culture=neutral, PublicKeyToken=0000000000000000"
    for config in (b'<configuration></configuration>',b'<configuration><runtime /></configuration>',b'<configuration><runtime></runtime></configuration>'):
        active=make_config(config,asm)
        assert active.count(b'appDomainManagerType')==1
    assert LABELS['はじめから']=='Nueva partida' and LABELS['はい']=='Sí' and LABELS['いいえ']=='No'
    assert valid_visible('図書館へ行きます。','Voy a ir a la biblioteca del pueblo.')
    assert expansion_limit('日本語の文章'*20,50)>expansion_limit('a'*120,50)
    print('BAKIN_PERFILES_2_6_2_7_RECHAZO_VARIANTES_JA_OK',flush=True)

def test_native_dictionary(tool):
    import threading,tempfile,types,collections
    from adaptadores import atom,safe,digest
    from bakin_dic import DictionarySession,permitted,dump
    from memoria import Bank
    assert not any(permitted(t) for t in ['Go','a=2','return value',r'Hello \V[3]','Tomoya: Message here','file.js','<tag>','{count}'])
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td);data=folder/'data';data.mkdir()
        stub=folder/'Contract.cs'
        code=Path(__file__).with_name('Consulta.cs').read_text(encoding='utf8')
        code=code[code.index('namespace Yukar.Common.Rom'):code.index('namespace Neutral')]
        stub.write_text('using System.Collections.Generic;\n'+code+'''
namespace Yukar.Common {
 using Script=Yukar.Common.Rom.Script;
 public class Catalog {
  public static bool sEngineMode;
  public Catalog(bool ignored){}
  Script s=new Script();
  public void load(System.IO.Stream f,int rule,bool ignore){
    s.commands.Add(new Script.Command(Script.Command.FuncType.MESSAGE,new Script.StringAttr("Where is the door?")));
    s.commands.Add(new Script.Command(Script.Command.FuncType.CHOICES,new Script.IntAttr{value=2},new Script.StringAttr("Go back"),new Script.StringAttr("Stay here")));
    s.commands.Add(new Script.Command(Script.Command.FuncType.OTHER,new Script.StringAttr("Stay here")));
  }
  public List<Script> getFilteredItemList<T>() {return new List<Script>{s};}
 }
}''',encoding='utf8')
        subprocess.run([str(tool),'/nologo','/target:library','/out:'+str(data/'common.dll'),str(stub)],check=True)
        fake=types.SimpleNamespace(home=folder,side=folder,sha='demo',worker={},live={},exchange=folder,
             s=types.SimpleNamespace(done=threading.Event(),session={'player_ready':True}),game=folder/'Juego.exe')
        import bakin_dic
        old=bakin_dic.COMMON
        # Solo el módulo sin empaquetar de la prueba utiliza esta biblioteca de muestra.
        bakin_dic.COMMON=digest(data/'common.dll')
        try:
            ad=DictionarySession(fake,digest,safe,atom)
            env={};assert ad.launch(env)[1:]==['/Dic'] and env['TEMP']==env['TMP']
            target=ad.ready/'test';target.mkdir()
            (target/'Script.rbr').write_bytes(b'sample')
            assert ad.locate()==target and ad.place(target)
            dic=(target/'dic.txt').read_text(encoding='utf8')
            assert "What's your name?\t¿Cómo te llamas?" in dic
            assert not ad.place(target) and (target/'dic.txt').read_text(encoding='utf8')==dic
            rows=ad.scan(target)
            assert sorted(rows)==sorted([('choice','Go back'),('dialogue','Where is the door?')]),(rows,ad.worker)
            ad.data['Where is the door?']='¿Dónde está la puerta?';ad.persist()
            another=DictionarySession(fake,digest,safe,atom)
            assert '¿Dónde está la puerta?' in another.payload.decode('utf8')
            print('DICCIONARIO_TEMPORAL_CATALOGO_Y_REAPERTURA_OK',flush=True)
        finally:bakin_dic.COMMON=old

def test_managed(tool):
    """Mismo adaptador, varias versiones y arquitecturas de lanzamiento."""
    for version,launcher_platform,player_platform in (
        ('1.13.0.0','x64','x64'),
        ('2.4.0.3','anycpu32bitpreferred','x64'),
        ('1.0.0.0','x86','x86'),
    ):
        _test_managed(tool,version,launcher_platform,player_platform)

def _test_managed(tool,version,launcher_platform,player_platform):
    """Comprueba el arranque CLR real, opciones y segunda escena neutral."""
    print('BAKIN_PRUEBA_CLR',version,launcher_platform,player_platform,flush=True)
    import tempfile,base64
    from bakin_inicio import Activation,DLL,POINTER,sha,runtime_manifest
    from adaptadores import digest,atom,safe
    here=Path(__file__).parent
    with tempfile.TemporaryDirectory() as td:
        path=Path(td);game=path/'game';data=game/'data';data.mkdir(parents=True)
        side=path/'local';side.mkdir()
        exchange=path/'exchange';exchange.mkdir()
        (exchange/'ia-session-v3').touch()
        import shutil
        shutil.copyfile(here/'IA.Bakin.Harmony.dll',exchange/'IA.Bakin.Harmony.dll')
        def b64(t):return base64.b64encode(t.encode('utf8')).decode('ascii')
        cache={('dialogue','The bus leaves at noon.'):'El autobús sale al mediodía.',
               ('choice','Visit the museum'):'Visitar el museo',('choice','Visit the garden'):'Visitar el jardín',('choice','やめる'):'Para.',
               ('dialogue','図書館はどこですか？'):'¿Dónde está la biblioteca?',('name','山田 太郎'):'Yamada Tarou',
               ('dialogue','明日は図書館で町の歴史を調べてから友達に会いに行きます。'):'Hola.',('layout','調査進行度'):'Período de investigación',('layout','攻撃＋50'):'Ataque+50',('layout','　命中＋45'):' Precisión+45'}
        (exchange/'presentation-cache').write_text(''.join('K\t'+hashlib.sha256((('n3/opus-4.8-dialogue/' if r=='dialogue' and len(src.strip())>=12 and __import__('re').search(r'[ぁ-ヿ一-鿿]',src) else 'n3/opus-4.6/')+r+'\0'+src).encode()).hexdigest()+'\t'+b64(dst)+'\n' for (r,src),dst in cache.items())+''.join('D\t'+b64(src)+'\t'+b64(dst)+'\n' for src,dst in [('はい','Sí'),('いいえ','No'),('通常','Normal'),('記憶する','Recordar'),('速い','Rápido'),('主人公','Protagonista'),('夜','Noche'),('探索進行度','Avance de exploración'),('エリア[平原]へ','Ir a zona [Llanura]')])+'C\t'+b64('やめる')+'\t'+b64('Cancelar')+'\n'+''.join(tag+'\t'+b64(k)+'\t'+b64(v)+'\n' for tag,k,v in [('U1','回','vez'),('UN','回','veces'),('U1','人','persona'),('UN','人','personas')]),encoding='ascii')
        exe=data/'bakinplayer.exe' ;launcher=game/'Launcher.exe'
        common=data/'common.dll';engine=data/'bakinengine.dll'
        ver=path/'Version.cs';ver.write_text('[assembly:System.Reflection.AssemblyVersion("'+version+'")]',encoding='ascii')
        subprocess.run([str(tool),'/nologo','/target:library','/out:'+str(common),str(here/'BakinCommonPrueba.cs'),str(ver)],check=True)
        subprocess.run([str(tool),'/nologo','/target:library','/platform:'+player_platform,'/out:'+str(engine),'/r:'+str(common),str(here/'BakinEnginePrueba.cs'),str(ver)],check=True)
        # El lanzador no tiene referencias a las bibliotecas del motor.
        wrapper=version=='1.0.0.0'
        candidate=game/('NeutralWrapper.exe' if wrapper else 'bakinplayer_launcher.exe')
        launcher_ver=path/'LauncherVersion.cs'
        launcher_ver.write_text('[assembly:System.Reflection.AssemblyVersion("9.0.0.0")]',encoding='ascii')
        subprocess.run([str(tool),'/nologo','/target:exe','/platform:'+launcher_platform,'/out:'+str(candidate),
            '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',str(here/'BakinLauncherPrueba.cs'),str(launcher_ver if wrapper else ver)],check=True);candidate.rename(launcher)
        subprocess.run([str(tool),'/nologo','/target:exe','/platform:'+player_platform,'/out:'+str(exe),'/r:'+str(common),'/r:'+str(engine),str(here/'BakinHostPrueba.cs'),str(ver)],check=True)
        cfg=b'\xef\xbb\xbf<?xml version="1.0" encoding="utf-8"?>\r\n<configuration><startup><supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.6.2" /></startup><runtime> </runtime></configuration>'
        cfgpath=Path(str(exe)+'.config');cfgpath.write_bytes(cfg)
        initial=digest(exe)
        from bakin_inicio import recognize
        from zipfile import ZipFile,ZIP_DEFLATED
        pak=data/'bakinplayer.pak'
        with ZipFile(pak,'w',ZIP_DEFLATED) as z:z.write(exe,'bakinplayer.exe')
        dynamic,why=recognize(data,digest(launcher),digest,launcher)
        assert dynamic and dynamic['version']==version and dynamic['mode']=='contrato',(dynamic,why)
        assert dynamic['launcher_arch']==('x86' if launcher_platform=='anycpu32bitpreferred' else launcher_platform)
        assert dynamic['player_arch']==player_platform and dynamic['engine_arch']==player_platform and dynamic['common_arch']=='anycpu'
        assert dynamic['player_source']=='archivo'
        if wrapper:
            assert dynamic['launcher_kind']=='wrapper_clr' and dynamic['launcher_version']=='9.0.0.0'
        with ZipFile(pak,'w') as z:z.writestr('bakinplayer.exe',b'invalid')
        assert recognize(data,digest(launcher),digest,launcher)[1]=='BAKIN_PAK_REPRODUCTOR_DISTINTO'
        if version=='1.13.0.0':
            # El lanzador PE nativo no se ejecuta: basta comprobar que
            # no bloquea el contrato de un reproductor independiente.
            native=game/'NativeWrapper.exe'
            shutil.copyfile(Path(os.environ['SystemRoot'])/'System32'/'where.exe',native)
            pak.write_bytes(b'opaque archive')
            native_profile,why=recognize(data,digest(native),digest,native)
            assert native_profile and native_profile['pak_kind']=='opaco' and not why,(native_profile,why)
            detail={}
            without=common.with_suffix('.bak');common.rename(without)
            try:
                assert recognize(data,digest(launcher),digest,launcher,diagnostic=detail)[1]=='BAKIN_COMPONENTE_AUSENTE_common.dll'
                assert detail['phase']=='common.dll'
            finally:without.rename(common)
        with ZipFile(pak,'w',ZIP_DEFLATED) as z:
            z.write(exe,'bakinplayer.exe')
            z.writestr('readme.txt','Neutral archive')
        packed=version=='2.4.0.3'
        if packed:exe.unlink()
        dynamic,why=recognize(data,digest(launcher),digest,launcher)
        assert dynamic and not why,(dynamic,why)
        assert dynamic['player_source']==('pak' if packed else 'archivo') and dynamic['player_sha']==initial
        assert ('bakinplayer.exe' in dynamic['files'])!=packed
        if wrapper:
            cfgpath.unlink()
            dynamic,why=recognize(data,digest(launcher),digest,launcher)
            assert dynamic and dynamic['config'] is None and dynamic['config_source']=='temporal',(dynamic,why)
        print('BAKIN_CONTRATO_LANZADOR_INDEPENDIENTE_PAK_Y_DIAGNOSTICO_OK',flush=True)
        activation=Activation(game,side,digest,atom,safe,dynamic['config'])
        env=os.environ.copy()
        for k in ('IA_BAKIN_SESSION','APPDOMAIN_MANAGER_ASM','APPDOMAIN_MANAGER_TYPE'):env.pop(k,None)
        manifest=runtime_manifest(dynamic)
        if version=='1.13.0.0':
            atom(exchange/'runtime-manifest',manifest.replace(initial.encode('ascii'),b'0'*64))
            (exchange/'expect-runtime-reject').touch()
            activation.begin(exchange)
            try:
                subprocess.run([str(launcher)],cwd=game,env=env,check=True,timeout=20)
                assert (exchange/'bridge-error').read_text()=='REPRODUCTOR_HUELLA_NO_VERIFICADA'
                assert not (exchange/'bridge-pid').exists()
            finally:
                activation.recover()
                (exchange/'expect-runtime-reject').unlink()
                (exchange/'bridge-error').unlink(missing_ok=True)
            print('BAKIN_REPRODUCTOR_HUELLA_RECHAZO_EN_CLR_OK',flush=True)
        atom(exchange/'runtime-manifest',manifest)
        activation.begin(exchange)
        path=exchange
        trans={'Please open the door.':'Por favor, abre la puerta.','Continue':'Continuar','Go back':'Volver',
            'Where is the door?':'¿Dónde está la puerta?','Stay here':'Quedarse aquí','Close the window.':'Cierra la ventana.','Wait here':'Espera aquí',
            r'\NPL[Alex]Please close the door.':r'\NPL[Alex]Por favor, cierra la puerta.',
            'Welcome to the village.':'Bienvenido al pueblo.','Village map':'Mapa del pueblo','Options':'Opciones','Keyboard Bindings':'Teclado',
            'Do you really want to quit the game?':'¿Seguro que quieres salir del juego?','Yes':'Sí','No':'No','The train arrives soon.':'El tren llega pronto.',
            'The next station is near the bridge.':'La próxima estación está cerca del puente.',
            'The librarian knows all the old stories of the town.':'El bibliotecario conoce todas las historias antiguas del pueblo.',
            'The library opens every morning and has books about the local history and the nearby mountains.':'La biblioteca abre cada mañana y tiene libros sobre la historia local y las montañas cercanas.',
            'Shared control':'Control compartido','The next ferry leaves at sunset.':'El próximo ferry sale al atardecer.','Visit the library':'Visitar la biblioteca',
            '明日は図書館へ行きます。':'Mañana iré a la biblioteca.', '公園へ行く':'Ir al parque','調査進行度':'El progreso de la investigación.','明日は図書館で町の歴史を調べてから友達に会いに行きます。':'Mañana investigaré la historia del pueblo en la biblioteca y después iré a ver a mis amigos.'}
        p=subprocess.Popen([str(launcher)],cwd=game,env=env)
        rows=set();acks=set();sent=set();unchanged=set();visualacks=set();ahead=set()
        def enc(t):return base64.b64encode(t.encode('utf8')).decode('ascii')
        try:
            restored=False
            for _ in range(350):
                if not restored and (path/'bridge-boot').exists():
                    activation.restore_config();restored=True
                    assert (not cfgpath.exists()) if wrapper else (cfgpath.read_bytes()==cfg)
                if (path/'requests').is_file():
                    allrows=(path/'requests').read_text('ascii')+'\n'+((path/'foreground-requests').read_text('ascii') if (path/'foreground-requests').is_file() else '')
                    for line in allrows.splitlines():
                        a=line.split('\t')
                        if len(a)==4 and a[0] in ('P','Q','V','F'):
                            k,role,src=a[1:];word=base64.b64decode(src).decode('utf8')
                            if word in trans or word not in trans.values():rows.add(word)
                            if a[0]=="P":ahead.add(word)
                            if word in trans and k not in sent:
                                with (path/'answers').open('a',encoding='ascii',newline='') as f:f.write(k+'\t'+src+'\t'+enc(trans[word])+'\n')
                                sent.add(k)
                                if trans[word]==word:unchanged.add(word)
                        if len(a)==2 and a[0]=='A':acks.add(a[1])
                        if len(a)==2 and a[0]=='VA':visualacks.add(a[1])
                if p.poll() is not None:break
                time.sleep(.1)
            assert p.poll()==0 and rows==set(trans) and len(acks)==len(trans)-10 and "The next station is near the bridge." in ahead and visualacks and unchanged=={"No"} and (path/'result').is_file(),(p.poll(),rows,len(acks),len(visualacks),(path/'bridge-error').read_text() if (path/'bridge-error').is_file() else 'sin error', (path/'bridge-boot').read_text() if (path/'bridge-boot').is_file() else 'sin arranque', (path/'host-start').read_text() if (path/'host-start').is_file() else 'sin host')
            assert restored and (path/'bridge-contract').read_text()=='BASE_CATALOGO:common;SCRIPT:common'
            assert int((path/'bridge-attach').read_text())>=4 and 'PROG\t' in (path/'requests').read_text()
            print((path/'result').read_text(),flush=True)
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=5)
            activation.recover()
            assert ((not cfgpath.exists()) if wrapper else cfgpath.read_bytes()==cfg) and digest(exe)==initial and not (data/DLL).exists() and not (data/POINTER).exists() and not activation.journal.exists()
            print('LANZADOR_REPRODUCTOR_CONFIG_RESTAURADA_OK',flush=True)

def test_bakin_text(root):
    import tempfile
    from bakin_texto import BakinBank,protected
    from collections import defaultdict
    with tempfile.TemporaryDirectory() as td:
        stats=defaultdict(int);b=BakinBank(Path(root),Path(td),'test-bakin',stats)
        try:
            cases=[("dialogue",r"\NPL[Alex]Please open the door."),("dialogue",r"\NPR[Sam]Welcome to the village.\v[Village Count]"),
                   ("dialogue","The village has 2000 inhabitants."),("layout","Keyboard Bindings"),("layout",r"Body: \v[Player Body]"),
                   ("glossary","Do you really want to quit the game?"),("choice","Yes"),
                   ("dialogue",r"\NPL[アキ]明日は図書館に行きます。"),("choice","公園へ行く"),("layout","はじめから"),("choice","はい")]
            b.infer([k for r,t in cases for k in b.segments(r,t)])
            for role,raw in cases:
                dst=b.lookup(role,raw)
                assert dst!=raw,(raw,dst)
                assert [s for a,s in protected(raw) if not a]==[s for a,s in protected(dst) if not a],(raw,dst)
            assert b.lookup("layout","Keyboard Bindings")=="Teclado"
            assert b.lookup("layout",r"Body: \v[Player Body]")==r"Cuerpo: \v[Player Body]"
            assert b.lookup("choice","Yes")=="Sí"
            assert b.lookup("choice","エリア[平原]へ")=="Ir a zona [Llanura]"
            assert b.lookup("layout","夜")=="Noche"
            assert b.lookup("choice","やめる")=="Cancelar"
            assert b.lookup("dialogue",r"\v[夜]")==r"\v[夜]"
            assert b.lookup("choice","はい")=="Sí" and b.lookup("choice","いいえ")=="No"
            assert b.lookup("layout","はじめから")=="Nueva partida" and b.lookup("layout","続きから")=="Continuar"
            assert b.lookup("glossary","本当にゲームを終了しますか")=="¿Seguro que quieres salir del juego?"
            assert b.lookup("dialogue",r"\NPL[アキ]明日は図書館に行きます。").startswith(r"\NPL[アキ]") and "ja" in b.models
            assert not b.segments("dialogue",r"Hello \v[unterminated")
            assert not b.segments("dialogue","function changeState")
            # Una sesión nueva debe servir exactamente la memoria anterior sin cargar OPUS.
            with __import__('contextlib').closing(BakinBank(Path(root),Path(td),'test-bakin',defaultdict(int))) as cached:
                assert cached.lookup("dialogue","The village has 2000 inhabitants.")!= "The village has 2000 inhabitants."
                assert not cached.models and cached.stats['cached']>0
            from bakin_texto import romaji,JP
            assert romaji("山田 太郎")=="Yamada Tarou" and romaji("矢葺 ナオ")=="Yabuki Nao" and romaji("Ya葺 Nao")=="Yabuki Nao"
            assert b.lookup("dialogue","主人公¿Qué pasa contigo?")=="Protagonista, ¿Qué pasa contigo?"
            extra=[("layout","種別:Armas"),("layout","攻撃＋50　命中＋45"),("choice","買う（-５万円）"),("layout","給与 日給3万円"),("dialogue","Bienvenido.\n今日は図書館へ行きます。"),("layout","鉄の剣")]
            b.infer([k for r,t in extra for k in b.segments(r,t)])
            for r,t in extra:
                v=b.lookup(r,t)
                assert v!=t and not JP.search(v),(t,v)
            assert b.lookup("layout","種別:Armas")=="Tipo:Armas"
            assert "50.000 yenes" in b.lookup("choice","買う（-５万円）")
            assert "30.000 yenes" in b.lookup("layout","給与 日給3万円")
            assert b.lookup("dialogue","Bienvenido.\n今日は図書館へ行きます。").startswith("Bienvenido.\n")
            assert b.lookup("name","山田 太郎")=="Yamada Tarou"
            fragment="また、公式ホームページでは"
            paragraph=fragment+"\n最新情報を確認できます。"
            grouped=b.segments("dialogue",paragraph)
            assert grouped==[("dialogue",fragment+" 最新情報を確認できます。")]
            b.infer(b.segments("dialogue",fragment)+grouped)
            for src in (fragment,paragraph):
                tr=b.lookup("dialogue",src)
                assert tr!=src and not JP.search(tr) and "oficial" in tr and tr.count("\n")==src.count("\n"),(src,tr)
            # Regresión de párrafo real, sin texto del juego de terceros.
            real=['最近の話題は隣の部屋に住む\n"山田（やまだ） タロウ"と仲良くなったこと','探索を続けると\nクエストの進行度が上昇します']
            for source in real:
                b.infer(b.segments('dialogue',source))
                result=b.lookup('dialogue',source)
                assert result!=source and not JP.search(result) and result.count('\n')==source.count('\n'),(source,result)
            for separator in (r"\n",r"\n ","\n ","\r\n"):
                source=real[0].replace("\n",separator)
                b.infer(b.segments("dialogue",source))
                tr=b.lookup("dialogue",source)
                assert tr!=source and not JP.search(tr) and "Yamada Tarou" in tr,(source,tr)
                assert [t for a,t in protected(source) if not a]==[t for a,t in protected(tr) if not a]
            assert b.lookup("layout","0人")=="0 personas"
            assert b.lookup("layout","０回")=="0 veces"
            assert b.lookup("name","山田 太郎（29）")=="Yamada Tarou (29)"
            assert b.lookup("layout","山田 太郎（29）")=="Yamada Tarou (29)"
            assert b.lookup("layout","進行度:1")=="Progreso: 1"
            # OPUS real: un compuesto sin partícula se rechazaba como periodo.
            b.infer(b.segments("layout","調査進行度:2"))
            progress=b.lookup("layout","調査進行度:2")
            assert progress!="調査進行度:2" and not JP.search(progress) and progress.endswith(": 2"),progress
            assert b.lookup("layout","調査進行度:3")==progress[:-1]+"3"
            long_ja="明日は図書館で町の歴史を調べてから友達に会いに行きます。"
            b.db.execute("INSERT OR REPLACE INTO traduccion VALUES (?,?)",(b.key("dialogue",long_ja),"Hola."))
            b.db.commit()
            b.infer(b.segments("dialogue",long_ja))
            recovered=b.lookup("dialogue",long_ja)
            assert recovered!=long_ja and not JP.search(recovered) and len(recovered.split())>3,recovered
            assert 'Yamada Tarou' in b.lookup('dialogue',real[0])
            assert re.search(r'progres|avance|grado|nivel',b.lookup('dialogue',real[1]),re.I)
            print("BAKIN_FORMATO_NOMBRES_VARIABLES_MENU_OPUS_OK",flush=True)
        finally:b.close()

def test_space():
    from bakin_espacio import cleanup
    from adaptadores import digest,safe
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        home=Path(td).resolve();side=home/'IA Traductora/.local/Bakin';side.mkdir(parents=True)
        game=home/'game.exe';game.write_bytes(b'original')
        sha=digest(game)
        (home/'data').mkdir();(home/'data/pack').write_bytes(b'x'*500)
        copy=side.parent/('bakin-juego-'+sha[:16]);(copy/'data').mkdir(parents=True)
        (copy/'.ia-copia-3').write_text(sha);(copy/game.name).write_bytes(game.read_bytes())
        (copy/'data/pack').write_bytes(b'x'*500);(copy/'data/save').write_bytes(b'PROGRESO')
        old=side.parent/'anterior-Bakin-prueba';(old/'engine/models').mkdir(parents=True)
        (side/'engine/models').mkdir(parents=True)
        (old/'engine/models/model.bin').write_bytes(b'weights')
        (side/'engine/models/model.bin').write_bytes(b'weights')
        worker=old/'engine/IATraductora.exe';worker.write_bytes(b'worker')
        launcher=old/'lanzador-previo.bak';launcher.write_bytes(b'launcher')
        (old/'recibo-previo.bak').write_text(json.dumps(dict(game_sha256=sha,motor='RPG Bakin',worker_sha256=digest(worker),launcher_sha256=digest(launcher))))
        (old/('memoria-3-'+sha+'.sqlite')).write_bytes(b'cache')
        freed,kept=cleanup(home,side,game,sha,digest,safe)
        assert freed>500 and kept==1 and not copy.exists() and not old.exists(),(freed,kept,copy.exists(),old.exists(),[p.relative_to(side).as_posix() for p in side.rglob('*')])
        assert (side/'respaldo-recuperable/partidas-y-archivos/data/save').read_bytes()==b'PROGRESO'
        assert (home/'data/pack').read_bytes()==b'x'*500 and game.read_bytes()==b'original'
        assert (side/('memoria-3-'+sha+'.sqlite')).read_bytes()==b'cache'
        assert cleanup(home,side,game,sha,digest,safe)==(0,0)
        print('ESPACIO_DUPLICADOS_Y_PARTIDAS_CONSERVADAS_OK',flush=True)

def prepare():
    check()
    tool=Path(os.environ['SystemRoot'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
    test_bakin_profiles()
    test_native_dictionary(tool)
    test_managed(tool)
    test_space()
    exe=Path(os.environ['RUNNER_TEMP'])/'Consulta.exe'
    subprocess.run([str(tool),'/nologo','/target:winexe','/out:'+str(exe),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll',str(Path(__file__).with_name('Consulta.cs')),str(Path(__file__).with_name('IATraductoraBakin.cs'))],check=True)
    return str(exe)
def demo(launcher,slug):
    import win32api,win32gui as gui,win32process
    game=launcher.parent
    if slug=='WOLF':
        folder=game/'Data/MapData';folder.mkdir(parents=True,exist_ok=True)
        (folder/'test.mps').write_bytes(sample())
    if slug=='JavaScript':
        (game/'messages.json').write_text('{"dialogue":"Please open the door.","choices":["Continue","Go back"],"script":"go()"}',encoding='utf8')
    side=game/'IA Traductora'/'.local'/slug
    main=game/'Muestra prueba.exe'
    sha=hashlib.sha256(main.read_bytes()).hexdigest()
    profile={'Bakin':'RPG Bakin','WOLF':'WOLF RPG','JavaScript':'JavaScript'}[slug]
    worker=side/'engine'/'IATraductora.exe'
    if slug=='Bakin':test_bakin_text(worker.parent)
    def read(k):
        try:return json.loads((side/(k+'.json')).read_bytes())
        except Exception:return {}
    pre=subprocess.run([str(worker),'--preparar',main.name,sha,profile],cwd=worker.parent,timeout=90)
    assert not pre.returncode,(read('worker'),read('session'))
    proc=subprocess.Popen([str(launcher)],cwd=game)
    def until(fn,n=40):
        for _ in range(n*10):
            if fn():return
            if proc.poll() is not None:break
            time.sleep(.1)
        raise AssertionError(['PLAZO',slug,proc.poll(),read('session'),read('live'),read('worker'),read('opus')])
    def mine():
        h=gui.GetForegroundWindow()
        return h and gui.GetWindowText(h)=='DialogSample ES' and win32process.GetWindowThreadProcessId(h)[1]==read('session').get('pid')
    def f10():
        win32api.keybd_event(121,0,0,0);time.sleep(.18);win32api.keybd_event(121,0,2,0);time.sleep(.25)
    try:
        until(lambda:mine() and read('session').get('window_ready'),55)
        if slug=='WOLF':
            # The neutral reader uses the compact Spanish label 'Seguir'.
            source=Resource(sample())
            translated=Resource((side/'juego'/'Data/MapData/test.mps').read_bytes())
            assert source.same_structure(translated)
            assert [s[3] for s in translated.slots if s[2]=='choice']==['Seguir','Volver']
            assert translated.slots[0][3]!=source.slots[0][3] and translated.slots[-1][3]==source.slots[-1][3]
            assert read('worker').get('prelaunch_applied')==3
            assert not read('live').get('overlay_visible')
        until(lambda:read('live').get('badge_visible') and not read('live')['panel_visible'],6)
        badge=gui.FindWindow('IA_Lectura_F10',None)
        x1,y1,x2,y2=gui.GetWindowRect(badge)
        assert x2-x1<245 and y2-y1==24,(slug,gui.GetWindowRect(badge))
        if slug=='Bakin':
            from pantalla import render
            img,_=render("IA Traductora | Bakin | F10",200,80,14,True,True)
            assert img.getpixel((1,12))==(185,107,240) and img.getpixel((195,12))==(33,22,46)
        assert not any(gui.FindWindow('IA_Lectura_'+t,None) for t in ('Texto','Texto1','Texto2'))
        f10();until(lambda:read('live')['panel_visible'] and not read('live').get('badge_visible'),6)
        assert mine()
        f10();until(lambda:read('live').get('f10')==2 and not read('live')['panel_visible'] and read('live').get('badge_visible'),6)
        if slug=='Bakin':until(lambda:read('live')['native_replacements']==3 and read('live')['native_choices']==2)
        else:until(lambda:read('live')['resource_replacements']==3 and read('live')['resource_choices']==2)
        print('NATIVO_MUESTRA_OK',slug,read('live'),read('opus'),flush=True)
    finally:
        # Clean only the neutral fixture owned by this specific test session,
        # even if translation failed and its title never changed to ES.
        pid=read('session').get('pid')
        def close_owned(h,_):
            if gui.GetWindowText(h) in ('DialogSample','DialogSample ES') and win32process.GetWindowThreadProcessId(h)[1]==pid:
                gui.PostMessage(h,16,0,0)
            return True
        gui.EnumWindows(close_owned,None)
        try:proc.wait(timeout=12)
        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=5)
    assert read('session')['state']=='exited'
    if slug=='WOLF':assert (game/'Data/MapData/test.mps').read_bytes()==sample()
    if slug=='JavaScript':assert 'Continue' in (game/'messages.json').read_text()
if __name__=='__main__':demo(Path(sys.argv[1]),sys.argv[2])

