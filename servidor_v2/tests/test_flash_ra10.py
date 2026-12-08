"""RA10 AVM2 transport and inventory regressions; no private game content."""
import concurrent.futures,hashlib,json,struct,tempfile,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
from test_flash_ra import fixture,Neural
from flash_ra_runtime import Session,BridgeServer,prepare
class RA10Tests(unittest.TestCase):
    def test_deferred_inventory_is_retried_after_backpressure(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'main.swf').write_bytes(fixture())
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                original_submit=s.submit;attempts={}
                labels=['Please open the door.','Thank you very much.']
                extra='Please choose the next option.'
                def submit(source,*a,**kw):
                    attempts[source]=attempts.get(source,0)+1
                    if attempts[source]==1:return False
                    return original_submit(source,*a,**kw)
                with patch.object(s,'submit',side_effect=submit),patch('flash_ra_runtime.static_candidates',return_value=labels),patch('flash_ra_runtime.inspect',return_value={'texts':[extra]}):
                    prepare(s,root,'main.swf')
                state=s.report()['status']
                self.assertTrue(state['inventory_complete'])
                self.assertEqual(state['prepared'],3)
                self.assertEqual(state['startup_static_total'],2)
                self.assertEqual(state['inventory_static_backlog'],0)
                self.assertEqual(state['inventory_dynamic_backlog'],0)
                self.assertTrue(all(attempts[x]>=2 for x in labels+[extra]))
            finally:s.close()
    def test_large_flv_ranges_and_parallel_control(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'main.swf').write_bytes(fixture());(root/'next.xml').write_bytes(b'<scene/>')
            video=root/'scene.dat';size=(65<<20)+37
            header=b'FLV\x01\x05'+struct.pack('>I',9)+b'\0'*4
            with video.open('wb') as f:
                f.write(header);f.seek(size-4);f.write(b'END!')
            with (root/'opaque.dat').open('wb') as f:f.seek(size-1);f.write(b'x')
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            server=BridgeServer(s,root,'main.swf',fixture(),'b'*64)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{server.server_port}/'+('b'*64)+'/'
            def get_range(value):
                r=urllib.request.Request(base+'game/scene.dat',headers={'Range':value})
                with urllib.request.urlopen(r,timeout=15) as response:
                    self.assertEqual(response.status,206)
                    self.assertEqual(response.headers.get_content_type(),'video/x-flv')
                    return response.read(),response.headers['Content-Range']
            def poll(_):
                request=urllib.request.Request(base+'api',data=b'{"version":1,"language":"auto","texts":[],"after":0}',headers={'Content-Type':'application/json'},method='POST')
                with urllib.request.urlopen(request,timeout=15) as r:return json.load(r)['status']
            try:
                self.assertEqual(get_range('bytes=0-12'),(header,f'bytes 0-12/{size}'))
                self.assertEqual(get_range('bytes=-4'),(b'END!',f'bytes {size-4}-{size-1}/{size}'))
                for path,range_header,expected in [('scene.dat','bytes=999999999-',416),('opaque.dat','bytes=0-1',404)]:
                    with self.assertRaises(urllib.error.HTTPError) as e:
                        urllib.request.urlopen(urllib.request.Request(base+'game/'+path,headers={'Range':range_header}),timeout=15)
                    self.assertEqual(e.exception.code,expected)
                with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                    results=list(pool.map(poll,range(12)))
                self.assertEqual(len(results),12)
                h=hashlib.sha256()
                with urllib.request.urlopen(base+'game/scene.dat',timeout=30) as r:
                    self.assertEqual(int(r.headers['Content-Length']),size)
                    for chunk in iter(lambda:r.read(1<<20),b''):h.update(chunk)
                original=hashlib.sha256()
                with video.open('rb') as f:
                    for chunk in iter(lambda:f.read(1<<20),b''):original.update(chunk)
                self.assertEqual(h.digest(),original.digest())
                with urllib.request.urlopen(base+'game/next.xml',timeout=10) as r:self.assertEqual(r.read(),b'<scene/>')
                until=time.monotonic()+2
                while s.report()['status'].get('media_complete',0)<3 and time.monotonic()<until:time.sleep(.02)
                self.assertEqual(s.report()['status']['media_range_requests'],2)
                self.assertEqual(s.report()['status']['media_complete'],3)
            finally:server.shutdown();server.server_close();s.close()
if __name__=='__main__':unittest.main()
