import hashlib,json,struct,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from srpg_native_live import script_plan,wide,ensure_native,native_prefix,parse_request,reply_frame,ReplyPump,marker_ok,NAME,ADAPTER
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
        nonce='a'*32
        raw=('\t'.join(['SRPG_LIVE_REQUEST3',nonce,'1','1','2','3','4','5','done','6','0','1','2','1','10','100','1','3','1','1','0','0','3','4','5','6','0','1','1','1','2','3','2','37','1','2','3','4','5','6','7','8','9','10','11'])+'\nOpen%20the%20door\n').encode()
        seq,texts,counts,ack=parse_request(raw,nonce,0)
        self.assertEqual(texts,['Open the door']);self.assertEqual(counts['reply_revision'],1)
        self.assertEqual(counts['reply_unique'],3);self.assertEqual(counts['warm_unique'],6);self.assertEqual(counts['scroll_applied'],1);self.assertEqual(counts['map_hint'],37);self.assertEqual(counts['late_unique'],1);self.assertEqual(counts['focus_sent'],7);self.assertEqual(counts['terminal_index'],11)
        self.assertIsNone(parse_request(raw,'b'*32,0));self.assertIsNone(parse_request(raw,nonce,1));self.assertIsNone(parse_request(raw[:-1],nonce,0))
        result,keys=reply_frame(nonce,1,[('Open the door','Abre la puerta'),('Untranslated','')])
        self.assertEqual(keys,('Open the door','Untranslated'))
        self.assertEqual(result.decode().splitlines()[1],'Open the door'.encode('utf-16be').hex()+'\t'+'Abre la puerta'.encode('utf-16be').hex())
        self.assertEqual(result.decode().splitlines()[-1],'END')
        self.assertLessEqual(len(reply_frame(nonce,2,[(str(i),'á'*12000) for i in range(8)])[0]),96*1024)
    def test_immutable_frame_ack_and_priority(self):
        from srpg_native_live import LiveWork
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'reply.txt';w=LiveWork(Path(d),{}, {},None,None)
            for i in range(3000):w.put('Training line '+str(i),'Línea '+str(i))
            w.put('Open the door','Abre la puerta')
            p=ReplyPump('a'*32);p.publish(w,['Open the door'],path,1)
            first=path.read_bytes()
            self.assertEqual(first.decode().splitlines()[1].split('\t')[0],'Open the door'.encode('utf-16be').hex())
            w.put('Thank you','Gracias')
            p.publish(w,['Thank you'],path,2);self.assertEqual(path.read_bytes(),first)
            p.publish(w,['Thank you'],path,3);self.assertEqual(path.read_bytes(),first);self.assertEqual(p.retries,1)
            p.acknowledge(99);self.assertIsNotNone(p.sent)
            p.acknowledge(1);self.assertIsNone(p.sent)
            p.publish(w,['Thank you'],path,4);self.assertEqual(p.revision,2)
            self.assertEqual(path.read_bytes().decode().splitlines()[1].split('\t')[0],'Thank you'.encode('utf-16be').hex())
            self.assertLessEqual(len(path.read_bytes()),96*1024)
    def test_reject_wrong_script_and_marker(self):
        with tempfile.TemporaryDirectory() as d:
            game,state,r,raw=self.fixture(Path(d));h,off=header(game/'data.dts')
            with self.assertRaises(SrpgError):script_plan(h,b'\x01\0\0\0'+b'X'*40,off)
            self.assertFalse(marker_ok(state,r))
            from srpg_inplace_runtime import POLICY
            (state/'initial-scan.json').write_text(json.dumps({'schema':'srpg-initial-scan-v1','game':r['data_sha256'],'policy':POLICY}))
            self.assertTrue(marker_ok(state,r))
    def test_completed_scan_survives_verified_same_game_upgrade(self):
        with tempfile.TemporaryDirectory() as d:
            game,state,r,raw=self.fixture(Path(d))
            r['original_sha256']='a'*64
            retired=state.parent/'SRPG-RA05-respaldo';retired.mkdir()
            from srpg_inplace_runtime import POLICY
            expected={'schema':'srpg-initial-scan-v1','game':r['data_sha256'],'policy':POLICY}
            (retired/'initial-scan.json').write_text(json.dumps(expected))
            (retired/'inplace.json').write_text(json.dumps(dict(r,original_sha256='b'*64)))
            self.assertFalse(marker_ok(state,r))
            (retired/'inplace.json').write_text(json.dumps(r))
            self.assertTrue(marker_ok(state,r))
            self.assertEqual(json.loads((state/'initial-scan.json').read_text()),expected)
    def test_persistent_pages_and_exact_game_identity(self):
        from srpg_warm_index import publish_index,index_folder,bucket,valid_pair,display_term
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);r={'data_sha256':'a'*64,'original_sha256':'b'*64}
            entries={'Open the door':'Abre la puerta','\u3053\u3093\u306b\u3061\u306f':'Hola','Healing potion - 10':'- 10'}
            folder,n=publish_index(root,r,entries)
            self.assertEqual(n,2);self.assertEqual(index_folder(root,r),(folder,2))
            self.assertEqual(index_folder(root,dict(r,original_sha256='c'*64)),('-',0))
            p=root/'live'/folder/(str(bucket('Open the door'))+'.txt')
            self.assertIn('Abre la puerta'.encode('utf-16be').hex(),p.read_text())
            self.assertFalse(valid_pair('Healing potion - 10','- 10'))
            self.assertEqual(display_term('\u547d\u4e2d'),'Acierto')
            self.assertEqual(display_term('\u6cbb\u7642\u85ac - 10'),'Medicina - 10')
            next_folder,n=publish_index(root,r,{'Next scene':'Siguiente escena'})
            self.assertEqual(n,1);self.assertNotEqual(next_folder,folder)
            self.assertFalse((root/'live'/folder).exists())
    def test_event_neighbor_promotion(self):
        from srpg_native_live import LiveWork,event_neighbors
        value={'events':[{'pages':[{'commands':[{'type':'message','data':['First message']},{'type':'choice','data':['Continue','Back']},{'type':'message','data':['Next scene']}]}]},{'pages':[{'commands':[{'type':'message','data':['Unrelated message']}]}]}]}
        values={'map.json':value}
        w=LiveWork(Path('.'),{},values,None,None)
        w.neighbors=event_neighbors(values)
        w.visible('First message')
        self.assertEqual(list(w.urgent),['First message','Continue','Back','Next scene'])
        self.assertNotIn('Unrelated message',w.pending)
        w.visible('First message');self.assertEqual(len(w.urgent),4)
    def test_priority_and_recovery(self):
        from srpg_priority import ordered_sources,scene_sources,import_recovery,canonical,aliases
        from srpg_inplace_runtime import NativeMemory,POLICY
        values={'Maps/map_000.json':{'id':0,'openingEvents':[{'pages':[{'commands':[{'type':'message','data':['Speculative map dialogue']}]}]}]},
                'Maps/map_036.json':{'id':36,'autoEvents':[{'pages':[{'commands':[{'type':'message','data':['Start at chapter four?']},{'type':'choice','data':['Begin','Continue']}]}]}]},
                'Base/autoevents.json':[{'pages':[{'commands':[{'type':'message','data':['First base tutorial']}]}]}]}
        order=ordered_sources(values)
        self.assertLess(order.index('Start at chapter four?'),order.index('Speculative map dialogue'))
        self.assertLess(order.index('First base tutorial'),order.index('Speculative map dialogue'))
        self.assertEqual(scene_sources(values,3,37),('Start at chapter four?','Begin','Continue'))
        self.assertNotIn('Speculative map dialogue',scene_sources(values,2,0))
        self.assertEqual(canonical('Line A\r\nLine B'),'Line A\nLine B')
        self.assertNotIn('Line A\nLine B',aliases(['Line A\r\nLine B','Line A\nLine B']))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);r={'data_sha256':'a'*64,'original_sha256':'b'*64}
            mem=NativeMemory(root,r['original_sha256']+':'+r['data_sha256'])
            try:
                data={'schema':'srpg-memory-recovery-v1','game':r['data_sha256'],'exe':r['original_sha256'],'policy':POLICY,
                      'rows':[['en','Start at chapter four?','¿Empezar en el capítulo cuatro?'],['en','Unrelated line','Texto ajeno']]}
                (root/'SRPG-memoria.json').write_text(json.dumps(dict(data,exe='c'*64)))
                self.assertEqual(import_recovery(root,mem,r,values),-1)
                (root/'SRPG-memoria.json').write_text(json.dumps(data))
                self.assertEqual(import_recovery(root,mem,r,values),1)
                self.assertEqual(import_recovery(root,mem,r,values),0)
                self.assertIsNone(mem.get('en','Unrelated line'))
            finally:mem.close()
    def test_font_fit_same_family_and_style_only(self):
        from srpg_priority import font_fit_bytes
        fonts=[{'id':1,'name':'Large','fontName':'Neutral','fontSize':20,'bold':False},
               {'id':2,'name':'Medium','fontName':'Neutral','fontSize':16,'bold':False},
               {'id':3,'name':'Different','fontName':'Other','fontSize':18,'bold':False},
               {'id':4,'name':'Bold','fontName':'Neutral','fontSize':18,'bold':True},
               {'id':5,'name':'Tiny','fontName':'Neutral','fontSize':10,'bold':False}]
        data=font_fit_bytes({'fonts.json':fonts}).decode().splitlines()
        self.assertIn('1\t20\t2:16',data)
        self.assertNotIn('1\t20\t3:18',data)
        self.assertNotIn('1\t20\t4:18',data)
    def test_recovery_export_and_foreign_file_protection(self):
        from srpg_priority import export_recovery,import_recovery
        from srpg_inplace_runtime import NativeMemory
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);r={'data_sha256':'a'*64,'original_sha256':'b'*64}
            values={'map.json':[{'type':'message','data':['First message']},{'type':'message','data':['Next scene']}]}
            path=root/'SRPG-memoria.json'
            self.assertEqual(export_recovery(root,r,values,{'First message':'Primer mensaje','Unknown':'Ajeno'}),1)
            self.assertEqual(export_recovery(root,r,values,{'Next scene':'Siguiente escena'}),2)
            good=path.read_bytes()
            self.assertEqual(export_recovery(root,dict(r,original_sha256='c'*64),values,{'First message':'Otro'}),-1)
            self.assertEqual(path.read_bytes(),good)
            mem=NativeMemory(root,r['original_sha256']+':'+r['data_sha256'])
            try:self.assertEqual(import_recovery(root,mem,r,values),2)
            finally:mem.close()
    def test_focus_from_warm_or_static_translated_message(self):
        from srpg_native_live import LiveWork,event_neighbors
        values={'map.json':[{'type':'message','data':['First message']},{'type':'message','data':['Next scene']}]}
        w=LiveWork(Path('.'),{},values,None,None);w.neighbors=event_neighbors(values)
        w.put('First message','Primer mensaje')
        w.visible('Primer mensaje',focus=True)
        self.assertIn('Next scene',w.pending)
        self.assertNotIn('Primer mensaje',w.pending)
        w.visible('Next scene',focus=True)
        self.assertEqual(w.visible_queue[0],'Next scene')
    def test_base_round_robin_does_not_starve_other_event(self):
        from srpg_priority import scene_sources,ordered_sources
        values={'Base/AutoEvents.json':[
            {'commands':[{'type':'message','data':['First event '+str(i)]} for i in range(400)]},
            {'commands':[{'type':'message','data':['Other event begins']}]}]}
        self.assertLess(scene_sources(values,2,0).index('Other event begins'),3)
        self.assertLess(ordered_sources(values).index('Other event begins'),3)
    def test_early_choice_precedes_large_base_inventory(self):
        from srpg_priority import ordered_sources
        values={'Base/AutoEvents.json':[{'commands':[{'type':'message','data':['Base tutorial '+str(i)]}]} for i in range(500)],
                'Maps/map_036.json':{'id':36,'autoEvents':[{'commands':[{'type':'message','data':['Start chapter?']},{'type':'choice','data':['Begin','Continue']}]}]}}
        order=ordered_sources(values)
        self.assertLess(order.index('Start chapter?'),order.index('Base tutorial 0'))
    def test_exact_independent_pages_and_recovery(self):
        from srpg_priority import message_pages,page_inventory,export_recovery,import_recovery
        from srpg_inplace_runtime import NativeMemory
        full='First tutorial\n\\C[1]Open the door\\C[0]\n\nSecond tutorial\nThank you'
        p1='First tutorial\n\\C[1]Open the door\\C[0]';p2='Second tutorial\nThank you'
        self.assertEqual(message_pages(full),(p1,p2))
        self.assertEqual(message_pages('Wait\\W[10]\nNext scene'),())
        values={'Base/autoevents.json':[{'commands':[{'type':'message','data':[full]}]}]}
        pages,parents=page_inventory(values)
        self.assertEqual(pages[p1],(p2,));self.assertEqual(parents[p2],full)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);r={'data_sha256':'a'*64,'original_sha256':'b'*64}
            path=root/'local.json';out='Primer tutorial\n\\C[1]Abre la puerta\\C[0]'
            self.assertEqual(export_recovery(root,r,values,{p1:out},path=path),1)
            mem=NativeMemory(root,r['original_sha256']+':'+r['data_sha256'])
            try:
                self.assertEqual(import_recovery(root,mem,r,values,path=path),1)
                self.assertEqual(mem.get('en',p1),out)
                self.assertIsNone(mem.get('en',full))
            finally:mem.close()
    def test_wait_controls_and_derived_page_memory(self):
        from srpg_priority import message_pages,derived_page_pairs,seed_pages
        from srpg_inplace_runtime import NativeMemory
        source='First scene\\wa[60]\nOpen the door\n\nNext scene\nThank you'
        target='Primera escena\\wa[60]\nAbre la puerta\n\nSiguiente escena\nGracias'
        pages=message_pages(source)
        self.assertEqual(pages,('First scene\nOpen the door','Next scene\nThank you'))
        self.assertEqual(message_pages('Wait\\W[10]\nNext scene'),())
        self.assertEqual(derived_page_pairs(source,target),((pages[0],'Primera escena\nAbre la puerta'),(pages[1],'Siguiente escena\nGracias')))
        self.assertEqual(message_pages('One\n\n\n\n\n\nTwo',keep_empty=True),('One','','Two'))
        with tempfile.TemporaryDirectory() as d:
            m=NativeMemory(Path(d),'a')
            try:
                self.assertEqual(seed_pages(m,{source:target},set(pages)),2)
                self.assertEqual(m.get('en',pages[0]),'Primera escena\nAbre la puerta')
                self.assertEqual(seed_pages(m,{source:target},set(pages)),0)
            finally:m.close()
    def test_launch_waits_for_owned_close_without_removing_lock(self):
        from srpg_native_live import acquire_live_lock
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);lock=root/'session.lock';lock.write_text('previous')
            ticks=[0];seen=[]
            def sleep(seconds):
                ticks[0]+=seconds;seen.append(lock.read_text())
                if len(seen)==2:lock.unlink() # prior owner completes
            got=acquire_live_lock(root,'fixture.exe',seconds=2,clock=lambda:ticks[0],sleep=sleep,check_closed=lambda _:None)
            self.assertEqual(got,lock);self.assertEqual(seen,['previous','previous']);self.assertTrue(lock.exists())
            lock.write_text('foreign')
            with self.assertRaisesRegex(SrpgError,'SESSION_BUSY'):
                acquire_live_lock(root,'fixture.exe',install_only=True,clock=lambda:ticks[0],sleep=lambda _:None,check_closed=lambda _:None)
            self.assertEqual(lock.read_text(),'foreign')
    def test_empty_ack_can_be_replaced_by_derived_page(self):
        from srpg_native_live import LiveWork,ReplyPump
        with tempfile.TemporaryDirectory() as d:
            w=LiveWork(Path(d),{}, {},None,None);p=ReplyPump('a'*32);path=Path(d)/'reply.txt'
            w.put('Next scene','');p.publish(w,['Next scene'],path,1)
            self.assertIn(b'\t-\n',path.read_bytes())
            p.acknowledge(1);self.assertEqual(p.delivered['Next scene'],'')
            w.put('Next scene','Siguiente escena')
            p.publish(w,['Next scene'],path,2)
            self.assertEqual(p.revision,2)
            self.assertIn('Siguiente escena'.encode('utf-16be').hex().encode(),path.read_bytes())
            p.acknowledge(2);self.assertEqual(p.delivered['Next scene'],'Siguiente escena')
            p.publish(w,['Next scene'],path,3);self.assertEqual(p.revision,2)
if __name__=='__main__':unittest.main()
