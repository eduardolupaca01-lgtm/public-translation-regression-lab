"""Check the launcher and inference contracts against the immutable reference."""
from pathlib import Path
import json
root = Path(__file__).resolve().parents[1]
src = root/'servidor_v2'
wf = (root/'.github/workflows/servidor-integrado.yml').read_text(encoding='utf8')
for ver in ('4.6.0', '4.8.3'):
    assert 'ctranslate2=='+ver in wf
assert len(json.loads((src/'tools/rpg_model_pins.json').read_bytes())['files']) == 16
for path, terms in {
    'cmd/servidor/tyrano_clone.go': ['private-inplace-v4','TYRANO IA.exe','tyrano-live-v1.json'],
    'webhost/Program.cs': ['web-desktop.lock','webview-profile','tyrano_install_mode'],
    'cmd/servidor/nexas.go': ['NeXAS IA.exe','nexas-1.05-pac3-bin-v1'],
    'worker/engine_compatibility.py': ['approved-strict','LEGACY_MODE_SELECTORS']
}.items():
    data = (src/path).read_text(encoding='utf8')
    for term in terms:
        assert term in data, (path,term)
print('CONTRATO_BASE_OK')
