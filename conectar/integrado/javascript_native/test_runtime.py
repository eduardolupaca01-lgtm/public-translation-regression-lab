import json,tempfile,unittest
from pathlib import Path
from runtime import catalogue,local_url
class TestNative(unittest.TestCase):
    def test_catalogue_and_path(self):
        with tempfile.TemporaryDirectory() as d:
            app=Path(d);j=app/'static'/'json';j.mkdir(parents=True)
            for p in ('index.html','wrka.html','onlineoffline.html'):(app/p).write_text('<div>New Game</div><script>ignoreCode()</script>')
            (j/'v1_0.json').write_text(json.dumps({'scene1':{'dialog':[{'id':1,'name':'KeepName','text':'Welcome to the library!','sprites':{'background':'wall.webp'}},{'id':2,'text':'Choose a book.'}]}}))
            (j/'inventory_config.json').write_text(json.dumps({'inventoryConfig':{'1':{'title':'Notebook','notification':'Item acquired!','description':'A blue notebook.','image':'item.webp'}}}))
            (j/'gallery.json').write_text(json.dumps({'gallery_items':[{'scene_title':'First visit','load_id':'id_1','background':'wall.webp'}]}))
            ui,dialog,other,scenes,n=catalogue(app,'static/json/v1_0.json')
            self.assertEqual((scenes,n),(1,2));self.assertEqual(ui,['New Game']);self.assertEqual(dialog,['Welcome to the library!','Choose a book.']);self.assertEqual(other,['Notebook','Item acquired!','A blue notebook.','First visit'])
            self.assertTrue(local_url((app/'wrka.html').as_uri(),app));self.assertFalse(local_url('https://example.com/wrka.html',app));self.assertFalse(local_url((app.parent/'wrka.html').as_uri(),app))
if __name__=='__main__':unittest.main()
