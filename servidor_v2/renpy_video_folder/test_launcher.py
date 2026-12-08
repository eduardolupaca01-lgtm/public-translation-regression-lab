import io,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from launch_folder import command,validate_folder,run_logged,logline

class Launcher(unittest.TestCase):
    def test_argument_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"gui (prueba) & subtitulos ! 日本語"
            p.mkdir()
            self.assertEqual(validate_folder(str(p)),p.resolve())
            argv=command(sys.executable,p,"1")
            self.assertEqual(argv[3],str(p))
            self.assertEqual(argv[4:],["--limit","1","--lang","en","--device","cpu"])
            self.assertEqual(command(sys.executable,p,"2")[4:],["--scan-only","--lang","en","--device","cpu"])
            self.assertEqual(command(sys.executable,p,"3")[4:],["--lang","en","--device","cpu"])
            self.assertEqual(command(sys.executable,p,"4","ja","hybrid")[4:],["--limit","1","--backend","neural","--lang","ja","--device","hybrid"])
            self.assertEqual(command(sys.executable,p,"5","ja","hybrid")[3:],["--device","hybrid"])
            self.assertEqual(command(sys.executable,p,"6","ja","hybrid")[4:],["--lang","ja","--device","hybrid","--preview-seconds","30"])
            self.assertEqual(command(sys.executable,p,"7","ja","hybrid")[-2:],["--preview-seconds","0"])
            self.assertEqual(command(sys.executable,p,"8","ja","hybrid")[-2:],["--seconds","30"])
            self.assertTrue(command(sys.executable,p,"9","ja","hybrid")[2].endswith("fresh_preview.py"))
            self.assertEqual(command(sys.executable,p,"9","ja","hybrid")[4:],["--lang","ja","--device","hybrid","--seconds","30"])
    def test_cancel_and_file(self):
        self.assertIsNone(validate_folder(""))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a.webm";p.touch()
            with self.assertRaises(ValueError):validate_folder(str(p))
    def test_logged_process(self):
        log=io.StringIO()
        sample="gui (test) & ! 日本語"
        code=run_logged([sys.executable,"-c","import sys; print(sys.argv[1]); sys.exit(7)",sample],log)
        self.assertEqual(code,7)
        self.assertIn(sample,log.getvalue())

    def test_legacy_cp1252_preserves_unicode_and_exit_code(self):
        # Reproduce the exact Windows CI failure even on UTF-8 Linux.
        raw=io.BytesIO()
        console=io.TextIOWrapper(raw,encoding="cp1252",errors="strict",write_through=True)
        log=io.StringIO()
        sample="gui (prueba) & ! 日本語 — español"
        try:
            with redirect_stdout(console):
                logline(log,"Carpeta: "+sample)
                code=run_logged([sys.executable,"-c","import sys; print(sys.argv[1]); sys.exit(7)",sample],log)
            self.assertEqual(code,7)
            self.assertEqual(log.getvalue().count(sample),2)
            self.assertIn(b"\\u65e5",raw.getvalue())
            self.assertIn("español".encode("cp1252"),raw.getvalue())
        finally:console.detach()

    def test_real_subprocess_with_unicode_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"gui (prueba) & ! 日本語"
            p.mkdir()
            log=io.StringIO()
            code=run_logged([sys.executable,"-c","import pathlib,sys; p=pathlib.Path(sys.argv[1]); assert p.is_dir(); print(p.name)",str(p)],log)
            self.assertEqual(code,0)
            self.assertIn(p.name,log.getvalue())

if __name__=="__main__":unittest.main()
