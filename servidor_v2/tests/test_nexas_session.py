import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import nexas_session as n
class SessionTests(unittest.TestCase):
    def test_private_clone_and_save_exclusion(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);game=root/"Game.exe";game.write_bytes(b"exe")
            for name in ("Script.pac","Config.pac","Visual.pac","Bgm.pac","Se.pac"): (root/name).write_bytes(b"sample")
            (root/"save01.dat").write_bytes(b"save")
            side=root/"IA Traductora"/".local"/"NeXAS";side.mkdir(parents=True)
            files=n.inventory(game)
            self.assertEqual(len(files),6)
            clone,receipt=n.prepare_clone(game,side,files)
            self.assertNotIn("save01.dat",receipt["sources"])
            self.assertEqual((clone/"Script.pac").read_bytes(),(root/"Script.pac").read_bytes())
            self.assertEqual(receipt["patch"],n.digest(root/"Script.pac"))
            self.assertEqual(n.prepare_clone(game,side,files)[0],clone)
            (clone/"Script.pac").write_bytes(b"foreign")
            with self.assertRaisesRegex(ValueError,"COPIA_CAMBIADA"):n.prepare_clone(game,side,files)
            self.assertEqual((root/"save01.dat").read_bytes(),b"save")
    def test_missing_resources(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/"Game.exe";game.write_bytes(b"exe")
            with self.assertRaisesRegex(ValueError,"RECURSOS_FALTANTES"):n.inventory(game)
    def test_real_provider_interface(self):
        class Model:
            def __init__(self,engine,pilot_threads):pass
            def translate_many(self,lang,lines):return ["Hace buen tiempo hoy.","Nos veremos manana."]
        self.assertEqual(n.selftest(Path("."),(Model,lambda *a:None))["code"],"IA_NEXAS_OPUS_REAL_VERIFICADO")
if __name__=="__main__":unittest.main()
