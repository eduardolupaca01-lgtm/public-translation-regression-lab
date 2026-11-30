import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import quest_locale as q
RAW=b"Quest: _TUTOR__\r\nDisplayName: Tutorial\r\nQRC:\r\n\r\nQuestLogEntry: [1010]\r\n<ce> Learn to play.\r\n<ce>\r\n<ce> Press F6 in 10 seconds.\r\n\r\nQBN:\r\nstart timer _test_\r\n"
class Fake:
    def __init__(self):self.calls=[]
    def infer(self,lang,text):
        self.calls.append(text)
        return {"Learn to play.":"Aprende a jugar.","Press F6 in 10 seconds.":"Pulsa F6 en 10 segundos."}[text]
class Tests(unittest.TestCase):
    def setUp(self):
        p=patch.object(q,"RULES",{1010:("jugar","segundo")});p.start();self.addCleanup(p.stop)
    def fixture(self,root):
        src=root/q.SUFFIX;src.parent.mkdir(parents=True);src.write_bytes(RAW)
        (root/q.DEST).parent.mkdir(parents=True)
        return src
    def test_complete_persistent_prepare_and_no_quest_logic(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=self.fixture(root);c=Fake()
            plan,fail=q.prepare(root,RAW,c,"r21-test")
            self.assertEqual(fail,{})
            calls=list(c.calls)
            self.assertEqual(q.prepare(root,RAW,c,"r21-test"),(plan,{}));self.assertEqual(c.calls,calls)
            rendered=q.render(RAW,plan)
            self.assertIn(b"<ce> Pulsa F6 en 10 segundos.",rendered)
            self.assertNotIn(b"QBN:",rendered);self.assertNotIn(b"start timer",rendered)
            self.assertEqual(q.publish(root,RAW,plan),"installed")
            self.assertEqual(q.publish(root,RAW,plan),"already-installed")
            self.assertEqual(q.restore(root,RAW,plan),"restored")
            self.assertFalse((root/q.DEST).exists());self.assertEqual(src.read_bytes(),RAW)
    def test_key_and_number_loss_rejected(self):
        for bad in ("Pulsa F5 en 10 segundos.","Pulsa F6 en 9 segundos.","Pulsa en 10 segundos."):
            self.assertRaises(ValueError,q.validate_paragraph,"Press F6 in 10 seconds.",bad)
        self.assertRaises(ValueError,q.mask,"Unknown %xx")
    def test_arrow_is_literal_and_not_markup(self):
        source="Controls -> Advanced."
        self.assertEqual(q.mask(source)[1],("->",))
        self.assertEqual(q.reconstruct(source,"Controles {ia_quest_0} Avanzado."),"Controles -> Avanzado.")
        self.assertEqual(q.wrap(["Controles -> Avanzado."]),["<ce> Controles -> Avanzado."])
        for bad in ("Controles > Avanzado.","<b>text</b>","A < B"):
            self.assertRaises(ValueError,q.mask,bad)
    def test_complete_static_key_sentence_and_spanish_negation(self):
        self.assertEqual(q.mask("No necesitas descansar ahora.")[1],())
        self.assertEqual(q.mask('Presiona el botón "No".')[1],("No",))
        parts,outer=q.sentences("(Next message in 10 seconds. Press No to end tutorial.)")
        self.assertTrue(outer);self.assertEqual(len(parts),2)
        self.assertIn('"No"',parts[1])
        self.assertEqual(q.validate_paragraph("Press R to rest. You don't need to rest now.","Pulsa R para descansar. No necesitas descansar ahora."),"Pulsa R para descansar. No necesitas descansar ahora.")
        with patch.object(q,"RULES",{1015:("arma",)}):
            self.assertRaises(ValueError,q.semantic,1015,["When it's ready, press Z to bring it out."],["Z usa el arma."])
    def test_weapon_context_disambiguates_draw(self):
        parts,_=q.sentences("When it's ready, press Z to bring it out.")
        self.assertIn("out of its sheath",parts[0])
        with patch.object(q,"RULES",{1015:("arma",)}):
            self.assertRaises(ValueError,q.semantic,1015,["When it's ready, press Z to bring it out."],["Presione la tecla Z para dibujar el arma."])
            q.semantic(1015,["When it's ready, press Z to bring it out."],["Presione la tecla Z para sacar el arma de su funda."])
    def test_wrap_preserves_words_and_limits(self):
        text=" ".join(["palabra"]*25)
        rows=q.wrap([text])
        self.assertTrue(all(len(r[5:])<=q.WIDTH for r in rows))
        self.assertEqual(" ".join(r[5:] for r in rows),text)
        self.assertRaises(ValueError,q.wrap,["x"*56])
        self.assertRaises(ValueError,q.wrap,[" ".join(["palabra"]*300)])
    def test_foreign_or_edited_localization_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.fixture(root);plan,fail=q.prepare(root,RAW,Fake(),"r21-test")
            dst=root/q.DEST;dst.write_bytes(b"foreign")
            self.assertRaises(ValueError,q.publish,root,RAW,plan)
            self.assertEqual(dst.read_bytes(),b"foreign");dst.unlink()
            q.publish(root,RAW,plan);dst.write_bytes(b"edited")
            self.assertRaises(ValueError,q.restore,root,RAW,plan);self.assertEqual(dst.read_bytes(),b"edited")
    def test_source_changed_or_bad_header_held(self):
        self.assertRaises(ValueError,q.parse,RAW.replace(b"QBN:",b"QRC:"))
        self.assertRaises(ValueError,q.parse,RAW.replace(b"<ce> Learn",b"<b> Learn"))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=self.fixture(root);plan,fail=q.prepare(root,RAW,Fake(),"r21-test")
            src.write_bytes(RAW+b"changed")
            self.assertRaises(ValueError,q.publish,root,RAW,plan)
if __name__=="__main__":unittest.main()
