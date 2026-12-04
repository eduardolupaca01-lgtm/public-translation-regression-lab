#!/usr/bin/env python3
"""Real installed Flash package, actual Ruffle and packaged OPUS, cold and warm.
Uses only our synthetic AVM1/AVM2 fixtures; never claims acceptance of a user's game.
"""
import argparse,hashlib,json,os,subprocess,tempfile,time
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--audit',type=Path,required=True);p.add_argument('--package',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--backend',choices=('AVM1','AVM2'),default='AVM2');a=p.parse_args()
 with tempfile.TemporaryDirectory(prefix='flash-native-opus-') as td:
  game=Path(td);original=game/'test.swf';original.write_bytes(a.fixture.read_bytes());original_sha=hashlib.sha256(original.read_bytes()).hexdigest()
  def cli(mode):
   args=[str(a.audit),'--flash-'+mode,'--game',str(original)]
   if mode=='install':args+=['--package',str(a.package)]
   result=subprocess.run(args,capture_output=True,timeout=120)
   if result.returncode:raise RuntimeError('FLASH_PACKAGE_'+mode.upper()+'_FAILED')
  cli('install');rows=[]
  receipt=json.loads((game/'IA Traductora'/'Flash'/'installation.json').read_text())
  if receipt['backend']!=a.backend or 'adapter-avm1.swf' not in receipt['files']:raise RuntimeError('FLASH_REAL_BACKEND_FILES_REQUIRED')
  for warm in (False,True):
   root=game/'IA Traductora'/'Flash';status=root/'status.json'
   if status.exists():status.unlink()
   # The original SWF is never executed by shell. This is the new installed launcher.
   proc=subprocess.Popen([str(game/'Jugar Flash con IA.exe')],cwd=game,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   try:proc.wait(timeout=150)
   except subprocess.TimeoutExpired:
    # Only this test's own process tree is closed. No unrelated process is targeted.
    subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    raise RuntimeError('FLASH_NATIVE_SESSION_TIMEOUT') from None
   if proc.returncode:raise RuntimeError('FLASH_NATIVE_SESSION_EXITED')
   r=json.loads(status.read_text());s=r['status'];v=r['presentation']
   launch=json.loads((root/'launcher-status.json').read_text())
   if launch.get('revision')!='RA03' or launch.get('phase')!='worker-finished':raise RuntimeError('FLASH_LAUNCH_REPORT_FAILED')
   if v.get('applied',0)<2 or v.get('excluded',0)<1 or not v.get('game_loaded'):raise RuntimeError('FLASH_NATIVE_PRESENTATION_FAILED')
   if warm and s.get('memory',0)<2:raise RuntimeError('FLASH_WARM_MEMORY_FAILED')
   if not warm and s.get('ready',0)<2:raise RuntimeError('FLASH_COLD_OPUS_FAILED')
   # Never publish dialogues, private paths, tickets or all contents of a diagnostic.
   rows.append({'warm':warm,'ready':s.get('ready',0),'memory':s.get('memory',0),'applied':v.get('applied',0),'excluded':v.get('excluded',0)})
  cli('restore')
  if hashlib.sha256(original.read_bytes()).hexdigest()!=original_sha:raise RuntimeError('FLASH_ORIGINAL_CHANGED')
  if not (root/'memory.sqlite3').is_file() or (game/'Jugar Flash con IA.exe').exists():raise RuntimeError('FLASH_RESTORE_FAILED')
  # Reinstallation retains memory and uses the same original identity.
  cli('install');cli('restore')
 a.report.write_text(json.dumps({'schema':'flash-ra02-package-proof-v1','runtime':'Ruffle 0.8.0','model':'actual packaged OPUS','fixture':'own synthetic '+a.backend+' game','user_game_certified':False,'sessions':rows,'restoration':'pass'},indent=2)+'\n')
 print('FLASH_PACKAGED_OPUS_NATIVE_COLD_WARM_PASS',a.backend)
if __name__=='__main__':main()
