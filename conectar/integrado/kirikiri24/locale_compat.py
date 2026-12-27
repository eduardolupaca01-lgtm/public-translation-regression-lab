"""Opt-in-by-installation Japanese locale for legacy x86 programs only.
Uses an unchanged, hash-pinned official Locale Emulator release, privately.
No system locale change, no elevation, no installer, no updater.
"""
import hashlib,io,os,struct,tempfile,zipfile,sys,subprocess
from xml.sax.saxutils import escape
from pathlib import Path
from winlaunch import clean_environment,legacy_ansi,representable,LaunchPath
LE_HASH='808ff584426d52cc775ad6406da00622f454be95bd4c8fbca42eef4b7235ad5c'
LE_GUID='6a97aa5c-d8ae-42d3-8e20-b63d9f8a67ce'
LE_FILES={'LEProc.exe','LoaderDll.dll','LocaleEmulator.dll'}
LE_CONFIG=f'''<?xml version="1.0" encoding="utf-8"?>
<LEConfig><Profiles><Profile Name="IA Japanese" Guid="{LE_GUID}" MainMenu="false"><Parameter></Parameter><Location>ja-JP</Location><Timezone>Tokyo Standard Time</Timezone><RunAsAdmin>false</RunAsAdmin><RedirectRegistry>true</RedirectRegistry><IsAdvancedRedirection>false</IsAdvancedRedirection><RunWithSuspend>false</RunWithSuspend></Profile></Profiles></LEConfig>'''

def x86(raw):
    try:
        p=struct.unpack_from('<I',raw,0x3c)[0]
        return raw[:2]==b'MZ' and raw[p:p+4]==b'PE\0\0' and struct.unpack_from('<H',raw,p+4)[0]==0x14c
    except (struct.error,IndexError):return False

def locale_reason(exe,raw,acp,profile=None,forced=False,disabled=False):
    """Return the reason for requesting CP932, or an empty string.
    A Latin filename and even some Unicode imports coexist with old ANSI KAG.
    Limit inference to legacy x86, with actual game-resource evidence.
    """
    if disabled or not x86(raw):return ''
    if forced:return 'manual'
    if acp==932:return ''
    prof=profile or {}
    dbcs=all(x in raw for x in (b'GetCommandLineA',b'GetModuleFileNameA',b'GetACP',b'IsDBCSLeadByte',b'MultiByteToWideChar')) and b'GetCommandLineW' not in raw
    if (legacy_ansi(raw) or dbcs) and not representable(exe,acp) and representable(Path(exe).name,932):
        return 'ruta-ansi'
    if dbcs and prof.get('cp932_scripts'):return 'tjs-cp932'
    if dbcs and prof.get('has_xp3') and not prof.get('native_verified'):
        return 'xp3-ansi-mixto' if b'GetModuleFileNameW' in raw else 'xp3-ansi'
    return ''

def needs_locale(exe,raw,acp,forced=False,profile=None,disabled=False):
    return bool(locale_reason(exe,raw,acp,profile,forced,disabled))

def profile_config(flags=()):
    # LEProc 2.5 joins command arguments with spaces and does not quote
    # them again. Its profile Parameter field is passed verbatim instead.
    # Serialize the arguments once, with Windows quoting and XML escaping.
    command=subprocess.list2cmdline(list(flags))
    if any(c in command for c in "\x00\r\n"):raise ValueError('LOCALE_ARGUMENT')
    return LE_CONFIG.replace('<Parameter></Parameter>','<Parameter>'+escape(command)+'</Parameter>')

class Locale:
    def __init__(self,archive=None):
        src=Path(archive or Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'Locale.Emulator.2.5.0.1.zip')
        data=src.read_bytes()
        if hashlib.sha256(data).hexdigest()!=LE_HASH:raise ValueError('LOCALE_JP_HASH')
        self.tmp=tempfile.TemporaryDirectory(prefix='ia-kiri-locale-')
        self.root=Path(self.tmp.name)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in LE_FILES:
                    matches=[q for q in z.infolist() if Path(q.filename).name==n and not q.is_dir()]
                    if len(matches)!=1 or matches[0].file_size>4<<20:raise ValueError('LOCALE_JP_COMPONENT')
                    (self.root/n).write_bytes(z.read(matches[0]))
            # This release ships LECommonLibrary inside the installer resource,
            # extracted without running its installer during the build.
            common=src.with_name('LECommonLibrary.dll').read_bytes()
            pin=src.with_name('locale-common.sha256').read_text('ascii').strip()
            if len(common)>4<<20 or common[:2]!=b'MZ' or hashlib.sha256(common).hexdigest()!=pin:raise ValueError('LOCALE_COMMON_HASH')
            (self.root/'LECommonLibrary.dll').write_bytes(common)
            (self.root/'LEConfig.xml').write_text(LE_CONFIG,encoding='utf-8')
        except Exception:self.close();raise
    def spawn(self,exe,flags=()):
        (self.root/'LEConfig.xml').write_text(profile_config(flags),encoding='utf-8')
        return subprocess.Popen([str(self.root/'LEProc.exe'),'-runas',LE_GUID,str(exe)],cwd=str(Path(exe).parent),env=clean_environment())
    def close(self):self.tmp.cleanup()
