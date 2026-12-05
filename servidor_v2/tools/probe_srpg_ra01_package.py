#!/usr/bin/env python3
"""Actual packaged OPUS, install/restore and cache proof on synthetic SRPG layout.
Does not execute a fake PE or claim a real SRPG Studio runtime.
"""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
from urllib.parse import unquote
def main():
    p=argparse.ArgumentParser();p.add_argument('--audit',type=Path,required=True);p.add_argument('--package',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='srpg-ra01-opus-') as d:
        game=Path(d)
        for folder in ('Script','Plugin','Material','Localization/English','Save'):(game/folder).mkdir(parents=True)
        pe=bytearray(256);pe[:2]=b'MZ';struct.pack_into('<I',pe,60,128);pe[128:132]=b'PE\0\0'
        files={'game.exe':bytes(pe),'data.dts':b'synthetic data','runtime.rts':b'synthetic runtime','Script/fixture.js':b'var TextRenderer={drawText:function(){}};function ScriptCall_Draw(){}','Localization/English/players.json':json.dumps([{'id':1,'description':'Open the door, please.'},{'id':2,'message':'\u304a\u306f\u3088\u3046\u3054\u3056\u3044\u307e\u3059\u3002'}],ensure_ascii=False).encode('utf8'),'Save/save01.sav':b'original save'}
        for n,b in files.items():(game/n).write_bytes(b)
        before={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
        def cli(action):
            args=[str(a.audit),'--srpg-'+action,'--game',str(game/'game.exe')]
            if action=='install':args+=['--package',str(a.package)]
            r=subprocess.run(args,capture_output=True,timeout=180)
            if r.returncode:raise RuntimeError('SRPG_PACKAGE_'+action.upper()+'_FAILED:'+r.stderr.decode(errors='replace')[-200:])
        cli('install');root=game/'IA Traductora'/'SRPG';rows=[]
        for warm in (False,True):
            cli('prepare')
            r=json.loads((root/'status.json').read_text());c=r['counts']
            if r['phase']!='prepared' or c['published']!=2 or (warm and c['memory']!=2) or (not warm and c['ready']!=2):raise RuntimeError('SRPG_REAL_OPUS_CACHE_FAILED')
            lines=(game/'Material'/'ServidorSRPG'/'cache.txt').read_text().splitlines()
            decoded={unquote(x.split('\t')[0]):unquote(x.split('\t')[1]) for x in lines[1:]}
            if len(decoded)!=2 or any(k==v or not v.strip() for k,v in decoded.items()):raise RuntimeError('SRPG_CACHE_OUTPUT_INVALID')
            rows.append({'warm':warm,'published':c['published'],'ready':c['ready'],'memory':c['memory']})
        # Exercise the SRPG packed adapter's batch grouping through the
        # actual installed frozen worker (not a mocked neural API).
        r=subprocess.run([str(root/'engine'/'IATraductora.exe'),'--srpg-ra-root',str(game),'batch-proof'],capture_output=True,timeout=180)
        if r.returncode:raise RuntimeError('SRPG_ACTUAL_OPUS_BATCH_CONTRACT_FAILED')
        batch=json.loads((root/'batch-proof.json').read_text())
        if batch['inputs']!=16 or batch['calls']!=4 or batch['errors']!=0 or min(batch['accepted'].values())<4:raise RuntimeError('SRPG_ACTUAL_OPUS_BATCH_RECEIPT')
        cli('restore')
        if (game/'Plugin'/'ServidorSRPG_RA01.js').exists() or not (root/'memory.sqlite3').is_file():raise RuntimeError('SRPG_RESTORE_FAILED')
        for n,h in before.items():
            if hashlib.sha256((game/n).read_bytes()).hexdigest()!=h:raise RuntimeError('SRPG_ORIGINAL_CHANGED')
        cli('install');cli('restore')
        a.report.write_text(json.dumps({'schema':'srpg-ra01-package-proof-v1','model':'actual packaged OPUS en/ja-es','fixture':'synthetic explicit JSON and API contract','sessions':rows,'batch_proof':batch,'originals_unchanged':True,'runtime_certified':False,'gameplay_certified':False},indent=2)+'\n')
        print('SRPG_PACKAGED_OPUS_COLD_WARM_PASS_NOT_GAME_CERTIFICATION')
if __name__=='__main__':main()
