"""Verify official Japanese locale on x86 with a real Japanese executable name."""
import ctypes,hashlib,shutil,sys,tempfile,time
from pathlib import Path
from locale_compat import Locale,needs_locale,x86
def main():
    with tempfile.TemporaryDirectory(prefix='ia-locale-test-') as d:
        root=Path(d);p=root/'ゲーム日本語.exe';shutil.copy2(sys.argv[1],p)
        raw=p.read_bytes();assert x86(raw)
        assert needs_locale(p,raw,1252,forced=True)
        original=hashlib.sha256(raw).hexdigest();helper=Locale(sys.argv[2])
        try:
            proc=helper.spawn(p,('-debugwin=no','-dbstyle=auto','-waitvsync=yes'))
            started=time.monotonic();marker=root/'ansi-started.txt'
            while not marker.exists() and time.monotonic()-started<12:time.sleep(.1)
            assert marker.exists(),'LOCALE_ORIGINAL_NOT_LAUNCHED'
            assert p.name in marker.read_bytes().decode('cp932'), 'ORIGINAL_JAPANESE_NAME'
            while not (root/'ansi-acp.txt').exists() and time.monotonic()-started<13:time.sleep(.1)
            assert (root/'ansi-acp.txt').read_text().strip()=='932'
            cmd=(root/'ansi-args.txt').read_bytes().decode('cp932')
            assert all(v in cmd for v in ('-debugwin=no','-dbstyle=auto','-waitvsync=yes')),cmd
            assert hashlib.sha256(p.read_bytes()).hexdigest()==original
            assert proc.wait(timeout=10)==0
            print('KIRIKIRI_REAL_JAPANESE_CP932_ORIGINAL_ARGV_OK',round((time.monotonic()-started)*1000),flush=True)
        finally:helper.close()
if __name__=='__main__':main()
