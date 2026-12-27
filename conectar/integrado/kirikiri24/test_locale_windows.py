"""Verify official Japanese locale on x86 with a real Japanese executable name."""
import ctypes,hashlib,shutil,sys,tempfile,time
from pathlib import Path
from locale_compat import Locale,needs_locale,x86
from winlaunch import Tracker,processes,window_pid
def check(name):
    with tempfile.TemporaryDirectory(prefix='ia-locale-test-') as d:
        root=Path(d)/'New folder'/'Game 日本語';root.mkdir(parents=True);p=root/name;shutil.copy2(sys.argv[1],p)
        raw=p.read_bytes();assert x86(raw)
        assert needs_locale(p,raw,1252,forced=True)
        original=hashlib.sha256(raw).hexdigest();helper=Locale(sys.argv[2])
        try:
            preexisting=set(processes())
            import subprocess
            from xml.etree import ElementTree as ET
            # The old no-space fixtures missed LEProc's lossy argument join.
            flags=('-debugwin=no','-dbstyle=auto','-waitvsync=yes','-startup=E:/Parent with spaces/Nested 日本語/IA Traductora/boot.tjs','-example=O"Brien & test')
            proc=helper.spawn(p,flags)
            saved=ET.parse(helper.root/'LEConfig.xml').findtext('.//Parameter')
            assert saved==subprocess.list2cmdline(list(flags))
            started=time.monotonic();marker=root/'ansi-started.txt'
            while not marker.exists() and time.monotonic()-started<12:time.sleep(.1)
            assert marker.exists(),'LOCALE_ORIGINAL_NOT_LAUNCHED'
            assert p.name in marker.read_bytes().decode('cp932'), 'ORIGINAL_JAPANESE_NAME'
            while not (root/'ansi-acp.txt').exists() and time.monotonic()-started<13:time.sleep(.1)
            assert (root/'ansi-acp.txt').read_text().strip()=='932'
            assert (root/'ansi-script.txt').read_text('utf8')=='"表"', 'CP932_LITERAL_BACKSLASH'
            print('KIRIKIRI_REAL_CP932_QUOTED_CHARACTER_OK',flush=True)
            cmd=(root/'ansi-args.txt').read_bytes().decode('cp932')
            expected=subprocess.list2cmdline(list(flags))
            assert cmd.endswith(' '+expected),(cmd,expected)
            print('KIRIKIRI_REAL_CP932_SPACE_QUOTE_ARGUMENTS_OK',flush=True)
            assert hashlib.sha256(p.read_bytes()).hexdigest()==original
            tracker=Tracker(p,proc,preexisting,p,window_hint=lambda:int((root/'ansi-hwnd.txt').read_text()),helper=True)
            until=time.monotonic()+2
            while time.monotonic()<until and not (root/'ansi-pid.txt').exists():time.sleep(.05)
            child=int((root/'ansi-pid.txt').read_text())
            assert child!=proc.pid
            while time.monotonic()<until:
                tracker.tick()
                if child in tracker.live:break
                time.sleep(.05)
            while time.monotonic()<until and not (root/'ansi-hwnd.txt').exists():time.sleep(.05)
            assert (root/'ansi-hwnd.txt').exists(),'LOCALE_CHILD_NO_WINDOW'
            hwnd=int((root/'ansi-hwnd.txt').read_text())
            assert window_pid(hwnd)==child
            tracker.tick()
            assert child in tracker.live and proc.pid not in tracker.live and tracker.pid==child,(child,tracker.live,tracker.pid)
            print('KIRIKIRI_LOCALE_CHILD_PID_VERIFIED',child,flush=True)
            assert proc.wait(timeout=10)==0
            print('KIRIKIRI_REAL_JAPANESE_CP932_ORIGINAL_ARGV_OK',round((time.monotonic()-started)*1000),flush=True)
        finally:helper.close()
if __name__=='__main__':
    check('ゲーム日本語.exe')
    check('Latin Game.eXe')
    print('KIRIKIRI_REAL_LATIN_FILENAME_WITH_CP932_OK',flush=True)
