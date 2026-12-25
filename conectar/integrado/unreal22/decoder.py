from struct import pack,unpack
import subprocess, threading, os

class LocalDecoder:
    def __init__(self,exe):
        self.exe=str(exe);self.proc=None;self.lock=threading.Lock()
    def __call__(self,method,data,n):
        if method!="Oodle":raise ValueError("COMPRESSION_UNSUPPORTED")
        with self.lock:
            if self.proc is None:
                self.proc=subprocess.Popen([self.exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=(0x08000000 if os.name=="nt" else 0))
            if self.proc.poll() is not None:raise ValueError("DECODER_EXIT")
            self.proc.stdin.write(pack("<II",len(data),n)+data);self.proc.stdin.flush()
            raw=self.proc.stdout.read(4)
            if len(raw)!=4 or unpack("<I",raw)[0]!=n:raise ValueError("DECODER_REJECTED")
            b=self.proc.stdout.read(n)
            if len(b)!=n:raise ValueError("DECODER_TRUNCATED")
            return b
    def close(self):
        if self.proc:
            try:self.proc.stdin.close();self.proc.wait(timeout=2)
            except Exception:self.proc.kill()
