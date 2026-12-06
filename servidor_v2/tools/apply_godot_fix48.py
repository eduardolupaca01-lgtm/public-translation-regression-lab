#!/usr/bin/env python3
"""Compose the approved RA09 sources, then apply only the Godot descriptor correction."""
import hashlib,json
from pathlib import Path
import apply_flash_ra09 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP='.godot-fix48-source-state.json'
TARGET='cmd/servidor/godot_native_extensions.go'
TEST='cmd/servidor/godot_fix48_test.go'
OVERLAY='tools/godot_fix48_native_extensions.go.src'
BASE_BLOB='294fa56090ddb4067ba3a5fb2034ade7f40bb438'
def sha(data):return hashlib.sha256(data).hexdigest()
def canonical(data):return data.replace(b'\r\n',b'\n')
def git_blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode('ascii')+b'\0'+data).hexdigest()
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text('utf8'))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):
            raise RuntimeError('GODOT_FIX48_SOURCE_RECEIPT_CHANGED')
        print('GODOT_FIX48_SOURCE_RECEIPT_VERIFIED');return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text('utf8'))
    raw=(root/TARGET).read_bytes()
    if TARGET in old and old[TARGET]!=sha(raw):raise RuntimeError('GODOT_FIX48_RECEIPT_MISMATCH')
    if git_blob(canonical(raw))!=BASE_BLOB:raise RuntimeError('GODOT_FIX48_BASE_BLOB_CHANGED')
    overlay=canonical((root/OVERLAY).read_bytes())
    if not overlay or not (root/TEST).is_file():raise RuntimeError('GODOT_FIX48_SOURCE_MISSING')
    (root/TARGET).write_bytes(overlay)
    paths=set(old)|{TARGET,TEST,OVERLAY,'tools/apply_godot_fix48.py','docs/GODOT_R46_FIX48.md'}
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+'\n')
    print('GODOT_FIX48_SOURCE_COMPOSED',len(paths))
if __name__=='__main__':apply()
