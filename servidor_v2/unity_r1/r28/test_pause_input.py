import ctypes
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import native_keyboard as k
import pause_evidence as p
import popup_evidence as pop
import qa_profile as q

HEADER="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"

def row(text,x=10,y=10,w=40,h=15,n=1):
    return "5\t1\t1\t1\t1\t%d\t%d\t%d\t%d\t%d\t95\t%s\n"%(n,x,y,w,h,text)

class KeyTests(unittest.TestCase):
    def test_win32_abi_and_physical_scan_flags(self):
        self.assertEqual(ctypes.sizeof(k.INPUT),40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
        down=k.packet(0x1B,1,"scan")
        up=k.packet(0x1B,1,"scan",True)
        self.assertEqual((down.type,down.value.ki.wVk,down.value.ki.wScan,down.value.ki.dwFlags),(1,0,1,8))
        self.assertEqual(up.value.ki.dwFlags,10)
        fallback=k.packet(0x1B,1,"virtual-with-scan")
        self.assertEqual((fallback.value.ki.wVk,fallback.value.ki.wScan,fallback.value.ki.dwFlags),(27,1,0))
        with self.assertRaises(ValueError):
            k.packet(0x1B,0,"scan")

    def fake(self):
        events=[];state=[False]
        def send(item):
            flags=item.value.ki.dwFlags
            events.append(flags)
            state[0]=not bool(flags&2)
            return 1
        api=SimpleNamespace(map=lambda vk:k.KEYS[vk],down=lambda vk:state[0],send=send)
        desktop=SimpleNamespace(require=lambda hwnd:None)
        return k.Keyboard(desktop,api),events,state,desktop

    def test_accepted_down_and_release_do_not_claim_game_action(self):
        keyboard,events,state,_=self.fake()
        result=keyboard.press(123,0x1B,hold=.10)
        self.assertEqual(events,[8,10])
        self.assertFalse(state[0])
        self.assertFalse(result["game_action_proven"])
        self.assertTrue(result["down_observed"] and result["released"])

    def test_release_even_when_window_ownership_changes(self):
        keyboard,events,state,desktop=self.fake()
        def require(hwnd):
            if state[0]:
                raise RuntimeError("wrong-input-window")
        desktop.require=require
        with self.assertRaisesRegex(RuntimeError,"wrong-input-window"):
            keyboard.press(123,0x1B,hold=.10)
        self.assertEqual(events,[8,10])
        self.assertFalse(state[0])

class PauseTests(unittest.TestCase):
    def setUp(self):
        self.img=Image.new("RGB",(960,720),"white")

    def read(self,rows,expected=None,opposite=None):
        def run(img,psm,deadline,name):
            return rows.get(name.split("-")[1],HEADER)
        return p.read_pause(SimpleNamespace(read=run),self.img,
               expected or {"resume":"Continuación","settings":"Configuración"},
               opposite or {"resume":"Resume","settings":"Settings"},10**12)

    def test_native_prefab_disjoint_pause_rows(self):
        regions=p.pause_regions(960,720)
        self.assertLessEqual(regions["resume"][3],regions["settings"][1])
        self.assertLessEqual(regions["settings"][3],regions["back"][1])
        for key,y in (("resume",362),("settings",422),("back",482)):
            x1,y1,x2,y2=regions[key]
            self.assertTrue(x1<480<x2 and y1<y<y2)

    def test_spanish_actual_same_frame_and_marker(self):
        r=self.read({"resume":HEADER+row("Continuación",w=100),
                     "settings":HEADER+row("Configuración",w=120),
                     "back":HEADER+row("Back")+row("to",x=55,n=2)+row("Menu",x=100,n=3)})
        self.assertTrue(p.accepted(r,{"resume":"Continuación","settings":"Configuración"}))
        self.assertTrue(r["marker"])
        self.assertTrue(p.has_pause_signal(r))

    def test_foreign_language_or_partial_does_not_pass_or_toggle(self):
        r=self.read({"resume":HEADER+row("Resume",w=80)})
        self.assertFalse(p.accepted(r,{"resume":"Continuación","settings":"Configuración"}))
        self.assertTrue(p.has_pause_signal(r))
        self.assertIn("Resume",r["opposite"])
        r=self.read({"back":HEADER+row("Back")+row("to",x=55,n=2)+row("Menu",x=100,n=3)})
        self.assertTrue(p.has_pause_signal(r))
        self.assertFalse(p.accepted(r,{"resume":"Continuación","settings":"Configuración"}))

    def test_missing_ocr_not_positive(self):
        r=self.read({"resume":None,"settings":None,"back":None})
        self.assertFalse(r["complete"])
        self.assertFalse(p.has_pause_signal(r))

    def test_original_popup_does_not_reject_expected_english(self):
        rows={"warning":HEADER+row("erased"),
              "confirm":HEADER+row("New")+row("game",x=54,n=2),
              "continue":HEADER+row("Continue",w=100)}
        reader=SimpleNamespace(read=lambda img,psm,deadline,name:rows.get(name.split("-")[1],HEADER))
        result=pop.read_popup(reader,self.img,"New Game","Continue",10**12,"Juego nuevo","Continuar")
        self.assertFalse(result["conflict"])
        self.assertEqual(set(result["hits"]),{"warning","confirm","continue"})

class SeedTests(unittest.TestCase):
    def test_reset_only_exact_owned_empty_backup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            seed=q.write_seed(root)
            backup=root/"save.chop.bak"
            backup.write_bytes(b"foreign")
            state=q.snapshot(root)
            with self.assertRaisesRegex(ValueError,"reset-refused"):
                q.reset_baseline_seed(root,seed,state)
            self.assertEqual(backup.read_bytes(),b"foreign")
            backup.write_bytes(b"")
            state=q.snapshot(root)
            self.assertEqual(q.reset_baseline_seed(root,seed,state),seed)
            self.assertFalse(backup.exists())
            self.assertEqual(q.snapshot(root),seed)

if __name__=="__main__":
    unittest.main()
