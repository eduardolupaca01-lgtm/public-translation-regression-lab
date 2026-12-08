import io,sys,tempfile,unittest
from pathlib import Path
from launch_folder import command,validate_folder,run_logged

class Launcher(unittest.TestCase):
    def test_argument_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"gui (prueba) & subtitulos ! 日本語"
            p.mkdir()
            self.assertEqual(validate_folder(str(p)),p.resolve())
            argv=command(sys.executable,p,"1")
            self.assertEqual(argv[3],str(p))
            self.assertEqual(argv[4:],["--limit","1"])
            self.assertEqual(command(sys.executable,p,"2")[4:],["--scan-only"])
            self.assertEqual(command(sys.executable,p,"3")[4:],[])
            self.assertEqual(command(sys.executable,p,"4")[4:],["--limit","1","--backend","neural"])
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

if __name__=="__main__":unittest.main()
