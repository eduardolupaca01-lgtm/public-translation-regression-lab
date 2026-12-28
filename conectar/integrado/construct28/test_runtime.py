"""Synthetic tests; no proprietary game content is included in repository."""
import json,tempfile,pathlib,subprocess,urllib.request
import runtime as r
def test():
 with tempfile.TemporaryDirectory() as t:
  root=pathlib.Path(t);app=root/'www';(app/'scripts').mkdir(parents=True);side=root/'side';side.mkdir()
  refs='self.C3_GetObjectRefTable = function () { return [C3.Plugins.Text,C3.Plugins.Spritefont2,C3.Plugins.Text.Acts.SetText,C3.Plugins.Text.Acts.TypewriterText]; }'
  p=[None]*52;p[3]=[['Dialog',0],['Menu',1]];p[5]=[];p[6]=[];p[51]=46600
  layer=[None]*21;layer[14]=[[[],0,1,[],[],['Start'],None],[[],1,2,[],[],['Options'],None]];layer[20]=[]
  layout=[None]*10;layout[9]=[layer];p[5]=[layout]
  # 12,000 distinct visible strings, plus a dynamic expression.
  strings=[f'Notification number {i} has arrived.' for i in range(12000)]
  expressions=','.join('() => '+json.dumps(s) for s in strings)+',p=>()=>p._GetNode(0).ExpObject()'
  acts=[[0,3,None,1234567890+i,0,None,[[7,[i]],[0,[0]]]] for i in range(len(strings))]
  acts.append([0,2,None,9876543210,0,None,[[7,[len(strings),[0,1]]]]])
  block=[0,None,False,None,1,1,[],acts];p[6]=[['Startup',[block]]]
  text='self.C3_ExpressionFuncs = ['+expressions+'];\nfunction text(){this._rendererText.SetText(this._text)}\nfunction sprite(t){this._spriteFontText.SetText(t)}\nfunction options(t){t.SetBBCodeEnabled(this._enableBBcode),t.SetText(this._text)}'
  html='<html><body><script src="scripts/main.js"></script></body></html>'
  for n,b in [('data.json',json.dumps({'project':p})),('scripts/c3runtime.js',text),('scripts/objRefTable.js',refs),('index.html',html)]:(app/n).write_text(b,encoding='utf8')
  prj,rt,tbl,h=r.probe(app);initial,events,other,stats=r.catalog(app,root,prj,rt,tbl)
  assert len(initial)==2 and len(events)==12000 and stats['dynamic']==1
  cfg={'endpoint':'http://127.0.0.1:1','token':'test','seed':{'Start':'Iniciar'}}
  out=r.patched(rt,h,cfg)
  assert out[3]==3 and b'__iaConstructV1.text' in out[0]
  tx=r.Transaction(app,side);original=[(app/n).read_bytes() for n in ['scripts/c3runtime.js','index.html']]
  tx.start(out[:3]);tx.recover()
  assert [(app/n).read_bytes() for n in ['scripts/c3runtime.js','index.html']]==original
  # Journal protects edits made outside of the translator.
  tx.start(out[:3]);(app/'index.html').write_text('external update')
  try:tx.recover();raise AssertionError('conflict should fail closed')
  except ValueError as e:assert 'CONFLICTO' in str(e)
  (app/'index.html').write_bytes(out[1]);tx.recover()
  q=r.opus.Work(side,root/'not-used.exe');q.add('Start','test');bridge=r.Bridge(q,stats,len(events))
  try:
   data=json.dumps({'token':bridge.token,'requests':['Start'],'counts':{'applied':1}}).encode()
   with urllib.request.urlopen(urllib.request.Request(bridge.endpoint+'/exchange',data=data,headers={'Content-Type':'text/plain'}),timeout=2) as response:
    assert json.load(response)['results']==[['Start','Iniciar']]
  finally:bridge.close()
  assert r.opus.CONTROL.findall('[b]Level 35[/b] {name}')==['[b]','35','[/b]','{name}']
  print('CONSTRUCT_SYNTHETIC_12000_TEXTS_PATCH_RESTORE_BRIDGE_OK')
if __name__=='__main__':test()
