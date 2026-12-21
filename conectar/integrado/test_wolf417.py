"""Neutral structural, safety and layout regressions; no commercial game assets."""
import collections,struct,tempfile
from pathlib import Path
from wolf_text import Resource,compatible,ESCAPE,Reader,Slots,commands,database_role
from wolf_bank import WolfBank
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
def layout_common():
    events=[]
    for i in range(64):
        rows=[cmd(0,[])]*48+[cmd(121,[],[9000003,16,1600088,8192])] if i==63 else []
        events.append(b'\x8e'+u(i)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91')
    return b'\0W\0\0OLUFC\0\x90'+u(64)+b''.join(events)+b'\x90'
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
        # Additional argument is a second numeric parameter, not a speaker.
        slots=Slots(True);slots.event=231
        commands(Reader(u(1)+cmd(210,[b'Name',b'Please rest.'],[500246,4114,3,0,0])),collections.Counter(),'utf8',False,slots)
        assert len(slots)==1 and slots[0][2:] == ('dialogue','Please rest.')
        slots=Slots(True);slots.event=245
        commands(Reader(u(37)+cmd(0,[])*36+cmd(122,[b'You have nothing.'],[1600005,0,0])),collections.Counter(),'utf8',False,slots)
        assert len(slots)==1 and bank.lookup('choice',slots[0][3])=='No tienes nada.'
        assert database_role('曜日、時間帯','曜日、時間帯0')=='choice'
        assert database_role('主人公状態変化・ヒロイン気持ち','段階1')=='choice'
        assert database_role('アイテム','説明文[2行まで可]')=='dialogue'
        assert database_role('アイテム','内部スクリプト') is None
        assert bank.lookup('choice',r'\c[5]Mon')==r'\c[5]Lun'
        # Prefer a complete sentence, retaining speaker and existing line breaks.
        text='\\c[1]Alex\n"We went to the park\nand saw a bird."'
        bank.known[('dialogue','"We went to the park and saw a bird."')]='"Fuimos al parque y vimos un pájaro."'
        translated=bank.lookup('dialogue',text)
        assert translated.startswith('\\c[1]Alex\n') and 'pájaro' in translated and translated.count('\n')==2,(text,translated)
        assert ('dialogue','"We went to the park and saw a bird."') in bank.segments('dialogue',text)
        # The single guarded presentation operand is never altered without the
        # verified profile; tampering with any other operand still fails re-read.
        original=layout_common();doc=Resource(original,center_choices=True)
        assert Resource(original).build(lambda r,t:t)[0]==original
        out,n,c=doc.build(lambda r,t:t)
        assert n==c==0 and doc.layout_applied==1 and doc.same_structure(doc.reopen(out))
        assert out!=original and doc.reopen(out).normalized_body()==doc.reopen(out).body
        assert out.count(u(9000003)+u(0xffffffff)+u(0)+u(0))==1
        try:doc.reopen(out.replace(u(9000003)+u(0xffffffff),u(9000003)+u(123)));raise AssertionError('unknown layout accepted')
        except ValueError:pass
        bank.close()
    print('WOLF418_CONTEXT_VARIABLES_DB_LAYOUT_NATIVE_ONLY_OK')
if __name__=='__main__':run()
