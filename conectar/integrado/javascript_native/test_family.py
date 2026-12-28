"""Synthetic ASAR layouts; no user files or copyrighted game content."""
from pathlib import Path
import json,struct,tempfile
from runtime import Asar

def make(path,files):
    tree={'files':{}};body=bytearray()
    for name,b in files.items():
        d=tree['files']; parts=name.split('/')
        for part in parts[:-1]:d=d.setdefault(part,{'files':{}})['files']
        d[parts[-1]]={'size':len(b),'offset':str(len(body))};body.extend(b)
    j=json.dumps(tree).encode();pad=(-len(j))%4;inner=4+len(j)+pad;header=inner+4
    path.write_bytes(struct.pack('<IIII',4,header,inner,len(j))+j+b'\0'*pad+body)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'app.asar'
        for folder in ('src','game/ui'):
            files={'package.json':json.dumps({'main':folder+'/main.js'}).encode(),
                folder+'/main.js':b'const {BrowserWindow}=require("electron"); window.loadFile("index.html");',
                folder+'/index.html':b'<script src="lib/pixi.js"></script>',
                folder+'/lib/pixi.js':b'/* pixi.js | PIXIJS */ PIXI.Text = function(){};',
                folder+'/data/story.js':b'const scene = {text:"Welcome to town.", choice:"Open the gate."};'}
            make(p,files);a=Asar(p);assert a.pages()==(folder+'/index.html',)
            assert a.get(folder+'/data/story.js')==files[folder+'/data/story.js']
            _,dialogs,_,_,_=a.catalogue(a.pages());assert 'Welcome to town.' in dialogs
            files[folder+'/lib/pixi.js']=b'not the rendering library';make(p,files)
            try:Asar(p).pages();raise AssertionError('non-Pixi accepted')
            except ValueError:pass
        p.write_bytes(b'bad')
        try:Asar(p);raise AssertionError('truncated accepted')
        except (ValueError,struct.error):pass
    print('ASAR_FAMILY_TWO_LAYOUTS_AND_REJECTION_OK')
if __name__=='__main__':main()

