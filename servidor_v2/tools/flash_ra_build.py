#!/usr/bin/env python3
"""Pinned public toolchain, independent AS3 adapter, auditable package manifest."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,stat,subprocess,tarfile,urllib.request,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PINS={
 'haxe-4.3.7-win64.zip':('https://github.com/HaxeFoundation/haxe/releases/download/4.3.7/haxe-4.3.7-win64.zip','29f7acb0fb9fc66a2b9f6bd9453af3474ccb14ebd9fd0142f351d7311c4010c9'),
 'haxe-4.3.7-linux64.tar.gz':('https://github.com/HaxeFoundation/haxe/releases/download/4.3.7/haxe-4.3.7-linux64.tar.gz','a156b3d039daa572f1f9329870ee753e3c39b7514fe8c818069323579659acca'),
 'ruffle-0.8.0-windows-x86_64.zip':('https://github.com/ruffle-rs/ruffle/releases/download/v0.8.0/ruffle-0.8.0-windows-x86_64.zip','7833834077b76700dd69e01c0dbd8e7fce735235da555a59f9e83f27793bcf82'),
 'ruffle-0.8.0-linux-x86_64.tar.gz':('https://github.com/ruffle-rs/ruffle/releases/download/v0.8.0/ruffle-0.8.0-linux-x86_64.tar.gz','3b11e856b7676fd95ec96175e252675b9a0dfdf9fe4de802f5a4196a399bfb79')}
FILES={'ruffle.exe','LICENSE.md','adapter.swf','launcher.exe'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dependency(name,dest,source=None):
 url,want=PINS[name];path=dest/name
 if source and (source/name).is_file():shutil.copyfile(source/name,path)
 else:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Servidor-Flash-RA01-build'}),timeout=120) as response,path.open('xb') as f:
   total=0
   while True:
    b=response.read(1024*1024)
    if not b:break
    total+=len(b)
    if total>64*1024*1024:raise RuntimeError('FLASH_DEPENDENCY_LIMIT')
    f.write(b)
 if sha(path)!=want:raise RuntimeError('FLASH_DEPENDENCY_HASH')
 return path

def unpack(path,dest):
 dest.mkdir()
 if path.suffix=='.zip':
  with zipfile.ZipFile(path) as z:
   for n in z.namelist():
    if '\\' in n or n.startswith('/') or '..' in Path(n).parts:raise RuntimeError('FLASH_ARCHIVE_PATH')
   z.extractall(dest)
 else:
  with tarfile.open(path) as t:t.extractall(dest,filter='data')

def prepare(out,source=None):
 out.mkdir(parents=True,exist_ok=False);assets=out/'package';assets.mkdir()
 win=os.name=='nt';hname='haxe-4.3.7-win64.zip' if win else 'haxe-4.3.7-linux64.tar.gz'
 h=dependency(hname,out,source);unpack(h,out/'haxe')
 haxe=next((out/'haxe').rglob('haxe.exe' if win else 'haxe'))
 if not win:haxe.chmod(0o700)
 for cls,folder,target in [('FlashRA','haxe',assets/'adapter.swf'),('Fixture','testdata',out/'fixture.swf')]:
  subprocess.run([str(haxe),'-cp',str(ROOT/'flash_ra'/folder),'-main',cls,'--swf',str(target),'--swf-version','11','-D','swf-header=800:600:30:111111'],check=True,timeout=90)
 runtime=dependency('ruffle-0.8.0-windows-x86_64.zip',out,source);unpack(runtime,out/'ruffle-win')
 ruffle=next((out/'ruffle-win').rglob('ruffle.exe'));shutil.copyfile(ruffle,assets/'ruffle.exe')
 license=next((out/'ruffle-win').rglob('LICENSE.md')).read_bytes()
 hlicenses=list((out/'haxe').rglob('LICENSE.txt'))
 if not hlicenses:hlicenses=list((out/'haxe').rglob('LICENSE'))
 if not hlicenses:raise RuntimeError('FLASH_HAXE_LICENSE_MISSING')
 license+=b'\n\n--- Haxe standard library license (adapter runtime) ---\n'+hlicenses[0].read_bytes()
 (assets/'LICENSE.md').write_bytes(license)
 if not win:
  r=dependency('ruffle-0.8.0-linux-x86_64.tar.gz',out,source);unpack(r,out/'ruffle-linux');next((out/'ruffle-linux').rglob('ruffle')).chmod(0o700)
 pins={n:sha(assets/n) for n in ('ruffle.exe','adapter.swf','LICENSE.md')}
 code='// Code generated from hash-verified public dependencies and compiled adapter.\npackage flashra\nfunc init(){BuiltPins=map[string]string{'+''.join(json.dumps(n)+':'+json.dumps(v)+',' for n,v in sorted(pins.items()))+'}}\n'
 (ROOT/'flash_ra/catalog_generated.go').write_text(code,encoding='utf8')
 (out/'dependency-receipt.json').write_text(json.dumps({'pins':pins,'compiler_sha256':PINS[hname][1],'runtime_sha256':PINS['ruffle-0.8.0-windows-x86_64.zip'][1]},indent=2)+'\n')
 print('FLASH_TOOLCHAIN_AND_ADAPTER_READY')

def seal(folder,launcher):
 if not launcher.is_file() or launcher.read_bytes()[:2]!=b'MZ':raise RuntimeError('FLASH_LAUNCHER_INVALID')
 shutil.copyfile(launcher,folder/'launcher.exe')
 receipt={name:sha(folder/name) for name in sorted(FILES)}
 (folder.parent/'flash-package.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
 validated_package(folder)

def validated_package(folder):
 if folder.is_symlink() or not folder.is_dir():raise RuntimeError('FLASH_PACKAGE_PATH')
 if {p.name for p in folder.iterdir()}!=FILES:raise RuntimeError('FLASH_PACKAGE_SET')
 expected=json.loads((folder.parent/'flash-package.json').read_text())
 if set(expected)!=FILES:raise RuntimeError('FLASH_PACKAGE_RECEIPT')
 for n in FILES:
  p=folder/n
  if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=128*1024*1024 or sha(p)!=expected[n]:raise RuntimeError('FLASH_PACKAGE_HASH')
 return {n:folder/n for n in FILES}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--dependencies',type=Path);p.add_argument('--seal',type=Path)
 a=p.parse_args()
 if a.seal:seal(a.out/'package',a.seal)
 else:prepare(a.out,a.dependencies)
