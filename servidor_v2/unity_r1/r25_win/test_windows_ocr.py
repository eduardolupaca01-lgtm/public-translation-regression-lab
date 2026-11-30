import subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from windows_ocr import FileReader,reader_environment,reader_paths,scoped_reader

class WindowsOcrContracts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.exe=self.root/"tesseract.exe";self.exe.write_bytes(b"test")
        self.data=self.root/"tessdata";self.data.mkdir()
        for name in ("eng","spa"):(self.data/(name+".traineddata")).write_bytes(b"test")
        self.image=Image.new("RGB",(160,80),"white")
        self.reader=FileReader(self.exe,self.data,self.root,lambda img:[img,img],{"PATH":"system","GITHUB_TOKEN":"hidden"})
    def successful(self,args,**kw):
        self.assertEqual(kw["stdin"],subprocess.DEVNULL)
        self.assertEqual(kw["stdout"],subprocess.DEVNULL)
        self.assertNotIn("input",kw)
        self.assertEqual(kw["timeout"],45)
        self.assertEqual(kw["env"]["OMP_THREAD_LIMIT"],"1")
        self.assertNotIn("GITHUB_TOKEN",kw["env"])
        self.assertEqual(Path(args[0]),self.exe.resolve())
        self.assertTrue(Path(args[1]).is_file())
        self.assertIn("--tessdata-dir",args)
        self.assertIn("eng+spa",args)
        self.assertNotIn("stdin",args)
        Path(args[2]).with_suffix(".txt").write_text("Lectura exacta: español F6.\n",encoding="utf-8")
        return SimpleNamespace(returncode=0)
    def test_file_transport_preserves_engine_text_and_cleans_files(self):
        with patch("windows_ocr.subprocess.run",side_effect=self.successful):
            self.assertEqual(self.reader(self.image,"eng+spa"),["Lectura exacta: español F6.\n"]*2)
        self.assertEqual(self.reader.metrics()["attempt_counts"],{"completed":2})
        self.assertFalse(list(self.root.glob("ocr-*")))
    def test_timeout_falls_back_to_other_actual_variant(self):
        calls=[]
        def attempt(args,**kw):
            calls.append(args)
            if len(calls)==1:raise subprocess.TimeoutExpired(args,45)
            return self.successful(args,**kw)
        with patch("windows_ocr.subprocess.run",side_effect=attempt):
            self.assertEqual(self.reader(self.image,"eng+spa"),["Lectura exacta: español F6.\n"])
        self.assertEqual(self.reader.metrics()["attempt_counts"],{"timeout":1,"completed":1})
        self.assertFalse(list(self.root.glob("ocr-*")))
    def test_all_timeouts_fail_without_fabricating_readings(self):
        with patch("windows_ocr.subprocess.run",side_effect=subprocess.TimeoutExpired("tesseract",45)):
            with self.assertRaisesRegex(RuntimeError,"ocr-all-variants-failed:timeout,timeout"):
                self.reader(self.image,"eng+spa")
        self.assertFalse(list(self.root.glob("ocr-*")))
    def test_process_success_without_output_cannot_pass(self):
        with patch("windows_ocr.subprocess.run",return_value=SimpleNamespace(returncode=0)):
            with self.assertRaisesRegex(RuntimeError,"invalid-output"):
                self.reader(self.image,"eng+spa")
    def test_bad_input_and_missing_language_fail(self):
        with patch("windows_ocr.subprocess.run") as run:
            with self.assertRaises(ValueError):self.reader(self.image,"eng")
            with self.assertRaises(ValueError):self.reader(Image.new("L",(3000,2000)),"eng+spa")
            run.assert_not_called()
        (self.data/"spa.traineddata").unlink()
        self.assertRaises(ValueError,reader_paths,self.exe,self.data)
    def test_isolated_environment(self):
        env=reader_environment({"Path":"old","SystemRoot":"C:/Windows","GITHUB_TOKEN":"secret",
            "OPENAI_API_KEY":"secret","OMP_NUM_THREADS":"128","TESSDATA_PREFIX":"wrong"},self.exe,self.data)
        self.assertEqual(env["OMP_NUM_THREADS"],"1")
        self.assertEqual(env["TESSDATA_PREFIX"],str(self.data))
        self.assertEqual(env["SYSTEMROOT"],"C:/Windows")
        self.assertNotIn("GITHUB_TOKEN",env)
        self.assertNotIn("OPENAI_API_KEY",env)
    def test_scoped_transport_restores_approved_verifier_even_on_exception(self):
        def prior(*args):return ["prior"]
        module=SimpleNamespace(ocr=prior)
        with self.assertRaisesRegex(RuntimeError,"hold"):
            with scoped_reader(module,self.reader):
                self.assertIs(module.ocr,self.reader)
                raise RuntimeError("hold")
        self.assertIs(module.ocr,prior)

if __name__=="__main__":unittest.main()
