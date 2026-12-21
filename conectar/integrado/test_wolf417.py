"""Neutral structural, safety and layout regressions; no commercial game assets."""
import collections,struct,tempfile
from pathlib import Path
from wolf_text import Resource,compatible,ESCAPE,Reader,Slots,commands
from wolf_bank import WolfBank
from wolf_clipboard import settings
from lz4.block import compress
def u(n):return struct.pack('<I',n)
def st(s):return u(len(s)+1)+s+b'\0'
def cmd(op,fields,args=(),extra=False):
    return bytes([len(args)+1])+u(op)+b''.join(u(a) for a in args)+bytes([0,len(fields)])+b''.join(st(t) for t in fields)+b'\0'+(b'\0' if extra else b'')
def common(marker):
    extra=marker==147
    rows=[cmd(101,[b'Please open the door.'],extra=extra),
          cmd(102,[b'Start',b'Continue',b'Game End'],[19],extra),
          cmd(150,[br'\f[20]Save'],[32,0,0,1,1,1,255,0,0,100,0],extra),
          cmd(150,[b'Image/Save.png'],[48,0,0,1,1,1,255,0,0,100,0],extra),
          cmd(122,[b'Save'],[1,0,0],extra)]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    body=u(1)+e+bytes([{144:144,147:146,143:143}[marker]])
    head=(b'\0W\0\0OL\0FC\0' if marker==143 else b'\0W\0\0OLUFC\0')+bytes([marker])
    if extra:
        b=compress(body,store_size=False);return head+u(len(body))+u(len(b))+b
    return head+body
def database():
    code=lambda x:st(x.encode('utf8'))
    project=u(1)+code('用語設定')+u(2)+code('[ﾒﾆｭｰ]アイテム')+code('内部ID')+u(1)+code('Row')+code('')+u(0)*5
    raw=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'Item')+st(b'Item')+b'\xc2'
    return raw,project
def run():
    with tempfile.TemporaryDirectory() as d:
        stats=collections.defaultdict(int);bank=WolfBank(d,d,'neutral',stats)
        assert bank.lookup('choice','Start')=='Jugar'
        assert bank.lookup('choice','Continue')=='Seguir'
        assert bank.lookup('choice','Game End')=='Salir'
        assert bank.lookup('dialogue','Tomoya\n"Open the door."').startswith('Tomoya\n')
        assert bank.lookup('choice',r'\f[20]Save')==r'\f[20]Guardar'
        assert compatible('PACÍFICA — ¡Sí! 日本語')=='PACIFICA - Si! 日本語'
        for marker in (143,144,147):
            raw=common(marker);doc=Resource(raw);assert doc.counts['commands']==5 and len(doc.slots)==5
            out,n,c=doc.build(bank.lookup);assert c==3 and n>=3
            reread=doc.reopen(out);assert doc.same_structure(reread)
            assert b'Image/Save.png' in reread.body and b'Game End' not in reread.body
            assert reread.body.count(b'Save')>=2
            try:Resource(raw[:-1]);raise AssertionError('truncated accepted')
            except ValueError:pass
        # HUD assignment selection is by verified event/command identity, not by
        # English text, so the translated copy retains exactly the same schema.
        for label in (b'Condition:',b'Estado:'):
            slots=Slots(True);slots.event=250
            commands(Reader(u(4)+cmd(0,[])*3+cmd(122,[label],[1600005,0,0])),collections.Counter(),'utf8',False,slots)
            assert len(slots)==1 and slots[0][2]=='hud'
        raw,project=database();doc=Resource(raw,project)
        out,n,c=doc.build(bank.lookup);assert (n,c)==(1,1)
        assert b'Objetos' in out and b'Item' in out and doc.same_structure(doc.reopen(out))
        try:Resource(raw);raise AssertionError('database without schema')
        except ValueError:pass
        conf=b'[DEFAULT]\r\nClipBoard_Use=1\r\nMainText_to_ClipBoard=0\r\nSelectedText_to_ClipBoard_F2=0\r\nOther=0\r\n'
        assert settings(conf)==conf.replace(b'to_ClipBoard=0',b'to_ClipBoard=1').replace(b'F2=0',b'F2=1')
        bank.close()
    print('WOLF417_FORMATS_DATABASE_LAYOUT_CLIPBOARD_OK')
if __name__=='__main__':run()
