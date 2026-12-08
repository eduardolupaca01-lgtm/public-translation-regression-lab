#!/usr/bin/env python3
"""Flash-only RA10 layer on the exact approved R54 Fix11 composition."""
import hashlib,json
from pathlib import Path
import apply_servidor_r54_fix11 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP='.flash-ra10-source-state.json'
PATHS=["worker/flash_ra_runtime.py","flash_ra/haxe/FlashRA.hx","flash_ra/as2/FlashRA1.as","flash_ra/detect.go","flash_ra/launch_status.go","flash_ra/install.go","cmd/servidor/flash_ra.go","cmd/servidor/ui_flash_windows.go","tools/probe_flash_ra01_package.py"]
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(b):return b.replace(b'\r\n',b'\n')
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text('utf8'))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):
            raise RuntimeError('FLASH_RA10_SOURCE_RECEIPT_CHANGED')
        print('FLASH_RA10_SOURCE_VERIFIED');return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text('utf8'))
    pins=json.loads((root/'tools/flash_ra09_sources.json').read_text('utf8'))
    updates={}
    for path in PATHS:
        raw=(root/path).read_bytes()
        if sha(canonical(raw))!=pins[path]['after'] or old.get(path,sha(raw))!=sha(raw):
            raise RuntimeError('FLASH_RA10_BASE_CHANGED:'+path)
        overlay=root/'tools/flash_ra10_overlay'/(path+'.src')
        updates[path]=canonical(overlay.read_bytes())
    for path,raw in updates.items():(root/path).write_bytes(raw)
    extra={'tools/apply_flash_ra10.py','docs/FLASH_RA10_EXPERIMENTAL.md','tests/test_flash_ra10.py'}
    extra.update('tools/flash_ra10_overlay/'+p+'.src' for p in PATHS)
    allpaths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(allpaths)},indent=2,sort_keys=True)+'\n')
    print('FLASH_RA10_SOURCE_COMPOSED',len(allpaths))
if __name__=='__main__':apply()
