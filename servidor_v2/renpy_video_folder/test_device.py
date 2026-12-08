"""Explicit provider routing, real CPU model, and simulated GPU failure."""
import argparse,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from folder_video import output_root,HERE
from device_backend import FolderLama,requested_providers,session_options,device_report,CPU,DML
from neural import Lama
import onnxruntime as ort

class DeviceTests(unittest.TestCase):
    def test_provider_routing(self):
        self.assertEqual(requested_providers("cpu",[DML,CPU]),[CPU])
        self.assertEqual(requested_providers("hybrid",[DML,CPU]),[DML,CPU])
        self.assertEqual(requested_providers("gpu",[CPU]),[CPU])
        opts=session_options(ort,True)
        self.assertFalse(opts.enable_mem_pattern)
        self.assertEqual(opts.execution_mode,ort.ExecutionMode.ORT_SEQUENTIAL)
    def test_init_fallback(self):
        class Stub(FolderLama):
            def _open(self,force_cpu=False):
                if not force_cpu:raise RuntimeError("simulated DML allocation error")
                self.session=object();self.provider=CPU
        m=Stub(Path("unused"),"hybrid");m.init()
        self.assertEqual(m.provider,CPU);self.assertIn("allocation",m.fallback)
    def test_runtime_fallback(self):
        class Stub(FolderLama):
            def _open(self,force_cpu=False):
                self.session=object();self.provider=CPU if force_cpu else DML
        m=Stub(Path("unused"),"hybrid")
        im=np.zeros((16,16,3),np.uint8);mask=np.zeros((16,16),np.uint8);mask[3:5,3:5]=1
        def run(self,im,mask):
            if self.provider==DML:raise RuntimeError("simulated GPU failure")
            self.calls+=1
            return im.copy()
        with patch.object(Lama,"fill",run):
            m.fill(im,mask)
        self.assertEqual(m.provider,CPU);self.assertEqual(m.used_providers,{CPU})
        self.assertIn("GPU failure",m.fallback)
    def test_isolation(self):
        root=Path("Videos")
        self.assertEqual(output_root(root,"ja").name,"Videos_R3_FIX5_JA_ES")
        self.assertEqual(output_root(root,"en").name,"Videos_R3_FIX5_EN_ES")
        self.assertNotEqual(output_root(root,"ja"),root.with_name("Videos_R3_ES"))

def real(dml_build=False):
    runtime=device_report()
    print("R3_FIX5_RUNTIME",runtime,flush=True)
    if dml_build:assert DML in runtime["available_providers"],runtime
    with tempfile.TemporaryDirectory(prefix="r3-fix5-model-") as tmp:
        m=FolderLama(Path(tmp)/"models","cpu")
        try:
            im=np.full((128,192,3),(70,100,140),np.uint8);mask=np.zeros(im.shape[:2],np.uint8)
            mask[40:88,72:120]=1;im[mask>0]=255
            out=m.fill(im,mask)
            assert m.calls>0 and m.provider==CPU
            assert np.array_equal(out[mask==0],im[mask==0])
            assert np.mean(np.abs(out[mask>0].astype(float)-np.array([70,100,140])))<55
            print("R3_FIX5_REAL_LAMA_CPU_PASS",m.report(),flush=True)
        finally:m._drop()

if __name__=="__main__":
    import sys
    if "--real" in sys.argv:real("--dml-build" in sys.argv)
    else:unittest.main()
