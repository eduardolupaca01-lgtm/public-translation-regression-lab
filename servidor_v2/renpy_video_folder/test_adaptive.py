"""Regression for the exact 'Zona oculta grande' guard in the direct exporter."""
import argparse,tempfile,unittest
from pathlib import Path
import cv2,numpy as np
from folder_video import HERE  # configure source/package import paths
from direct_core import local_repair
from neural import Lama

class Spy:
    def __init__(self):self.calls=0
    def fill(self,im,mask):
        self.calls+=1
        out=im.copy();out[mask>0]=(70,100,140);return out

def scene(big):
    im=np.full((128,192,3),(70,100,140),dtype=np.uint8)
    mask=np.zeros(im.shape[:2],np.uint8)
    if big:mask[40:88,72:120]=1
    else:mask[60:63,95:98]=1
    im[mask>0]=255
    g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    clean=cv2.inpaint(g,mask,3,cv2.INPAINT_TELEA)
    yy,xx=np.mgrid[:128,:192].astype(np.float32)
    return im,mask,g,clean,(xx,yy)

def apply(big,model,aggressive=False):
    im,mask,g,clean,grid=scene(big)
    out,a,b=local_repair(im,mask,[],g,clean,grid,model,aggressive)
    assert a==0 and b==int(mask.sum())
    assert np.array_equal(im[mask==0],out[mask==0])
    return im,mask,out

class Adaptive(unittest.TestCase):
    def test_old_failure_escalates(self):
        with self.assertRaisesRegex(ValueError,"Zona oculta grande"):
            apply(True,None)
        model=Spy();im,mask,out=apply(True,model)
        self.assertEqual(model.calls,1)
        self.assertTrue(np.all(out[mask>0]==[70,100,140]))
    def test_small_holes_do_not_use_model(self):
        model=Spy();apply(False,model)
        self.assertEqual(model.calls,0)
    def test_model_cannot_change_other_pixels(self):
        class Bad(Spy):
            def fill(self,im,mask):return np.zeros_like(im)
        with self.assertRaisesRegex(ValueError,"reconstruccion invalida"):
            apply(True,Bad())

def real():
    with tempfile.TemporaryDirectory(prefix="r3-folder-lama-") as tmp:
        model=Lama(Path(tmp)/"models")
        im,mask,out=apply(True,model)
        assert model.calls>0
        assert np.mean(np.abs(out[mask>0].astype(float)-np.array([70,100,140])))<55
        print("R3_FOLDER_REAL_LAMA_FALLBACK_PASS",model.provider,model.calls,flush=True)

if __name__=="__main__":
    import sys
    if "--real" in sys.argv:real()
    else:unittest.main()
