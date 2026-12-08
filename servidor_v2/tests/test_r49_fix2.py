import importlib.util, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r49_fix2",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)

class R49Fix2(unittest.TestCase):
    def test_recipient_counts(self):
        src="2人に贈り物を渡します。"
        cases={
            "Daré un regalo a dos de ellos.":"Daré un regalo a 2 de ellos.",
            "Entregaré un regalo a los dos destinatarios.":"Entregaré un regalo a los 2 destinatarios.",
            "Es un regalo para ambas.":"Es un regalo para las 2.",
            "Daré un regalo para los dos.":"Daré un regalo para los 2."
        }
        for original,want in cases.items():
            self.assertEqual(ia.r49_fix2_rpg_numeric_surface("ja",src,original),want)
            self.assertIsNone(ia.native_quality_reason("ja",src,want))
        for bad in ("Llegaré a las dos.","Daré un regalo a tres.","Daré un regalo a dos y a tres más.",
                    "Daré un regalo a treinta y dos de ellos.","Daré un regalo.","Daré dos regalos."):
            self.assertEqual(ia.r49_fix2_rpg_numeric_surface("ja",src,bad),bad)
            self.assertIsNotNone(ia.native_quality_reason("ja",src,bad))
        self.assertEqual(ia.r49_fix2_rpg_numeric_surface("en",src,"para ambos"),"para ambos")
    def test_equivalent_source_only(self):
        src="2人に贈り物を渡します。"
        variants=ia.r49_fix2_counter_variants(src)
        self.assertIn("二人に贈り物を渡します。",variants)
        self.assertIn("2名に贈り物を渡します。",variants)
        self.assertIn("二人の人に贈り物を渡します。",variants)
        for raw in ("12人に渡します。","2.5人に渡します。","2人と3人に渡します。",
                    "\\V[2]人に渡します。","2人前です。","2人に渡す\n続く"):
            self.assertEqual(ia.r49_fix2_counter_variants(raw),[])
    def test_real_inference_path_with_controlled_candidates(self):
        class Tokenizer:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        class Model:
            def __init__(self):self.calls=[]
            def translate_batch(self,encoded,**kw):
                self.calls.append(encoded)
                return [SimpleNamespace(hypotheses=[[
                    "Buenos días." if t[0]=="おはようございます。" else
                    "Daré un regalo a dos de ellos." if t[0]=="二人の人に贈り物を渡します。" else
                    "Daré un regalo."
                ]]) for t in encoded]
        def backend(enabled):
            b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock();model=Model()
            b.models={"ja":(model,Tokenizer(),Tokenizer())};b.roots={};b.source_end_tokens={"ja":None}
            b.r49_rpg_japanese=enabled
            return b,model
        raw="2人に贈り物を渡します。"
        b,model=backend(True)
        self.assertEqual(b.translate_many("ja",[raw,"おはようございます。"]),
                         ["Daré un regalo a 2 de ellos.","Buenos días."])
        self.assertTrue(all(["おはようございます。"] not in call for call in model.calls[1:]))
        b,model=backend(False)
        self.assertEqual(b.translate_many("ja",[raw]),[None])
        self.assertFalse(any(any(t[0]=="二人の人に贈り物を渡します。" for t in call) for call in model.calls))
    def test_shared_service_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();engine=root/"IA Traductora"/".local"/"Rpg"/"engine";engine.mkdir(parents=True)
            # Mock only root admission for this constructor policy test.
            # Existing real root, ownership and IPC tests remain mandatory.
            for mode in ("mv_mz","halva","vxace","xp","web"):
                with self.subTest(mode=mode),mock.patch.object(ia,"NeuralOPUS",return_value=SimpleNamespace()) as ctor, \
                     mock.patch.object(ia,"TranslationMemory",return_value=mock.Mock()), \
                     mock.patch.object(ia,"game_root",return_value=(root,root)) as plain, \
                     mock.patch.object(ia,"vxace_game_root",return_value=(root,root)), \
                     mock.patch.object(ia,"rpgxp_game_root",return_value=(root,root)), \
                     mock.patch.object(ia,"verified_halva_runtime",return_value=(root,root)), \
                     mock.patch.dict("sys.modules",{"web_runtime":SimpleNamespace(web_profile=lambda g:(root,None,None))}):
                    if mode=="vxace":plain.side_effect=ValueError("IA_SOLAMENTE_RPG_MV_MZ")
                    kwargs={"halva_content":root} if mode=="halva" else {"rpgxp_mode":True} if mode=="xp" else {"web_mode":True} if mode=="web" else {}
                    service=ia.Service(root,engine,**kwargs)
                    self.assertEqual(getattr(service.neural,"r49_rpg_japanese",False),mode!="web")
                    service.close()
            with mock.patch.object(ia,"NeuralOPUS",return_value=SimpleNamespace()) as ctor:
                self.assertTrue(ia.r49_fix2_offline_neural(engine).r49_rpg_japanese)
                ctor.assert_called_once_with(engine,pilot_threads=2)

if __name__=="__main__":unittest.main()
