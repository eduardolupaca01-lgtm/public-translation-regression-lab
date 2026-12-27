"""Neutral regression fixtures. No game content in tests."""
import unittest,tempfile,hashlib,sys,io
from pathlib import Path
from kag import parse,apply,encode,decode,valid_target
from xp3 import index,script,write_patch
from resources import Catalog
from visual import region_lines
from winlaunch import clean_environment

class Worker:
    def lookup(self,s):return {'Welcome, friend.':'Bienvenido, amigo.','Explore':'Explorar','Go home':'Volver a casa','A peaceful morning.':'Una manana tranquila.'}.get(s)
    def add(self,*a,**kw):pass

class Tests(unittest.TestCase):
    def test_kag_tags_and_commands(self):
        s='; keep\n*start\n@name text=Alice\nWelcome, friend.[p]\n[link target=*next]Explore[endlink]\n@button graphic="menu.png" target=*end\n[iscript]\nvar a = "Code";\n[endscript]\n[macro name=test]\nGo home\n[endmacro]\n'
        spans,g=parse(s);self.assertEqual([x.text for x in spans],['Welcome, friend.','Explore'])
        self.assertEqual(g,{'menu.png'})
        t,n,c=apply(s,spans,Worker().lookup)
        self.assertEqual((n,c),(2,1));self.assertIn('[link target=*next]Explorar[endlink]',t)
        self.assertIn('@name text=Alice',t);self.assertIn('var a = "Code";',t);self.assertIn('Go home\n[endmacro]',t)
        self.assertEqual(decode(encode(t)),t)
    def test_quotes_and_injection(self):
        s='[link exp="array[1]" target=*label]Go home[endlink]\n[broken'
        spans,_=parse(s);self.assertEqual(len(spans),1)
        self.assertFalse(valid_target('Go home','[jump target=*evil]'));self.assertFalse(valid_target('Go home','hello\n@jump'))
        self.assertEqual(apply(s,spans,lambda _: '[jump]')[0],s)
    def test_patch_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'patch.xp3';write_patch(p,[('scene.ks',b'Text')])
            rows,other=index(p);self.assertFalse(other);self.assertEqual(script(p,rows[0]),b'Text')
    def test_copy_native(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'game';root.mkdir();side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
            (root/'scenario').mkdir();src=root/'scenario'/'intro.ks';src.write_bytes(b'Welcome, friend.[p]\n[link target=*next]Explore[endlink]')
            (root/'game.exe').write_bytes(b'neutral executable fixture')
            original=src.read_bytes();c=Catalog(root);self.assertEqual(len(c.scenes),1)
            cp=c.clone(side);r=c.prepare(cp,Worker());self.assertEqual(r['fragmentos'],2);self.assertEqual(r['opciones'],1)
            self.assertEqual(src.read_bytes(),original);self.assertIn('Explorar',decode((cp/'scenario'/'intro.ks').read_bytes()))
            self.assertEqual(cp,c.clone(side))
    def test_signed_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'data.xp3.sig').write_bytes(b'signed fixture');(p/'scene.ks').write_text('Welcome, friend.')
            c=Catalog(p);self.assertTrue(c.signed);self.assertFalse(c.scenes)
    def test_ordinary_xp3_native(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'game';root.mkdir();side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
            p=root/'data.xp3';write_patch(p,[('Initialize.tjs',b'Storages.addAutoPath("patch.xp3>");'),('intro.ks',b'Welcome, friend.[p]')])
            before=p.read_bytes();c=Catalog(root);self.assertTrue(c.patch_enabled);self.assertEqual(len(c.scenes),1)
            cp=c.clone(side);r=c.prepare(cp,Worker());self.assertEqual(r['guiones_patch'],1)
            self.assertEqual(p.read_bytes(),before)
            rows,_=index(cp/'patch.xp3');self.assertIn('Bienvenido',decode(script(cp/'patch.xp3',rows[0])))
            c.prepare(cp,Worker())
            self.assertEqual(p.read_bytes(),before)
    def test_ocr_regions(self):
        rows=[{'text':'Go home','x':45,'y':100,'w':100,'h':20},{'text':'https://invalid','x':1,'y':1,'w':30,'h':12},{'text':'Explore','x':500,'y':100,'w':200,'h':20}]
        self.assertEqual(region_lines(rows,600,400),[('Go home',45,100,100,20)])
    def test_graphic_menu_word_boxes(self):
        from visual import ui_label,scale_rows
        from PIL import Image
        words=[{'text':t,'x':x,'y':20,'w':w,'h':12} for t,x,w in [('SAVE',10,30),('LOAD',47,30),('CONFIG',84,45),('SKIP',136,25)]]
        row={'text':'SAVE LOAD CONFIG SKIP','x':10,'y':20,'w':151,'h':12,'words':words}
        lines=region_lines([row],200,80)
        self.assertEqual([x[0] for x in lines],['SAVE','LOAD','CONFIG','SKIP'])
        self.assertEqual(scale_rows([row],2,2)[0]['words'][0]['x'],5)
    def test_option_display_catalog_readonly(self):
        from option_catalog import labels_from_display_tables,option_key
        s='var labels = ["", "1", "Explore the forest", "2", "Return home", "99", ""];\ndrawText(10, 5, labels[index+1], 0xffffff);'
        self.assertEqual(labels_from_display_tables(s),{'Explore the forest','Return home'})
        self.assertFalse(labels_from_display_tables(s.replace('drawText','jump')))
        self.assertEqual(option_key("Let's continue..."),option_key("Let’s continue"))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'plugin_ks';p.mkdir();f=p/'display.ks';f.write_text(s)
            before=f.read_bytes();c=Catalog(root,prefetch_only=True)
            self.assertEqual(len(c.option_labels),2);self.assertEqual(f.read_bytes(),before)
    def test_native_custom_menu_draw_only(self):
        from native import transformed
        text='[iscript]\nvar labels = ["", "1", "Explore the forest", "2", "Return home", "99", ""];\nclass Choice {\nfunction paint() {\n drawText(10, 5, labels[index+1], 0xffffff);\n if (labels[index] == 1) jump();\n}\n}\n[endscript]'
        new,mp,n=transformed(text,True)
        self.assertEqual(set(mp.values()),{'Explore the forest','Return home'})
        self.assertEqual(n,2)
        self.assertEqual(new.replace('global.IA24Display(labels[index+1])','labels[index+1]'),text)
        self.assertEqual(transformed(text.replace('drawText','jump'),True)[0],text.replace('drawText','jump'))
    def test_graphic_three_states_preserve_alpha_and_geometry(self):
        from graphic24 import paint_strip,key
        from PIL import Image,ImageDraw
        im=Image.new('RGBA',(900,60),(30,40,60,255));d=ImageDraw.Draw(im)
        for state in range(3):
            d.rectangle((state*300+70,19,state*300+230,40),fill=(220,220,220,240))
        before=im.tobytes();out=paint_strip(im,[(70,19,160,22)],'Explorar')
        self.assertIsNotNone(out)
        self.assertEqual(out.size,im.size)
        self.assertEqual(out.getchannel('A').tobytes(),im.getchannel('A').tobytes())
        self.assertEqual(im.tobytes(),before)
        for state in range(3):
            self.assertNotEqual(out.crop((state*300+70,19,state*300+230,40)).tobytes(),im.crop((state*300+70,19,state*300+230,40)).tobytes())
            self.assertEqual(out.getpixel((state*300+2,2)),im.getpixel((state*300+2,2)))
        self.assertIsNone(key('../asset.png'));self.assertIsNone(key('menu.ks'))
    def test_locale_parameter_roundtrip(self):
        from locale_compat import profile_config
        from xml.etree import ElementTree as ET
        from subprocess import list2cmdline
        args=['-startup=E:/Long game folder/Nueva carpeta/IA Traductora/boot.tjs','-value=O"Brien & <test>','-name=日本語','-debugwin=no']
        xml=profile_config(args)
        value=ET.fromstring(xml).findtext('.//Parameter')
        self.assertEqual(value,list2cmdline(args))
        self.assertTrue(value.startswith('"-startup=E:/Long game folder/Nueva carpeta/IA Traductora/boot.tjs"'))
        with self.assertRaises(ValueError):profile_config(['-example=\nfoo'])
    def test_parser_profile_strict(self):
        from parser11 import supports_startup
        raw='-startup'.encode('utf-16le')+b'"name":"startup","value":"startup.tjs"'
        p=dict(signed=True,has_xp3=True)
        self.assertTrue(supports_startup(p,raw))
        for k in ('signed','has_xp3'):self.assertFalse(supports_startup({**p,k:False},raw))
        self.assertFalse(supports_startup({**p,'native_verified':True},raw))
        self.assertFalse(supports_startup(p,raw[:-5]))
    def test_parser_ipc_display_only(self):
        from native import Session
        with tempfile.TemporaryDirectory() as d:
            s=Session(Path(d),Worker())
            try:
                self.assertTrue(s.startup_arg().startswith('-startup='))
                folder=s.path/'text'
                cases=[('0','Welcome, friend.','Bienvenido, amigo.'),('1','Explore','Explorar'),('0','Explore','~'),('0','@voice file=hello','~'),('0','[jump target=*x]','~')]
                for i,(choice,txt,want) in enumerate(cases,1):
                    req=folder/('r%d.rq'%i)
                    req.write_bytes(encode(choice+'\r\n'+txt+'\r\nEND'))
                    s.step()
                    self.assertEqual(decode(req.with_suffix('.txt').read_bytes()),want)
                self.assertEqual(s.response_count,2)
                self.assertFalse(s.diagnostics()['handshake'])
                self.assertFalse(s.diagnostics().get('applied',0))
            finally:s.close()
    def test_direct_late_responses_and_rich_controls(self):
        from native import Session
        from parser11 import render_parts
        class Later:
            targets={};calls=[]
            def lookup(self,source):return self.targets.get(source)
            def add(self,source,*args,**kwargs):self.calls.append(source)
        with tempfile.TemporaryDirectory() as d:
            w=Later();session=Session(Path(d),w)
            try:
                session.startup_arg();folder=session.path/'text'
                texts=[f'A neutral line {n}.' for n in range(350)]
                for i,value in enumerate(texts,1):
                    (folder/f'r{i}.rq').write_bytes(encode('0\r\n'+value+'\r\nEND'))
                for _ in range(12):session.step()
                self.assertEqual(len(session.direct),350)
                # Simulate arrival well after the old four-second deadline.
                for k,(parts,now,rich) in list(session.direct.items()):
                    session.direct[k]=(parts,now-20,rich)
                w.targets.update({source:f'Una linea neutral {i}.' for i,source in enumerate(texts)})
                for _ in range(12):session.step()
                self.assertEqual(session.response_count,350)
                self.assertEqual(len(session.direct),0)
                self.assertEqual(len(w.calls),350)
                self.assertEqual(decode((folder/'r350.txt').read_bytes()),'Una linea neutral 349.')
                rich=r'%b1Welcome, friend.%r\n%l{go};Explore%l;'
                w.targets.update({'Welcome, friend.':'Bienvenido, amigo.','Explore':'Explorar'})
                (folder/'r351.rq').write_bytes(encode('2\r\n'+rich+'\r\nEND'))
                session.step()
                self.assertEqual(decode((folder/'r351.txt').read_bytes()),r'%b1Bienvenido, amigo.%r\n%l{go};Explorar%l;')
                for bad in (r'[ruby,{2}]Welcome, friend.',r'%QWelcome, friend.',r'{%}Welcome, friend.'):
                    self.assertIsNone(render_parts(bad))
                w.targets['Welcome, friend.']='Hola %r'
                (folder/'r352.rq').write_bytes(encode('2\r\nWelcome, friend.\r\nEND'))
                session.step();self.assertFalse((folder/'r352.txt').exists())
            finally:session.close()

    def test_direct_complete_page_and_bulk_ready(self):
        from native import Session
        from parser11 import page_groups
        class Work:
            def __init__(self):self.targets={  };self.calls=[]
            def lookup(self,src):return self.targets.get(src)
            def add(self,src,*args,**kwargs):self.calls.append(src)
        scene='First neutral line.[r]Second neutral line.[r]Third neutral line.[p]\r\nAnother page begins.[p]\r\n[iscript]\r\nInternal code text.\r\n[endscript]'
        groups=[[v.text for v in g] for g in page_groups(scene)]
        self.assertEqual(groups,[['First neutral line.','Second neutral line.','Third neutral line.'],['Another page begins.']])
        with tempfile.TemporaryDirectory() as d:
            w=Work();s=Session(Path(d),w)
            try:
                s.startup_arg()
                (s.path/'lookahead/l1.src').write_bytes(encode('IA15:0\r\n'+scene+'\r\nEND'))
                s.step()
                self.assertEqual(s.direct_storage_scenes,1)
                self.assertEqual(set(w.calls),set(sum(groups,[])))
                p=s.path/'text/r1.rq';p.write_bytes(encode('0\r\nFirst neutral line.\r\n1\r\nEND'))
                w.targets['First neutral line.']='Primera linea neutral.'
                s.step()
                self.assertFalse(p.with_suffix('.txt').exists())
                w.targets['Second neutral line.']='Segunda linea neutral.'
                s.step()
                self.assertFalse(p.with_suffix('.txt').exists())
                w.targets['Third neutral line.']='Tercera linea neutral.'
                s.direct_map_tick=0
                s.step()
                reply=decode(p.with_suffix('.txt').read_bytes()).splitlines()
                self.assertEqual(reply[:2],['Primera linea neutral.','PAGE15'])
                self.assertEqual(dict(zip(reply[2::2],reply[3::2])),w.targets)
                self.assertEqual(s.direct_published,set(w.targets))
                self.assertTrue((s.path/'ready/c1.txt').exists())
                self.assertEqual(s.direct_page_replies,1)
            finally:s.close()

    def test_engine_hud_focus_heartbeat_and_f10(self):
        from native import Session,sync_hud
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            sess=Session(Path(d),Worker())
            h=SimpleNamespace(window=1,expanded=False,request=(42,"panel"),geometry={'client':[0,0,1920,1080],'monitor':[0,0,1920,1080]})
            sync_hud(h,sess,False,1.0)
            out=sess.path/'hud.txt'
            self.assertIn("KIRIKIRI | F10",decode(out.read_bytes()))
            self.assertNotIn("panel",decode(out.read_bytes()))
            self.assertEqual(h.native_until,0)
            sess.stats=dict(hud_active=1,hud_ticks=1,hud_w=260,hud_h=36,screen_w=1024,screen_h=576)
            h.expanded=True
            sync_hud(h,sess,False,2.0)
            self.assertIn("panel",decode(out.read_bytes()))
            self.assertGreater(h.native_until,2.)
            self.assertEqual(h.native_rect[2],1920)
            sync_hud(h,sess,False,5.)
            self.assertLess(h.native_until,5.)
            h.geometry['client']=[100,40,900,640]
            sync_hud(h,sess,False,6.)
            self.assertEqual(decode(out.read_bytes()),'off')
            sync_hud(h,sess,True,7.)
            self.assertEqual(decode(out.read_bytes()),'off')
            self.assertEqual(h.native_until,0)
            h.geometry['client']=h.geometry['monitor']
            h.foreground_pid=99
            sync_hud(h,sess,True,8.)
            self.assertEqual(decode(out.read_bytes()),'off')
    def test_verified_graphic_no_ocr(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from graphic24 import GraphicWorker
        from verified24 import PROFILES,identify
        from PIL import Image
        import time
        with tempfile.TemporaryDirectory(prefix="prueba con espacios ") as d:
            root=Path(d);side=root/"IA Traductora";side.mkdir()
            path=root/'test.png'
            im=Image.new('RGBA',(1728,60),(55,65,75,255));im.save(path)
            before=path.read_bytes()
            profile=(im.size,hashlib.sha256(im.tobytes()).hexdigest(),"Seguir")
            with patch.dict(PROFILES,{'test.png':profile}),patch("visual.OCR.read",side_effect=AssertionError) as read:
                worker=GraphicWorker(root,SimpleNamespace(path=side),Worker())
                try:
                    worker.add(['test.png'],True)
                    end=time.monotonic()+4
                    while not worker.stats['graficos_perfil'] and time.monotonic()<end:time.sleep(.01)
                    self.assertEqual(worker.stats['graficos_perfil'],1)
                    self.assertEqual(worker.stats['graficos_fallos'],0)
                    read.assert_not_called()
                    self.assertEqual(path.read_bytes(),before)
                    with Image.open(worker.path/worker.maps['test.png']) as out:
                        self.assertEqual(out.size,im.size)
                        self.assertEqual(out.getchannel('A').tobytes(),im.getchannel('A').tobytes())
                        for i in range(3):
                            box=(576*i,0,576*(i+1),60)
                            self.assertNotEqual(out.crop(box).tobytes(),im.crop(box).tobytes())
                    im.putpixel((0,0),(0,0,0,0))
                    self.assertIsNone(identify('test.png',im))
                finally:worker.close()
    def test_ch_inside_links_only(self):
        from native import transformed
        text='[link storage=s.ks target=*path]\n[locate x=5 y=7][ch text="Explore"]\n[endlink]\n[ch text="Unrelated"]\n[link][ch text="&f.action"][endlink]\n;[link][ch text="Comment"][endlink]\n[macro name=x]\n[link][ch text="Unsafe"][endlink]\n[endmacro]'
        result,mp,count=transformed(text)
        self.assertEqual(list(mp.values()),['Explore'])
        self.assertEqual(count,1)
        key=hashlib.sha256(b'Explore').hexdigest()
        expected="&global.IA24Text('"+key+"',1,'"+'Explore'.encode('utf-16be').hex()+"')"
        self.assertEqual(result,text.replace('Explore',expected))
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'gallery.ks';f.write_bytes(encode(text))
            cat=Catalog(Path(d),True)
            self.assertEqual(cat.stats['rotulos_enlaces'],1)
            self.assertIn("Explore",cat.option_labels)
            self.assertEqual(f.read_bytes(),encode(text))
    def test_graphic_worker_distinct_frames(self):
        from graphic24 import GraphicWorker
        from PIL import Image
        class Probe:
            def __init__(self):self.paths=set()
            def read(self,p):
                self.paths.add(p)
                with Image.open(p) as im:im.load()
                return {'lines':[]}
        w=GraphicWorker.__new__(GraphicWorker)
        probe=Probe()
        self.assertIsNone(w.detect(Image.new('RGBA',(900,60),'white'),probe))
        self.assertEqual(len(probe.paths),6)
        self.assertTrue(all(not p.exists() for p in probe.paths))
    def test_toolbar_padding_and_gallery_alpha(self):
        from verified24 import extra_image
        from PIL import Image
        for size,mode in [((106,37),'tool'),((769,193),'page'),((903,73),'menu'),((375,63),'dialog')]:
            im=Image.new('RGBA',size,(21,21,31,198))
            out=extra_image(im,'Salir',mode)
            self.assertEqual(im.size,out.size)
            self.assertEqual(out.getchannel('A').tobytes(),im.getchannel('A').tobytes())
    def test_standard_patch_button_precedence(self):
        from graphic24 import GraphicWorker
        from PIL import Image
        from collections import Counter
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=root/'data.xp3';b=root/'patch.xp3'
            def sprite(color):
                f=io.BytesIO();Image.new('RGBA',(900,60),color).save(f,format='PNG');return f.getvalue()
            init=b'useArchiveIfExists("patch.xp3"); Storages.addAutoPath(System.exePath + "patch" + i + ".xp3>");'
            write_patch(a,[('Initialize.tjs',init),('neutral.png',sprite('red'))])
            write_patch(b,[('neutral.png',sprite('blue'))])
            old=(a.read_bytes(),b.read_bytes())
            worker=GraphicWorker.__new__(GraphicWorker);worker.root=root;worker.patch_verified=False;worker.stats=Counter()
            worker.files=worker.inventory();self.assertTrue(worker.patch_verified)
            self.assertEqual(worker.original('neutral.png').getpixel((1,1)),(0,0,255,255))
            worker.patch_verified=False;self.assertIsNone(worker.original('neutral.png'))
            self.assertEqual(old,(a.read_bytes(),b.read_bytes()))
    def test_numbered_choice_links_keep_control_flow(self):
        from native import transformed
        text='[macro name=link2]\n[link target=%target]Hidden[endlink]\n[endmacro]\n[select]\n[link2 target=*one]Explore[endlink2]\n[link_10 target=*two]Return[endlink_10][endselect]\nAlice'
        new,m,n=transformed(text)
        self.assertEqual(n,2)
        self.assertEqual(set(m.values()),{'Explore','Return'})
        self.assertIn('[link2 target=*one][ia24wait',new)
        self.assertIn('[endlink_10][endselect]\nAlice',new)
        self.assertIn('[link target=%target]Hidden[endlink]',new)
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'route.ks').write_bytes(encode(text))
            cat=Catalog(Path(d),True)
            self.assertEqual(cat.option_labels,{'Explore','Return'})
    def test_japanese_core_script_detection(self):
        from native import profile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'startup.tjs'
            for enc,n in [('cp932',1),('utf-8',0),('utf-16',0)]:
                p.write_bytes('// 日本語の確認'.encode(enc))
                self.assertEqual(profile(Path(d))['cp932_scripts'],n)
    def test_auto_legacy_latin_mixed_and_exclusions(self):
        import struct
        from locale_compat import locale_reason
        raw=bytearray(256);raw[:2]=b'MZ';struct.pack_into('<I',raw,0x3c,0x80);raw[0x80:0x84]=b'PE\0\0';struct.pack_into('<H',raw,0x84,0x14c)
        raw+=b'GetModuleFileNameA GetCommandLineA GetACP IsDBCSLeadByte MultiByteToWideChar'
        def reason(p,**kwargs):return locale_reason('C:/game/Latin Game.eXe',raw,1252,p,**kwargs)
        self.assertFalse(reason({}))
        self.assertEqual(reason({'has_xp3':True}),'xp3-ansi')
        raw+=b' GetModuleFileNameW'
        p={'has_xp3':True,'signed':True}
        self.assertEqual(reason(p),'xp3-ansi-mixto')
        self.assertFalse(reason(p,disabled=True))
        self.assertFalse(reason(dict(p,native_verified=True)))
        self.assertEqual(reason({'native_verified':True,'cp932_scripts':1}),'tjs-cp932')
        self.assertFalse(locale_reason('game.exe',raw,932,p))
        raw+=b' GetCommandLineW'
        self.assertFalse(reason(p))
        struct.pack_into('<H',raw,0x84,0x8664)
        self.assertFalse(reason(p,forced=True))
    def test_dynamic_graphics_and_two_rows(self):
        from graphic24 import label_row,strip_size,GraphicWorker
        from visual import ui_label
        from PIL import Image
        from types import SimpleNamespace
        from native import Session
        from unittest.mock import Mock
        self.assertEqual(strip_size(Image.new('RGBA',(510,196))),170)
        self.assertEqual(ui_label('セ ー ブ'),'Guardar')
        rows=[dict(text='Return to',x=30,y=60,w=110,h=22),dict(text='Title',x=55,y=90,w=60,h=22)]
        label,box=label_row(rows,170,196,1,0)
        self.assertEqual(ui_label(label),'Volver al inicio')
        self.assertEqual(box,(30,60,110,52))
        rows[1]['y']=145
        self.assertIsNone(label_row(rows,170,196,1,0))
        with tempfile.TemporaryDirectory() as d:
            sess=Session(Path(d),Worker())
            try:
                sess.graphics=Mock()
                (sess.path/'buttons.txt').write_bytes(encode('neutral.png'))
                sess.step();sess.step()
                sess.graphics.add.assert_called_once_with(['neutral.png'],urgent=True)
            finally:sess.close()
    def test_conflicting_graphic_labels_and_transparent_hit_guard(self):
        from graphic24 import GraphicWorker
        from PIL import Image,ImageDraw
        from types import SimpleNamespace
        from collections import Counter
        class Read:
            def __init__(self,seq):self.labels=iter(seq)
            def read(self,path):
                return {'lines':[dict(text=next(self.labels),x=60,y=16,w=120,h=80)]}
        im=Image.new('RGBA',(360,40),(0,0,0,0))
        for x in (0,120,240):ImageDraw.Draw(im).rectangle((x+20,4,x+90,34),fill='white')
        g=GraphicWorker.__new__(GraphicWorker)
        self.assertIsNone(g.detect(im,Read(['Save','Load','Save'])))
        src,rows,target=g.detect(im,Read(['Load']*3))
        self.assertEqual(target,'Cargar')
        with tempfile.TemporaryDirectory() as d:
            g.path=Path(d);g.session=SimpleNamespace(path=g.path);g.maps={};g.stats=Counter()
            self.assertTrue(g.publish('new.png','new.png',im,target,rows))
            self.assertTrue(g.maps['new.png'].startswith('rect-'))
    def test_locale_only_legacy_x86(self):
        import struct
        from locale_compat import needs_locale
        raw=bytearray(256);raw[:2]=b'MZ';struct.pack_into('<I',raw,0x3c,0x80);raw[0x80:0x84]=b'PE\0\0';struct.pack_into('<H',raw,0x84,0x14c)
        raw+=b'GetModuleFileNameA GetCommandLineA'
        self.assertTrue(needs_locale('C:/game/日本.exe',raw,1252))
        self.assertFalse(needs_locale('C:/game/latin.exe',raw,1252))
        self.assertFalse(needs_locale('C:/game/日本.exe',raw,932))
        struct.pack_into('<H',raw,0x84,0x8664);self.assertFalse(needs_locale('C:/game/日本.exe',raw,1252))
    def test_no_duplicate_of_same_installation(self):
        from winlaunch import same_installation
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a',Path(d)/'b'
            a.mkdir();b.mkdir()
            x,y=a/'Game.exe',b/'Game.exe'
            x.write_bytes(b'original');y.write_bytes(b'original')
            self.assertTrue(same_installation(x,x))
            self.assertFalse(same_installation(x,y))
            for folder in (a,b):(folder/'data.xp3').write_bytes(b'neutral')
            self.assertTrue(same_installation(x,y))
            (b/'data.xp3').write_bytes(b'other')
            self.assertFalse(same_installation(x,y))
            (b/'data.xp3').write_bytes(b'neutral');y.write_bytes(b'distinct')
            self.assertFalse(same_installation(x,y))
    def test_ansi_alias_preserves_original(self):
        from winlaunch import compatible_path,same_file
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ゲーム.exe';p.write_bytes(b'neutral')
            plan=compatible_path(p,legacy=True,acp=1252,shortfn=lambda _:None)
            self.assertEqual(plan.mode,'ansi-hardlink');self.assertTrue(same_file(plan.actual,p))
            plan.cleanup();self.assertTrue(p.exists());self.assertFalse(plan.actual.exists())
            p.with_suffix('.cf').write_bytes(b'config')
            with self.assertRaises(ValueError):compatible_path(p,legacy=True,acp=1252,shortfn=lambda _:None)
    def test_prefetch_deduplicates(self):
        from native import Session
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);session=Session(side,Worker())
            try:
                p=session.path/'scenes'/'sc1.src'
                p.write_bytes(encode('test.ks\r\nWelcome, friend.[p]\r\nExplore the garden.[p]'))
                session.scene(p)
                k=hashlib.sha256(b'Welcome, friend.').hexdigest()
                self.assertIn(k,session.preloaded)
                self.assertNotIn(k,session.pending)
                old=session.prefetch_count
                session.prefetch('test.ks')
                self.assertEqual(session.prefetch_count,old)
                self.assertFalse(p.exists())
                self.assertIn('Bienvenido, amigo.',decode(p.with_suffix('.map').read_bytes()))
            finally:session.close()
    def test_child_env(self):
        import os
        env=clean_environment({'PATH':os.pathsep.join(['/bundle','/normal']),'_PYI_TEST':'x','PYTHONHOME':'bad','NORMAL':'ok'},'/bundle')
        self.assertEqual(env['PATH'],'/normal');self.assertNotIn('_PYI_TEST',env);self.assertNotIn('PYTHONHOME',env);self.assertEqual(env['NORMAL'],'ok')
    def test_native_transform_and_options(self):
        from native import transformed,required_flags
        s='; comment\n*start\nWelcome, friend.[p]\n[link target=*next]Explore[endlink]\n[iscript]\nvar a = "secret";\n[endscript]\n@jump target=*next\n'
        result,mapping,c=transformed(s)
        self.assertEqual(set(mapping.values()),{'Welcome, friend.','Explore'});self.assertEqual(c,1)
        self.assertIn('[p]',result);self.assertIn('[link target=*next]',result)
        self.assertIn('var a = "secret";',result);self.assertIn('@jump target=*next',result)
        self.assertEqual(result.count('[ia24wait key='),2)
        startup='function set_cmdline_opts(opts) { System.getArgument(x); System.shellExecute(System.exeName); System.exit(); }\nset_cmdline_opts(["-debugwin=no", "-dbstyle=auto", "-waitvsync=yes"]);'
        self.assertEqual(required_flags(startup),['-debugwin=no','-dbstyle=auto','-waitvsync=yes'])
        self.assertEqual(required_flags(startup.replace('-waitvsync=yes','-ovr=malicious')),[])
    def test_standard_tvp_mode1(self):
        from kag import decode
        original='Welcome, friend.'.encode('utf-16le')
        coded=b'\xfe\xfe\x01\xff\xfe'+bytes(((x&0xaa)>>1)|((x&0x55)<<1) for x in original)
        self.assertEqual(decode(coded),'Welcome, friend.')
    def test_patch_ambiguity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'data.xp3';write_patch(p,[('scene.ks',b'A peaceful morning.')])
            c=Catalog(root);self.assertFalse(c.scenes);self.assertEqual(c.stats['xp3_sin_ruta_patch'],1)
            read_only=Catalog(root,prefetch_only=True)
            self.assertEqual(len(read_only.scenes),1);self.assertEqual(read_only.stats['xp3_prefetch_solo_lectura'],1)
            with self.assertRaises(ValueError):read_only.clone(root/'unused')

def run():return unittest.TextTestRunner(verbosity=2,stream=sys.stderr or io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful()
if __name__=='__main__':raise SystemExit(0 if run() else 1)
