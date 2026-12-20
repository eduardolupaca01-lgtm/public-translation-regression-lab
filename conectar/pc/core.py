"""Conectar LAN v1. No remote paths, program arguments, shell or file browser."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, re, secrets, shutil, socket, ssl, stat, struct
import tempfile, threading, time, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID

LIMIT = 12*1024*1024
WIRE = 24*1024*1024
MAGIC = b'CN-SAVE-1\0'
def require(ok, reason='DATOS_NO_VALIDOS'):
    if not ok:
        raise ValueError(reason)

def ordinary(path, folder=False):
    path=Path(path).absolute()
    require('..' not in path.parts and not str(path).startswith('\\\\'), 'RUTA_NO_LOCAL')
    for p in [path,*path.parents]:
        st=p.lstat()
        require(not getattr(st, 'st_file_attributes',0) & 1024 and not stat.S_ISLNK(st.st_mode),'RUTA_ENLAZADA')
        if p != path or folder:
            require(stat.S_ISDIR(st.st_mode))
        else:
            require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, 'ARCHIVO_AJENO')
    return path

def digest(path):
    with ordinary(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def small(path, size):
    with ordinary(path).open('rb') as f:
        data=f.read(size+1)
    require(len(data)<=size,'LIMITE')
    return data

def sha(b):
    return hashlib.sha256(b).hexdigest()

def pack(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()

def b64(data):
    return base64.b64encode(data).decode('ascii')

def un64(data):
    return base64.b64decode(data,validate=True)

def readn(s,n):
    out=bytearray()
    while len(out)<n:
        chunk=s.recv(min(65536,n-len(out)))
        if not chunk: raise EOFError
        out.extend(chunk)
    return bytes(out)

def receive(s,limit=4096):
    n=struct.unpack('>I',readn(s,4))[0]
    require(1<=n<=limit,'LIMITE')
    obj=json.loads(readn(s,n))
    require(type(obj) is dict)
    return obj

def send(s,obj):
    data=pack(obj)
    require(len(data)<=WIRE,'LIMITE')
    s.sendall(struct.pack('>I',len(data))+data)

def tls():
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Conectar LAN')])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-timedelta(minutes=10)).not_valid_after(now+timedelta(hours=3))
          .sign(key,hashes.SHA256()))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_3
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'tls'
        password=secrets.token_bytes(32).hex().encode()
        f.write_bytes(cert.public_bytes(serialization.Encoding.PEM)+key.private_bytes(
            serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(password)))
        ctx.load_cert_chain(str(f),password=password)
    return ctx,cert.fingerprint(hashes.SHA256()).hex()

class Access:
    def __init__(self):
        self.code=secrets.token_hex(24)
        self.token=''
        self.until=time.monotonic()+180
        self.revoked=False
    def authorize(self,msg):
        require(not self.revoked and time.monotonic()<self.until,'VINCULO_CADUCADO')
        value=msg.get('auth')
        require(msg.get('v')==1 and type(value) is str and value and
                hmac.compare_digest(value,self.token or self.code),'NO_AUTORIZADO')
        if not self.token:
            self.code=''
            self.token=secrets.token_hex(32)
            self.until=time.monotonic()+7200
        return self.token
    def revoke(self):
        self.revoked=True
        self.code=self.token=''

NAME=re.compile(r'(?:CURRENT|LOG(?:\.old)?|MANIFEST-\d{6,12}|\d{6,12}\.(?:ldb|log|sst))')
def validate_files(files,kind):
    require(0<len(files)<=512 and sum(map(len,files.values()))<=LIMIT,'TAMAÑO_O_VACIO')
    if kind=='demo':
        require(set(files)=={'slot.json'})
        state=json.loads(files['slot.json'])
        require(type(state) is dict and set(state)=={'step'} and type(state['step']) is int and 0<=state['step']<=999)
        return
    patterns={'rpg-mv':r'(?:config|global|file[0-9]{1,3})\.rpgsave',
              'rpg-mz':r'(?:config|global|file[0-9]{1,3})\.rmmzsave',
              'renpy-saves':r'(?:(?:auto|quick|[0-9]{1,4})-[0-9]{1,3}-[A-Za-z0-9_-]{1,16}\.save|persistent)'}
    if kind in patterns:
        require(all(re.fullmatch(patterns[kind],name) and data for name,data in files.items()),'ARCHIVOS_NO_RECONOCIDOS')
        require(any(k.startswith('file') or k.endswith('.save') for k in files),'FALTA_RANURA')
        return
    require(kind in ('tyrano-v4','web-local') and all(NAME.fullmatch(n) for n in files),'FORMATO_DE_PARTIDA')
    ref=files.get('CURRENT',b'').decode('ascii').strip()
    require(re.fullmatch('MANIFEST-\\d{6,12}',ref) and ref in files and files[ref],'MANIFIESTO_INCOMPLETO')

class Vault:
    """Encrypted export for one authorized installation. Only when the host is closed."""
    def __init__(self,folder,identity,edition,key,check):
        self.folder=Path(folder)
        self.identity=identity
        self.edition=edition
        self.crypto=AESGCM(key)
        self.check=check

    def snapshot(self):
        self.check()
        root=ordinary(self.folder,True)
        files={}
        for p in root.iterdir():
            ordinary(p)
            if p.name=='LOCK' and self.identity['profile'] in ('tyrano-v4','web-local'):
                require(not p.stat().st_size)
                continue
            require(len(files)<512)
            files[p.name]=small(p,LIMIT-sum(map(len,files.values())))
        validate_files(files,self.identity['profile'])
        self.check()
        return files

    def export(self):
        files=self.snapshot()
        time.sleep(.12)
        require(files==self.snapshot(),'PARTIDA_CAMBIANDO')
        data=pack(dict(schema=1,identity=self.identity,edition=self.edition,
              utc=datetime.now(timezone.utc).isoformat(),files=[
              dict(name=n,size=len(v),sha256=sha(v),content=b64(v)) for n,v in sorted(files.items())]))
        nonce=secrets.token_bytes(12)
        return MAGIC+nonce+self.crypto.encrypt(nonce,data,MAGIC)

    def decode(self,blob):
        require(len(blob)<=17*1024*1024 and blob.startswith(MAGIC),'FORMATO_NO_VALIDO')
        try:
            src=blob[len(MAGIC):]
            doc=json.loads(self.crypto.decrypt(src[:12],src[12:],MAGIC))
        except Exception:
            raise ValueError('COPIA_AJENA_O_DAÑADA') from None
        require(doc['schema']==1 and doc['identity']==self.identity,'OTRO_JUEGO_O_PERFIL')
        files={}
        for item in doc['files']:
            name=item['name']
            raw=un64(item['content'])
            require(name not in files and len(raw)==item['size'] and sha(raw)==item['sha256'],'INTEGRIDAD')
            files[name]=raw
        validate_files(files,self.identity['profile'])
        return doc,files

    def restore(self,blob,confirm):
        doc,files=self.decode(blob)
        before=self.snapshot()
        require(confirm(doc['utc'],doc['edition'],self.edition),'CANCELADO_EN_PC')
        path=self.folder
        stage=Path(tempfile.mkdtemp(prefix='.conectar-stage-',dir=path.parent))
        old=path.with_name('conectar-anterior-'+uuid.uuid4().hex)
        try:
            for n,raw in files.items():
                with (stage/n).open('xb') as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                require(digest(stage/n)==sha(raw),'INTEGRIDAD')
            require(self.snapshot()==before,'PARTIDA_CAMBIANDO')
            path.rename(old)
            try:
                stage.rename(path)
                require(self.snapshot()==files,'VERIFICACION_FINAL')
            except BaseException:
                if path.exists():path.rename(stage)
                old.rename(path)
                raise
        finally:
            if stage.exists():shutil.rmtree(stage)
        return old

class Server:
    def __init__(self,host,game,notify):
        self.game=game
        self.notify=notify
        self.ctx,self.pin=tls()
        self.access=Access()
        self.listener=socket.socket()
        self.listener.bind((host,0))
        self.listener.settimeout(1)
        self.listener.listen(2)
        self.conn=None
        self.qr=pack(dict(v=1,ip=host,port=self.listener.getsockname()[1],
                          pin=self.pin,auth=self.access.code)).decode()
        threading.Thread(target=self.run,daemon=True).start()

    def stop(self):
        self.access.revoke()
        self.listener.close()
        if self.conn:
            try:self.conn.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    def run(self):
        while not self.access.revoked and time.monotonic()<self.access.until:
            try:raw,_=self.listener.accept()
            except TimeoutError:continue
            except OSError:break
            try:
                raw.settimeout(5)
                with self.ctx.wrap_socket(raw,server_side=True) as c:
                    self.conn=c
                    token=self.access.authorize(receive(c))
                    send(c,dict(v=1,token=token,**self.game.info()))
                    self.notify('Teléfono vinculado')
                    c.settimeout(15)
                    while not self.access.revoked and time.monotonic()<self.access.until:
                        msg=receive(c)
                        op=msg.get('op')
                        try:
                            if op=='import':
                                data=un64(receive(c,WIRE)['data'])
                                require(not self.access.revoked)
                                self.game.restore(data)
                                result={'notice':'Copia restaurada. Se conservó la anterior.'}
                            elif op=='export':
                                result={'data':b64(self.game.export())}
                            elif op in ('start','status','frame','input','detach','close'):
                                result=self.game.handle(op,msg)
                            else:raise ValueError('ACCION_DESCONOCIDA')
                            send(c,result)
                        except (ValueError,OSError,KeyError,TypeError) as e:
                            reason=str(e)
                            send(c,{'error':reason if re.fullmatch('[A-Z_Ñ]{2,80}',reason) else 'OPERACION_NO_DISPONIBLE'})
            except Exception:
                pass
            finally:
                raw.close()
                self.conn=None
                self.game.release()
                if not self.access.revoked:self.notify('En espera de conexión')
        self.stop()
        self.notify('Sesión cerrada. El juego sigue en Windows.')
