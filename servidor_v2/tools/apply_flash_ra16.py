#!/usr/bin/env python3
"""RA16 Flash-only mixed glyph overlay on RA15."""
import hashlib,json
from pathlib import Path
import apply_flash_ra15 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP='.flash-ra16-source-state.json'
PATHS=["worker/flash_ra_runtime.py","flash_ra/haxe/FlashRA.hx","flash_ra/as2/FlashRA1.as","flash_ra/detect.go","flash_ra/launch_status.go","flash_ra/install.go","cmd/servidor/flash_ra.go","cmd/servidor/ui_flash_windows.go","tools/probe_flash_ra01_package.py","worker/flash_ra_static.py"]
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(b):return b.replace(b'\r\n',b'\n')
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text('utf8'))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError('FLASH_RA16_SOURCE_RECEIPT_CHANGED')
        print('FLASH_RA16_SOURCE_VERIFIED');return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text('utf8'));updates={}
    # Earlier RPG overlays require their historical R47 base identifier while
    # composing. Restore the RA16 beta package identity only after that chain
    # has completed, and include the final main.go bytes in this receipt.
    main_path=root/"cmd/servidor/main.go"
    main=main_path.read_text("utf8")
    if old.get("cmd/servidor/main.go")!=sha(main_path.read_bytes()):
        raise RuntimeError("FLASH_RA16_MAIN_BASE_CHANGED")
    r54='packageBuildID="RPG-MVMZ-R54-FIX11-MULTIENGINE-20261207"'
    ra16_id='packageBuildID="FLASH-RA16-SIGLUS-LIVE-BETA-20261211"'
    if r54 in main:
        main=main.replace(r54,ra16_id,1)
    elif ra16_id not in main:
        raise RuntimeError("FLASH_RA16_BUILD_ID_ANCHOR")
    main_path.write_text(main,encoding="utf8")
    for path in PATHS:
        raw=(root/path).read_bytes()
        if old.get(path)!=sha(raw):raise RuntimeError('FLASH_RA16_BASE_CHANGED:'+path)
        updates[path]=canonical((root/'tools/flash_ra16_overlay'/(path+'.src')).read_bytes())
    for path,raw in updates.items():(root/path).write_bytes(raw)
    extra={'tools/apply_flash_ra16.py','docs/FLASH_RA16_EXPERIMENTAL.md','tests/test_flash_ra16.py','tools/test_flash_ra16_mixed.py'}
    extra.update('tools/flash_ra16_overlay/'+p+'.src' for p in PATHS)
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(set(old)|set(updates)|extra)},indent=2,sort_keys=True)+'\n')
    print('FLASH_RA16_SOURCE_COMPOSED')
if __name__=='__main__':apply()
