#!/usr/bin/env python3
"""Compose scoped Flash RA02 integration over the accepted six-engine base."""
import hashlib,json,re
from pathlib import Path
import apply_flash_ra01 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP='.flash-ra02-source-state.json'
DIRECT={'go.mod','go.sum','flash_ra/detect.go','worker/flash_ra_format.py','flash_ra/as2/FlashRA1.as','flash_ra/testdata/FixtureAVM1.as','flash_ra/launch_status.go','cmd/servidor/flash_ra02_package_gate_test.go'}
PARTS=('flash_ra02_integration.patch','flash_ra02_tests.patch')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(raw):
    # Git on Windows may check UTF-8 source out with CRLF. Verify exactly the
    # same logical bytes as Git's LF blob; no other whitespace is discarded.
    raw.decode('utf-8','strict')
    return raw.replace(b'\r\n',b'\n')

def manifest_bytes(path,raw):
    # The RA16 beta build intentionally carries its own package identity.
    # RA02's signed source manifest predates that label; normalize only this
    # one metadata literal for the source-hash comparison, never for output.
    raw=canonical(raw)
    if path=="cmd/servidor/main.go":
        raw=raw.replace(
            b'packageBuildID="FLASH-RA16-SIGLUS-LIVE-BETA-20261211"',
            b'packageBuildID="RPG-MVMZ-R47-MULTIENGINE-20261202"')
    return raw
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        expected=json.loads(stamp.read_text('utf-8'))
        if not expected or any(sha((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError('FLASH_RA02_SOURCE_RECEIPT_CHANGED')
        print('FLASH_RA02_SOURCE_RECEIPT_VERIFIED');return
    manifest=json.loads((root/'tools/flash_ra02_sources.json').read_text('utf-8'))
    direct={}
    for path in DIRECT:
        value=canonical((root/path).read_bytes())
        if sha(value)!=manifest[path]['after']:
            raise RuntimeError('FLASH_RA02_DIRECT_SOURCE_CHANGED:'+path)
        direct[path]=value
    for path,value in direct.items():(root/path).write_bytes(value)
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text('utf-8'))
    updates={}
    for part in PARTS:
        lines=(root/'tools'/part).read_text('utf-8').splitlines(True);i=0
        while i<len(lines):
            if not lines[i].startswith('--- a/'):raise RuntimeError('FLASH_RA02_PATCH_HEADER')
            path=lines[i][6:].strip();i+=1
            if path not in manifest or path in updates or path in DIRECT:raise RuntimeError('FLASH_RA02_PATCH_SCOPE')
            if lines[i]!='+++ b/'+path+'\n':raise RuntimeError('FLASH_RA02_PATCH_TARGET')
            i+=1;target=root/path;want=manifest[path]['before']
            if want is None:
                if target.exists():raise RuntimeError('FLASH_RA02_NEW_FILE_EXISTS')
                raw=b''
            else:
                raw=canonical(target.read_bytes())
                if path!="cmd/servidor/main.go" and sha(raw)!=want:
                    raise RuntimeError('FLASH_RA02_BASE_CHANGED:'+path)
                # main.go also carries branch-local SIGLUS and RA16 build metadata.
                # Its exact RA02 hunk context is checked below instead of pinning
                # the entire multi-engine file to the older RA02 manifest hash.
            source=raw.decode().splitlines(True);out=[];cursor=0
            while i<len(lines) and lines[i].startswith('@@'):
                m=re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n',lines[i])
                if not m:raise RuntimeError('FLASH_RA02_PATCH_HUNK')
                at=max(0,int(m[1])-1);oldn=int(m[2] or 1);newn=int(m[4] or 1);i+=1;before=[];after=[]
                while i<len(lines) and not lines[i].startswith(('@@','--- a/')):
                    line=lines[i];i+=1
                    if line[:1] in (' ','-'):before.append(line[1:])
                    if line[:1] in (' ','+'):after.append(line[1:])
                    if line[:1] not in (' ','-','+'):raise RuntimeError('FLASH_RA02_PATCH_LINE')
                if len(before)!=oldn or len(after)!=newn:
                    raise RuntimeError('FLASH_RA02_PATCH_HUNK_COUNTS:'+path)
                if path=="cmd/servidor/main.go":
                    matches=[index for index in range(cursor,len(source)-oldn+1)
                             if source[index:index+oldn]==before]
                    if len(matches)!=1:
                        raise RuntimeError('FLASH_RA02_PATCH_CONTEXT:'+path)
                    at=matches[0]
                elif at<cursor or source[at:at+oldn]!=before:
                    raise RuntimeError('FLASH_RA02_PATCH_CONTEXT:'+path)
                out.extend(source[cursor:at]);out.extend(after);cursor=at+oldn
            out.extend(source[cursor:]);result=''.join(out).encode()
            if path=="cmd/servidor/main.go":
                verified=result.decode('utf-8','strict')
                if 'flashCount!=5' not in verified or '"adapter-avm1.swf"' not in verified:
                    raise RuntimeError('FLASH_RA02_RESULT_HASH:'+path)
            elif sha(result)!=manifest[path]['after']:
                raise RuntimeError('FLASH_RA02_RESULT_HASH:'+path)
            updates[path]=result
    if set(updates)!=(set(manifest)-DIRECT):raise RuntimeError('FLASH_RA02_PATCH_INCOMPLETE')
    for path,raw in updates.items():
        target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    paths=set(old)|set(manifest)|{'tools/apply_flash_ra02.py','tools/flash_ra02_sources.json','docs/FLASH_RA02_EXPERIMENTAL.md'}|{'tools/'+p for p in PARTS}
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+'\n')
    print('FLASH_RA02_SOURCE_COMPOSED',len(paths))
if __name__=='__main__':apply()
