"""Neutral regression fixtures. No game content in tests."""
import unittest,tempfile,hashlib,sys,io
from pathlib import Path
from kag import parse,apply,encode,decode,valid_target
from xp3 import index,script,write_patch
from resources import Catalog
from visual import region_lines,group_lines,bounds,render,signature,same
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
    def test_live_dialogue_multiline(self):
        from PIL import Image,ImageDraw
        lines=[('Welcome to the',30,80,200,22),('garden, friend.',31,107,210,21),('Leave',300,200,90,26)]
        groups=group_lines(lines);self.assertEqual(len(groups),2)
        self.assertEqual(bounds(groups[0])[0],'Welcome to the garden, friend.')
        img=Image.new('RGB',(600,300),'#202020')
        out,n,fail,_=render(img,groups,lambda s:'Bienvenido al jardin, amigo.' if s.startswith('Welcome') else 'Salir')
        self.assertEqual(n,2);self.assertEqual(fail,0);self.assertEqual(out.getpixel((0,0)),(0,0,0,0))
        original=signature(img,lines[0]);ImageDraw.Draw(img).rectangle((30,80,230,101),fill='white')
        # A change in one zone does not invalidate the other lines.
        self.assertTrue(same(signature(img,lines[-1]),signature(Image.new('RGB',(600,300),'#202020'),lines[-1])))
    def test_graphic_menu_word_boxes(self):
        from visual import ui_label,scale_rows
        from PIL import Image
        words=[{'text':t,'x':x,'y':20,'w':w,'h':12} for t,x,w in [('SAVE',10,30),('LOAD',47,30),('CONFIG',84,45),('SKIP',136,25)]]
        row={'text':'SAVE LOAD CONFIG SKIP','x':10,'y':20,'w':151,'h':12,'words':words}
        lines=region_lines([row],200,80)
        self.assertEqual([x[0] for x in lines],['SAVE','LOAD','CONFIG','SKIP'])
        groups=group_lines(lines);self.assertEqual(len(groups),4)
        out,n,no,rects=render(Image.new('RGB',(200,80),'#202020'),groups,lambda s:None)
        self.assertEqual((n,no),(4,0))
        self.assertTrue(all(rects[i][2]<=rects[i+1][0] for i in range(3)))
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
    def test_message_is_not_a_menu(self):
        from screen24 import controls,dialogue
        known=lambda _:False
        lines=[('Voice',180,120,66,25),('文',300,280,150,135),('ZIS.',100,350,80,50),
               ('???',130,531,70,24),('Rina',125,530,75,22),
               ('The garden is open and the path is clear',140,570,580,26),
               ('until sunset.',118,610,163,25),('Quick Save',1070,575,109,21),
               ('Load',1080,620,76,21),('IA Traductora | KIRIKIRI',910,9,280,23)]
        block=dialogue(lines,1280,720,known)
        self.assertEqual(bounds(block)[0],'The garden is open and the path is clear until sunset.')
        for msg in (block,[]):
            self.assertEqual([bounds(g)[0] for g in controls(lines,1280,720,known,msg)],['Quick Save','Load'])
        self.assertEqual(dialogue([('音',370,580,45,36),('ZIS.',120,604,60,26)],1280,720,known),[])
        self.assertEqual(dialogue(lines[:5],1280,720,known),[])
    def test_toolbar_cannot_grow_into_empty_space(self):
        from screen24 import toolbar,controls
        from PIL import Image
        words=[dict(text=s,x=x,y=580,w=w,h=16) for s,x,w in
            [('|',1,75),('Q.',80,16),('SAVE',100,45),('SKIP',148,37),('MENU',190,45),('|',611,20)]]
        rows=toolbar([dict(words=words)])
        self.assertEqual([r['text'] for r in rows],['Q. SAVE','SKIP','MENU'])
        items=region_lines(rows,1000,600)+[('MENU |',255,580,365,16)]
        groups=controls(items,1000,600,lambda _:False)
        self.assertEqual(len(groups),3)
        _,n,_,rects=render(Image.new('RGB',(1000,600)),groups,lambda _:None)
        self.assertEqual(n,3)
        self.assertTrue(all(a[2]<=b[0] for a,b in zip(rects,rects[1:])))
        self.assertLess(rects[-1][2],250)
    def test_stacked_menu_and_actual_choices(self):
        from screen24 import controls,stacked
        rows=[('QUICK',1040,536,80,18),('SAVE',1043,557,74,18),('LOAD',1140,542,60,18)]
        self.assertEqual([bounds(a)[0] for a in controls(stacked(rows),1280,720,lambda _:False)],['QUICK SAVE','LOAD'])
        choice=[('Explore the park',335,205,260,34),('Visit the tower',335,302,225,30)]
        self.assertEqual(len(controls(choice,1280,720,lambda _:True)),2)
        self.assertFalse(controls(choice,1280,720,lambda _:False))
    def test_badge_not_recognized(self):
        from screen24 import mask_badge
        from types import SimpleNamespace
        from PIL import Image
        img=Image.new('RGB',(1024,576),'white')
        hud=SimpleNamespace(shown=True,geometry={'badge':[810,50,260,30]})
        self.assertEqual(mask_badge(img,hud,(50,40,1074,616),0),(760,10,1020,40))
        self.assertEqual(img.getpixel((775,16)),(20,16,30))
        self.assertEqual(img.getpixel((775,50)),(255,255,255))
    def test_verified_pixels_check_the_letters_not_just_background(self):
        from visual import pixel_check
        from PIL import Image,ImageDraw
        gray=Image.new('L',(760,65),32)
        expected=gray.copy()
        ImageDraw.Draw(expected).text((8,8),'A short line of text.',fill=247)
        self.assertFalse(pixel_check(gray.convert('RGB'),expected))
        self.assertTrue(pixel_check(expected.convert('RGB'),expected))
        self.assertFalse(pixel_check(gray,gray))
    def test_visible_retry_and_confirmation(self):
        from visual import Visual
        from unittest.mock import Mock,patch
        from PIL import Image,ImageDraw
        v=Visual.__new__(Visual);v.layer=Mock();v.fg=lambda:True
        v.dialogue_visible=1;v.proof_good=False;v.confirmed=v.proof_at=v.misses=0
        v.force_pixel=False;v.miss_streak=v.rescues=0;v.render_key=('old',)
        gray=Image.new('L',(256,36),45);expected=gray.copy()
        ImageDraw.Draw(expected).text((8,8),'Probar los caracteres.',fill=247)
        v.proof=((70,234,326,270),expected)
        with patch('PIL.ImageGrab.grab',side_effect=[gray,gray,expected,expected]) as grab:
            for t in (1.,2.):v.verify_pixels((150,40,550,340),t)
            self.assertEqual(v.confirmed,0)
            self.assertTrue(v.force_pixel and v.render_key is None)
            self.assertEqual(grab.call_args.kwargs['bbox'],(220,274,476,310))
            for t in (3.,4.):v.verify_pixels((150,40,550,340),t)
            self.assertEqual((v.confirmed,v.rescues),(1,1))
    def test_signed_ui_not_prose(self):
        from screen24 import dialogue,clean_text
        self.assertFalse(dialogue([('QUICK LOAD CONTINUE CONFIG I GAME END REPLAY',41,621,648,30)],1024,768,lambda _:False))
        self.assertFalse(dialogue([('the CONFIG I GAME END',50,621,412,30)],1024,768,lambda _:False))
        self.assertEqual(clean_text('“An open door. ”'),'\"An open door.\"')
        self.assertTrue(dialogue([('A new day has arrived.',75,645,315,27)],1024,768,lambda _:False))
    def test_animated_background_does_not_clear_dialogue(self):
        from visual import still_text,glyph_sample
        from PIL import Image,ImageDraw
        line=('A new day',10,34,285,22)
        def frame(bg,words):
            a=Image.new('RGB',(360,100),bg)
            if words:ImageDraw.Draw(a).text((13,37),words,fill='white')
            return a
        source=frame('#080808','A new day has arrived, and we can go.')
        ref=(signature(source,line),glyph_sample(source,line))
        self.assertTrue(still_text(frame('#383838','A new day has arrived, and we can go.'),line,ref))
        self.assertFalse(still_text(frame('#131313',''),line,ref))
    def test_fade_preserves_shape_but_not_shortened_text(self):
        from PIL import Image,ImageDraw
        from visual import still_text,glyph_sample
        line=('Neutral message.',0,0,180,30)
        def strokes(n,thick):
            im=Image.new('L',(180,30),0)
            dr=ImageDraw.Draw(im)
            for x in range(3,n,10):
                dr.rectangle((x,5,x+thick,24),fill=255)
            return im
        orig=strokes(175,1)
        ref=(signature(orig,line),glyph_sample(orig,line))
        self.assertTrue(still_text(strokes(175,2),line,ref))
        self.assertFalse(still_text(strokes(110,1),line,ref))
    def test_live_separation_and_frozen_results(self):
        from visual import Visual
        from unittest.mock import Mock
        from PIL import Image,ImageDraw
        import queue
        v=Visual.__new__(Visual)
        v.work=Mock();v.work.lookup.return_value='El jardín está abierto.'
        v.current=[];v.epoch=4;v.response=queue.Queue();v.render_key=None;v.badge=None
        v.max_visible=v.dialogue_total=v.ui_total=v.total=v.focus_lines=v.focus_passes=v.scans=0
        v.layer=Mock();v.fg=lambda:True;v.nextscan=0
        img=Image.new('RGB',(800,480),'#0f1122')
        box=(10,20,810,500);group=[('The garden is open.',65,383,300,25)]
        ImageDraw.Draw(img).text((67,385),group[0][0],fill='white')
        sig=signature(img,group[0])
        def response(epoch):
            v.response.put((epoch,box,'dialogue',[('dialogue',group,[sig])],None,1,True))
        v.native=True;response(4);v.process(img,box,1.)
        v.work.add.assert_not_called();v.layer.paint.assert_not_called()
        v.native=False;response(3);v.process(img,box,2.)
        v.work.add.assert_not_called()
        response(4);v.process(img,box,3.);v.process(img,box,4.)
        self.assertEqual((v.total,v.dialogue_total,v.ui_total),(1,1,0))
        v.layer.paint.assert_called_once();v.work.add.assert_called_once()
        v.native=True;v.process(img,box,5.)
        self.assertEqual((v.applied,v.dialogue_visible),(0,0))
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
    def test_focused_choices_independent_and_mapped(self):
        from PIL import Image
        from visual import focus_crops,offset_rows,merge_regions,ui_label
        img=Image.new('RGB',(1600,900),'#263244')
        crops=list(focus_crops(img,0));self.assertEqual(len(crops),2)
        c,(x,y,r,b),sx,sy=crops[0]
        row={'text':'Keep going','x':100,'y':140,'w':200,'h':40}
        projected=offset_rows([row],x,y,sx,sy)[0]
        self.assertGreater(projected['x'],x)
        self.assertGreater(projected['y'],y)
        self.assertEqual(ui_label("Let’s keep going..."),'Sigamos')
        self.assertEqual(len(group_lines([('Explore the forest',25,30,220,20),('Return home',25,55,150,20)])),2)
        self.assertEqual(len(merge_regions([('Keep',100,100,50,22)],[('Keep going',100,100,120,22)])),1)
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
