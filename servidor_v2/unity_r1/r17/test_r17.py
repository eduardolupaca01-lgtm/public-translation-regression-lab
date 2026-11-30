import sys,unittest
from pathlib import Path
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r16"))
from menu_table import apply,read_menu,translate
from compare_pixels import comparison,validate_pair

class Tests(unittest.TestCase):
    def test_only_one_menu_key_changes(self):
        raw=b"schema: *key,text\r\nexit, Exit\r\nhiddenFolders, Show Hidden Folders\r\nother, Original\r\n"
        p=translate(raw,lambda _,s:{"Exit":"Salir","Show Hidden Folders":"Mostrar carpetas ocultas"}[s])
        self.assertEqual(apply(raw,p,("exit",)),raw.replace(b"exit, Exit",b"exit, Salir"))
        self.assertEqual(apply(raw,p,("hiddenFolders",)),raw.replace(b"Show Hidden Folders",b"Mostrar carpetas ocultas"))
        for bad in ((),("exit","exit"),("other",)):self.assertRaises(ValueError,apply,raw,p,bad)
    def images(self,y=640):
        a=Image.new("RGB",(960,720),(5,20,35));b=a.copy()
        ImageDraw.Draw(a).rectangle((440,y,470,y+10),fill=(180,180,150))
        ImageDraw.Draw(b).rectangle((440,y,485,y+10),fill=(180,180,150))
        return a,b
    def test_causal_region_and_restore(self):
        a,b=self.images();panel,r=comparison([a,a],[b,b],[a,a],"exit")
        self.assertGreater(r["stable_changed_pixels"],35);self.assertTrue(r["restored"]);self.assertGreater(panel.height,10)
    def test_unchanged_or_wrong_region_or_no_restore_fails(self):
        a,b=self.images()
        self.assertRaises(RuntimeError,comparison,[a,a],[a,a],[a,a],"exit")
        self.assertRaises(RuntimeError,comparison,[a,a],[b,b],[b,b],"exit")
        a,b=self.images(100)
        self.assertRaises(RuntimeError,comparison,[a,a],[b,b],[a,a],"exit")
    def test_broad_screen_change_fails(self):
        a,b=self.images()
        ImageDraw.Draw(b).rectangle((0,0,900,500),fill=(200,100,50))
        self.assertRaises(RuntimeError,comparison,[a,a],[b,b],[a,a],"exit")
    def test_relative_layout_supports_shifted_native_view(self):
        # Localized screen origins may differ across desktop backends.
        a,b=self.images(530)
        _,exit=comparison([a,a],[b,b],[a,a],"exit")
        f=a.copy()
        ImageDraw.Draw(f).rectangle((130,440,310,452),fill=(180,180,150))
        _,folders=comparison([a,a],[f,f],[a,a],"hiddenFolders")
        validate_pair({"exit":exit,"hiddenFolders":folders})
        self.assertRaises(RuntimeError,validate_pair,{"exit":folders,"hiddenFolders":exit})
        folders=dict(folders);folders["native_region"]=[130,526,310,543]
        self.assertRaises(RuntimeError,validate_pair,{"exit":exit,"hiddenFolders":folders})
    def test_measured_linux_geometry_and_invalid_placement(self):
        a=Image.new("RGB",(960,720),(10,20,30))
        b=a.copy();f=a.copy()
        ImageDraw.Draw(b).rectangle((458,489,504,509),fill=(200,180,90))
        ImageDraw.Draw(f).rectangle((16,337,271,361),fill=(180,180,150))
        _,exit=comparison([a,a],[b,b],[a,a],"exit")
        _,folders=comparison([a,a],[f,f],[a,a],"hiddenFolders")
        validate_pair({"exit":exit,"hiddenFolders":folders})
        f=a.copy()
        ImageDraw.Draw(f).rectangle((16,100,271,124),fill=(180,180,150))
        self.assertRaises(RuntimeError,comparison,[a,a],[f,f],[a,a],"hiddenFolders")
        folders=dict(folders);folders["native_region"]=[16,450,272,475]
        self.assertRaises(RuntimeError,validate_pair,{"exit":exit,"hiddenFolders":folders})
if __name__=="__main__":unittest.main()
