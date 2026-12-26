"""Neutral regression fixtures. No game content in tests."""
import unittest,tempfile,hashlib,sys,io
from pathlib import Path
from kag import parse,apply,encode,decode,valid_target
from xp3 import index,script,write_patch
from resources import Catalog
from visual import region_lines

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
    def test_patch_ambiguity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'data.xp3';write_patch(p,[('scene.ks',b'A peaceful morning.')])
            c=Catalog(root);self.assertFalse(c.scenes);self.assertEqual(c.stats['xp3_sin_ruta_patch'],1)

def run():return unittest.TextTestRunner(verbosity=2,stream=sys.stderr or io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful()
if __name__=='__main__':raise SystemExit(0 if run() else 1)
