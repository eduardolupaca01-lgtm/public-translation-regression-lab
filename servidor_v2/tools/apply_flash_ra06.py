#!/usr/bin/env python3
"""Verified Flash-only RA06 overlay; all previous engine source pins remain intact."""
import hashlib,json
from pathlib import Path
import apply_flash_ra05 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP='.flash-ra06-source-state.json'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(raw):return raw.replace(b'\r\n',b'\n')
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        expected=json.loads(stamp.read_text('utf8'))
        if not expected or any(sha((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError('FLASH_RA06_SOURCE_RECEIPT_CHANGED')
        print('FLASH_RA06_SOURCE_RECEIPT_VERIFIED');return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text('utf8'))
    manifest=json.loads((root/'tools/flash_ra06_sources.json').read_text('utf8'))
    updates={}
    for path,entry in manifest.items():
        if not (path.startswith(('worker/flash_ra_','flash_ra/','cmd/servidor/flash_ra','cmd/servidor/ui_flash','tools/probe_flash_','tools/test_flash_','tools/flash_ra_glyph_build.py','tests/test_flash_'))):
            raise RuntimeError('FLASH_RA06_SOURCE_SCOPE')
        target=root/path
        if entry['before'] is None:
            if target.exists():raise RuntimeError('FLASH_RA06_NEW_FILE_EXISTS:'+path)
        elif sha(canonical(target.read_bytes()))!=entry['before']:
            raise RuntimeError('FLASH_RA06_BASE_CHANGED:'+path)
        payload=canonical((root/'tools/flash_ra06_overlay'/(path+'.src')).read_bytes())
        if sha(payload)!=entry['after']:raise RuntimeError('FLASH_RA06_OVERLAY_CHANGED:'+path)
        updates[path]=payload
    for path,raw in updates.items():
        target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    paths=set(old)|set(updates)|{'tools/flash_ra06_overlay/'+p+'.src' for p in updates}|{'tools/apply_flash_ra06.py','tools/flash_ra06_sources.json','docs/FLASH_RA06_EXPERIMENTAL.md'}
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+'\n')
    print('FLASH_RA06_SOURCE_COMPOSED',len(paths))
if __name__=='__main__':apply()
