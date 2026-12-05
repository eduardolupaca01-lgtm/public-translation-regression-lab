import hashlib,json,struct,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from srpg_native_live import script_plan,wide,ensure_native,native_prefix,parse_request,cache_bytes,marker_ok,NAME,ADAPTER
from srpg_inplace_runtime import SCHEMA
from srpg_ra_runtime import SrpgError
from srpg_packed_runtime import header
from unittest.mock import patch
class NativeTests(unittest.TestCase):
    def fixture(self,root):
        script='function ScriptCall_Setup(){} function ScriptCall_Move(){} function ScriptCall_Draw(){} var TextRenderer={}; var MessageAnalyzer={setMessageAnalyzerText:function(){}}; TitleCommand.NewGame;'
        section=struct.pack('<I',1)+wide('fixture.js')+wide(script)+struct.pack('<I',1)+wide('material.txt')+struct.pack('<I',3)+b'\x00\xff\x01'
        h=bytearray(168);h[:4]=b'SDTS';struct.pack_into('<5I',h,4,1,1209,1,63,len(section)+256)
        struct.pack_into('<I',h,164,256)
        prefix=bytes(h)+b'R'*256+section;raw=prefix+b'X'*64
        game=root/'game';game.mkdir();state=game/'IA Traductora'/'SRPG';state.mkdir(parents=True)
        live=game/'data.dts';live.write_bytes(raw)
        digest=lambda b:hashlib.sha256(b).hexdigest()
        r={'original':'fixture-game.exe','data_sha256':digest(raw),'offset':len(prefix),'prefix_sha256':digest(prefix)}
        (state/'archive-state.json').write_text(json.dumps({'schema':SCHEMA,'current':digest(raw),'published':0,'applied_fields':0}))
        return game,state,r,raw
    def test_verified_append_and_prefix_roundtrip(self):
        import io
        with tempfile.TemporaryDirectory() as d:
            game,state,r,raw=self.fixture(Path(d))
            with patch('srpg_native_live.closed',lambda _:None),patch('srpg_inplace_runtime.closed',lambda _:None):
                ensure_native(game,state,r)
            live=game/'data.dts';new=live.read_bytes()
            self.assertNotEqual(raw,new)
            self.assertEqual(new[-64:],raw[-64:])
            sink=io.BytesIO();self.assertGreater(native_prefix(game,r,sink),r['offset'])
            self.assertEqual(sink.getvalue(),raw[:r['offset']])
            self.assertEqual(json.loads((state/'archive-state.json').read_text())['current'],hashlib.sha256(new).hexdigest())
            ensure_native(game,state,r);self.assertEqual(live.read_bytes(),new)
            plan=json.loads((state/'native-plan.json').read_text());b=bytearray(new);b[plan['insert_offset']+10]^=1;live.write_bytes(b)
            with self.assertRaises(SrpgError):native_prefix(game,r)
    def test_request_contract(self):
        nonce='a'*32;raw=('SRPG_LIVE_REQUEST1\t'+nonce+'\t1\t1\t2\t3\t4\t5\tdone\nOpen%20the%20door\n').encode()
        seq,texts,counts,ack=parse_request(raw,nonce,0)
        self.assertEqual(texts,['Open the door']);self.assertEqual(counts['applied'],3);self.assertEqual(ack,'done')
        self.assertIsNone(parse_request(raw,'b'*32,0));self.assertIsNone(parse_request(raw,nonce,1));self.assertIsNone(parse_request(raw[:-1],nonce,0))
        self.assertIn(b'Abre%20la%20puerta',cache_bytes(nonce,1,{'Open the door':'Abre la puerta'}))
    def test_reject_wrong_script_and_marker(self):
        with tempfile.TemporaryDirectory() as d:
            game,state,r,raw=self.fixture(Path(d));h,off=header(game/'data.dts')
            with self.assertRaises(SrpgError):script_plan(h,b'\x01\0\0\0'+b'X'*40,off)
            self.assertFalse(marker_ok(state,r))
            from srpg_inplace_runtime import POLICY
            (state/'initial-scan.json').write_text(json.dumps({'schema':'srpg-initial-scan-v1','game':r['data_sha256'],'policy':POLICY}))
            self.assertTrue(marker_ok(state,r))
if __name__=='__main__':unittest.main()
