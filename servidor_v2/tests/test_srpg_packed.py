import json,struct,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from srpg_packed_runtime import header,copy_archive,make_patch,catalog,normalized,locations
from srpg_ra_runtime import SrpgError
class PackedTests(unittest.TestCase):
    def test_original_prefix_and_header_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=bytearray(168);raw[:4]=b'SDTS';struct.pack_into('<5I',raw,4,1,1209,1,63,4096)
            original=root/'data.dts';payload=bytes(raw)+bytes(range(256))*16+b'A'*64;original.write_bytes(payload)
            enc=root/'project.enc';enc.write_bytes(b'B'*96)
            output=root/'copy.dts';copy_archive(original,enc,output)
            self.assertEqual(output.read_bytes(),payload[:4264]+b'B'*96)
            self.assertEqual(original.read_bytes(),payload)
            self.assertEqual(header(original),header(output))
            self.assertRaises(FileExistsError,copy_archive,original,enc,output)
    def test_typed_fields_control_and_nontext_unchanged(self):
        v={'map_001.json':{'id':7,'name':'First battle','events':[{'text':'Open the door\\v[2]','speaker':'Guardian','comment':'Private note','customParameters':{'text':'Never change'},'filename':'door.png','choices':['Continue','Back']}],'saveFileTitle':'Identity'}}
        result,count=make_patch(v,{'First battle':'Primera batalla','Open the door\\v[2]':'Abre la puerta\\v[2]','Continue':'Continuar','Back':'Atrás','Private note':'NO','Never change':'NO','Identity':'NO'})
        self.assertEqual(count,4)
        self.assertEqual(result['map_001.json']['events'][0]['text'],'Abre la puerta\\v[2]')
        self.assertEqual(result['map_001.json']['events'][0]['speaker'],'Guardian')
        self.assertEqual(result['map_001.json']['events'][0]['customParameters'],{'text':'Never change'})
        self.assertEqual(result['map_001.json']['saveFileTitle'],'Identity')
        self.assertEqual(v['map_001.json']['name'],'First battle')
    def test_bad_catalog_and_version_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'wrong.json').write_text('{"id":1,"id":2}')
            with self.assertRaises(ValueError):catalog(root)
            p=root/'bad.dts';b=bytearray(256);b[:4]=b'SDTS';struct.pack_into('<5I',b,4,1,1301,1,63,0);p.write_bytes(b)
            with self.assertRaises(SrpgError):header(p)
if __name__=='__main__':unittest.main()
