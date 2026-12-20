"""Android device integration test. Bound exclusively to runner loopback."""
import base64,subprocess,io,json
from core import Server,b64,pack
from PIL import Image
class Practice:
    state=''
    def info(self):return {'pc':'test','engine':'demo','title':'Neutral'}
    def handle(self,op,msg):
        if op=='input':self.state=msg.get('key')
        if op=='status':return {'diag':self.state}
        if op=='frame':
            b=io.BytesIO();Image.new('RGB',(320,120),'navy').save(b,'JPEG')
            return {'jpeg':b64(b.getvalue())}
        return {'ok':True}
    def export(self):return b'test'
    def restore(self,data):assert data==b'test'
    def release(self):pass
if __name__=='__main__':
    service=Server('127.0.0.1',Practice(),lambda _:None)
    try:
        qr=json.loads(service.qr);qr['ip']='10.0.2.2'
        r=subprocess.run(['adb','shell','am','instrument','-w','-e','pilot',b64(pack(qr)),
           'pe.conectar.piloto.test/pe.conectar.PilotTest'],capture_output=True,timeout=90,text=True)
        print(r.stdout,r.stderr)
        assert 'PILOT_ANDROID_OK' in r.stdout
    finally:service.stop()
