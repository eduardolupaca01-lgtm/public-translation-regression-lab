import tempfile
import unittest
from pathlib import Path

from unity_e1.installer import install_sidecar, restore_sidecar, SIDECAR
from unity_e1.presentation import valid_translation


class InstallAndPresentationTests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()

    def test_install_requires_exact_certified_profile(self):
        profile={"key":"mono-x64","state":"detected-not-certified","installable":False}
        with self.assertRaisesRegex(ValueError,"PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED"):
            install_sidecar(self.root,{"UnityE1.dll":b"plugin"},profile)

    def test_install_restore_owned_sidecar_only(self):
        game=(self.root/"Game.exe"); game.write_bytes(b"original-game")
        profile={"key":"mono-x64-fixture","state":"certified","installable":True}
        manifest=install_sidecar(self.root,{"UnityE1.dll":b"plugin-binary","config/e1.json":b"{}"},profile)
        self.assertEqual((self.root/"Game.exe").read_bytes(),b"original-game")
        self.assertEqual(manifest["schema"],"unity-e1-install-v1")
        result=restore_sidecar(self.root)
        self.assertTrue(result["restored"])
        self.assertFalse((self.root/SIDECAR/"UnityE1.dll").exists())
        self.assertEqual((self.root/"Game.exe").read_bytes(),b"original-game")

    def test_restore_refuses_modified_file(self):
        profile={"key":"fixture","state":"certified","installable":True}
        install_sidecar(self.root,{"UnityE1.dll":b"plugin"},profile)
        target=self.root/SIDECAR/"UnityE1.dll"; target.write_bytes(b"foreign-change")
        result=restore_sidecar(self.root)
        self.assertFalse(result["restored"])
        self.assertIn("UnityE1.dll",result["conflicts"])
        self.assertEqual(target.read_bytes(),b"foreign-change")

    def test_restore_is_all_or_nothing_on_conflict(self):
        profile={"key":"fixture","state":"certified","installable":True}
        install_sidecar(self.root,{"a.dll":b"a","b.dll":b"b"},profile)
        (self.root/SIDECAR/"b.dll").write_bytes(b"changed")
        result=restore_sidecar(self.root)
        self.assertFalse(result["restored"])
        self.assertTrue((self.root/SIDECAR/"a.dll").exists())
        self.assertTrue((self.root/SIDECAR/"b.dll").exists())

    def test_markup_numbers_and_linebreaks_must_be_preserved(self):
        self.assertTrue(valid_translation("<b>PLAY</b> {name} x2", "<b>JUGAR</b> {name} x2"))
        self.assertFalse(valid_translation("PLAY x2", "JUGAR x3"))
        self.assertFalse(valid_translation("Line 1\nLine 2", "Línea 1 Línea 2"))
        self.assertFalse(valid_translation("PLAY", ""))


if __name__ == "__main__": unittest.main()
