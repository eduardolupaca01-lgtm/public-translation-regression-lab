import hashlib,json,struct,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from srpg_inplace_runtime import locations,make_patch,glossary,translate_group,codec_source,publish_archive,read_state,hash_prefix,NativeMemory,SCHEMA
from srpg_packed_runtime import copy_archive,header
from srpg_ra_runtime import SrpgError
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sample(root):
    h=bytearray(168);h[:4]=b'SDTS';struct.pack_into('<5I',h,4,1,1209,1,63,4096)
    data=bytes(h)+b'R'*4096+b'A'*64
    live=root/'data.dts';live.write_bytes(data)
    backup=root/'original-project.bin';backup.write_bytes(b'A'*64)
    (root/'archive-state.json').write_text(json.dumps({'schema':SCHEMA,'current':digest(live),'applied_fields':0,'published':0}))
    return live,backup,data
class TestSRPGRA03(unittest.TestCase):
    def test_typed_message_choices_and_actual_field_names(self):
        value={'mapName':'Training map','desc':'Training description','victoryConds':['Win the battle'],'defeatConds':['Lose the battle'],'infoText':'Help text','msg':['Welcome'],'events':[{'id':1,'type':'message','data':['Open the door\\C[2]'],'speaker':'Derived name'},{'id':2,'type':'choice','data':['Continue','Back']},{'id':3,'type':'script','data':['Do not translate code']},{'id':4,'type':'other','data':['Do not translate unknown']}]}
        sources=[s for _,s in locations(value)]
        self.assertIn('Open the door\\C[2]',sources);self.assertIn('Continue',sources)
        self.assertIn('Training description',sources);self.assertIn('Win the battle',sources);self.assertIn('Welcome',sources)
        self.assertNotIn('Do not translate code',sources);self.assertNotIn('Derived name',sources)
        v,n=make_patch({'map.json':value},{'Open the door\\C[2]':'Abre la puerta\\C[2]','Continue':'Continuar','Do not translate code':'Unsafe'})
        self.assertEqual(n,2);self.assertEqual(v['map.json']['events'][2]['data'],['Do not translate code'])
        self.assertEqual(v['map.json']['events'][0]['data'],['Abre la puerta\\C[2]'])
        self.assertEqual(value['events'][0]['data'],['Open the door\\C[2]'])
    def test_dialogue_scale_not_old_192_cap(self):
        value=[{'id':i,'type':'message','data':['Training line '+str(i)]} for i in range(12026)]
        self.assertEqual(len(list(locations(value))),12026)
    def test_ui_terms_and_batch_controls(self):
        self.assertEqual(glossary('【SAVE】'),'【GUARDAR】')
        self.assertEqual(glossary('★レベルアップ★'),'★Subir nivel★')
        class Neural:
            def translate_many(self,lang,texts):return ['Abre la puerta' if x=='Open the door' else 'Gracias' if x=='Thank you' else None for x in texts]
        rows=translate_group(Neural(),lambda *a:None,[('en','Open the door\\C[2]\nThank you'),('en','Unknown sentence')])
        self.assertEqual(rows,[('en','Open the door\\C[2]\nThank you','Abre la puerta\\C[2]\nGracias')])
    def test_real_six_segment_contract_and_error_isolation(self):
        class StrictNeural:
            def __init__(self):self.sizes=[]
            def translate_many(self,lang,texts):
                self.sizes.append(len(texts))
                if len(texts)>6:raise ValueError('IA_LOTE_INVALIDO')
                if 'Broken line' in texts:raise RuntimeError('fixture service error')
                return ['Texto de prueba '+x.split()[-1] for x in texts]
        model=StrictNeural();stats={}
        sources=[('en','Training line '+str(i)) for i in range(32)]+[('en','Broken line')]
        rows=translate_group(model,lambda *a:None,sources,stats)
        self.assertEqual(len(rows),32)
        self.assertTrue(all(1<=n<=6 for n in model.sizes))
        self.assertEqual(stats['service_deferred'],1)
        self.assertGreater(stats['opus_call_errors'],0)
        self.assertEqual(len({s for _,s,_ in rows}),32)
    def test_japanese_outer_delimiters_stay_literal(self):
        class Neural:
            def translate_many(self,lang,texts):
                self.assertion=texts
                return ['Hola']*len(texts)
        model=Neural()
        rows=translate_group(model,lambda *a:None,[('ja','「こんにちは」')])
        self.assertEqual(model.assertion,['こんにちは'])
        self.assertEqual(rows,[('ja','「こんにちは」','「Hola」')])
    def test_small_backup_restore_and_crash_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);live,backup,original=sample(root)
            env=root/'original.dts';codec_source(live,backup,env)
            self.assertEqual(header(env)[1],168);self.assertEqual(env.read_bytes()[168:],b'A'*64)
            enc=root/'translated.bin';enc.write_bytes(b'B'*96);stage=root/'stage.dts'
            copy_archive(live,enc,stage)
            p=hash_prefix(live,4264)
            before=digest(live);after=digest(stage)
            # Interrupted publication before rename.
            (root/'archive-state.json').write_text(json.dumps({'schema':SCHEMA,'current':before,'pending':after,'next_fields':3,'next_published':2,'applied_fields':0,'published':0}))
            self.assertNotIn('pending',read_state(root,live))
            # Interrupted publication after rename.
            (root/'archive-state.json').write_text(json.dumps({'schema':SCHEMA,'current':before,'pending':after,'next_fields':3,'next_published':2,'applied_fields':0,'published':0}))
            stage.replace(live);self.assertEqual(read_state(root,live)['applied_fields'],3)
            restored=root/'restored.dts';copy_archive(live,backup,restored)
            publish_archive(root,live,restored,'game.exe',0,0,lambda _:None)
            self.assertEqual(live.read_bytes(),original);self.assertEqual(hash_prefix(live,4264),p)
            self.assertFalse((root/'juego').exists())
    def test_foreign_change_and_process_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);live,backup,original=sample(root)
            stage=root/'stage.dts';copy_archive(live,backup,stage)
            def deny(_):raise SrpgError('SRPG_CLOSE_GAME_FIRST')
            with self.assertRaises(SrpgError):publish_archive(root,live,stage,'game.exe',0,0,deny)
            self.assertEqual(live.read_bytes(),original)
            live.write_bytes(original+b'X')
            with self.assertRaises(SrpgError):read_state(root,live)
    def test_memory_policy_separates_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=NativeMemory(root,'same');m.put_many([('en','Open the door','Abre la puerta')]);m.close()
            m=NativeMemory(root,'same');self.assertEqual(m.get('en','Open the door'),'Abre la puerta');m.close()
if __name__=='__main__':unittest.main()
