import pathlib,tempfile,struct,hashlib,os
import classic_catalog as c
import classic_runtime as r
def run():
 with tempfile.TemporaryDirectory() as d:
  p=pathlib.Path(d);sys=p/'Data'/'Technical'/'System';sys.mkdir(parents=True)
  (sys/'GameText.ini').write_bytes(b'[HUD_TEXT]\r\nHUD_TEXT1=Start\r\nHUD_TEXT2=New Game\r\nSYSTEM_NAME=never translate identifier\r\n[OTHER]\r\nHUD_TEXT3=never translate\r\n')
  (sys/'News.ini').write_bytes('[MAIN]\r\n1=News\r\n'.encode('utf-16'))
  (sys/'LoadingScreens.ini').write_bytes(b'[HINTS]\n1=Help\n')
  char=p/'Data'/'Characters'/'Main'/'Sample'/'Events'/'e1';char.mkdir(parents=True)
  (char/'event.ini').write_bytes(b'[A_1]\nTEXT1=Start\nTEXT2=Options\nTEXT3=N/A\nQUESTION_CHOICE1=Continue\nCHOICE1_LEADS_TO=technical control\n')
  (char/'Character.ini').write_text('[PROFILE]\nNAME=Example Name\n',encoding='utf8')
  unrelated=p/'Data'/'Technical'/'CityLayouts';unrelated.mkdir();(unrelated/'a.ini').write_text('TEXT1=Invalid\n')
  before={x.relative_to(p):hashlib.sha256(x.read_bytes()).hexdigest() for x in p.rglob('*.ini')}
  rows,comp,proper,stats=c.scan(p)
  assert rows[:2]==['Start','New Game'] and 'Options' in rows and 'Continue' in rows and 'News' in rows
  assert 'Start Options' in comp and 'Start\nOptions' in comp
  assert 'Example Name' in proper and 'Example Name' not in rows and 'technical control' not in rows and 'Invalid' not in rows
  assert stats['system_fields']==4 and stats['fields']==7
  assert c.decode('¿Dónde?'.encode('cp1252'))[1]=='cp1252'
  assert c.wire_text('¿Dónde está?')==b'\xbfD\xf3nde est\xe1?'
  assert c.wire_text('¿Dónde está?',True) is None or b'\xf3' not in c.wire_text('¿Dónde está?',True)
  q=r.opus.Work(p,p/'unused.exe')
  for x in rows:q.add(x,'test',high=True)
  cache=r.Cache(q,rows,comp,proper)
  m=p/'map.bin';cache.cycle(m,1000,True)
  assert cache.wire[b'Start']==b'Iniciar' and cache.wire[b'Start Options']==b'Iniciar Opciones'
  assert m.read_bytes().startswith(b'IACC2\0\0\0')
  a=p/'requests.bin';b=b'New Game';a.write_bytes(struct.pack('<I',len(b))+b+struct.pack('<I',20)+b'ab')
  off,req=c.read_requests(a,0);assert req==['New Game'] and off==4+len(b)
  cache.request('New Game');cache.cycle(m,1000,True);assert cache.wire[b'New Game']==b'Nueva partida'
  assert before=={x.relative_to(p):hashlib.sha256(x.read_bytes()).hexdigest() for x in p.rglob('*.ini')}
  print('CLASSIC_INI_ENCODING_FILTERS_COMPOSITES_CACHE_AND_ORIGINAL_FILES_OK')
if __name__=='__main__':run()
