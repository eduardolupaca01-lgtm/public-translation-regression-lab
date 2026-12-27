"""ANIM-owned OPUS process. No detached preparation or global process kills."""
import os,subprocess,queue,time,json,threading,ctypes,uuid
from collections import Counter
from translate import Work,good,key
from winlaunch import clean_environment

class OwnedJob:
    def __init__(self):
        import win32job
        self.api=win32job;self.handle=win32job.CreateJobObject(None, "Local\\IAAnimWorker-"+str(os.getpid())+"-"+uuid.uuid4().hex);self.lock=threading.Lock()
        info=win32job.QueryInformationJobObject(self.handle,win32job.JobObjectExtendedLimitInformation)
        info['BasicLimitInformation']['LimitFlags']|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.handle,win32job.JobObjectExtendedLimitInformation,info)
    def spawn(self,args,**kw):
        # Suspend before assigning the Job so PyInstaller's child processes
        # cannot escape it. Resume the sole initial thread by its exact PID.
        from ctypes import wintypes as w
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        class TE(ctypes.Structure):
            _fields_=[('size',w.DWORD),('usage',w.DWORD),('tid',w.DWORD),('pid',w.DWORD),('base',w.LONG),('delta',w.LONG),('flags',w.DWORD)]
        k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
        k.Thread32First.argtypes=[w.HANDLE,ctypes.POINTER(TE)];k.Thread32Next.argtypes=k.Thread32First.argtypes
        k.CloseHandle.argtypes=[w.HANDLE]
        p=subprocess.Popen(args,creationflags=0x08004004,**kw)
        try:
            self.api.AssignProcessToJobObject(self.handle,int(p._handle))
            h=k.CreateToolhelp32Snapshot(4,0);t=TE();t.size=ctypes.sizeof(t);tids=[]
            if not h or h==ctypes.c_void_p(-1).value:raise OSError('ANIM_THREAD_SNAPSHOT')
            try:
                ok=k.Thread32First(h,ctypes.byref(t))
                while ok:
                    if t.pid==p.pid:tids.append(t.tid)
                    t.size=ctypes.sizeof(t);ok=k.Thread32Next(h,ctypes.byref(t))
            finally:k.CloseHandle(h)
            if len(tids)!=1:raise OSError('ANIM_SUSPENDED_THREAD')
            k.OpenThread.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenThread.restype=w.HANDLE
            k.ResumeThread.argtypes=[w.HANDLE];k.ResumeThread.restype=w.DWORD
            th=k.OpenThread(2,False,tids[0])
            if not th:raise OSError('ANIM_OPEN_THREAD')
            try:
                if k.ResumeThread(th)!=1:raise OSError('ANIM_RESUME_THREAD')
            finally:k.CloseHandle(th)
            return p
        except BaseException:
            p.kill();p.wait();raise
    def close(self):
        with self.lock:
            if self.handle:
                try:self.api.TerminateJobObject(self.handle,0)
                finally:self.handle.Close();self.handle=None

class AnimWork(Work):
    def __init__(self,side,worker):
        super().__init__(side,worker)
        self.job=None
    def close(self):
        self.stop.set()
        if hasattr(self,'thread'):self.thread.join(4)
        if self.job:
            self.job.close()
        if hasattr(self,'thread'):self.thread.join(4)
        if self.proc:
            for f in (self.proc.stdin,self.proc.stdout):
                try:f.close()
                except (OSError,ValueError,AttributeError):pass
            try:self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
        # SQLite WAL/SHM files belong to OPUS, not us. Graceful EOF lets
        # OPUS checkpoint; never delete these files manually.
    def run(self):
        try:
            cache=self.side/'opus-cache';cache.mkdir(exist_ok=True)
            self.job=OwnedJob()
            self.proc=self.job.spawn([str(self.worker),'--siglus-batch','--siglus-cache-root',str(cache)],cwd=self.worker.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=clean_environment())
            outputs=queue.Queue()
            def read():
                while True:
                    line=self.proc.stdout.readline(2*1024*1024)
                    outputs.put(line or None)
                    if not line:return
            threading.Thread(target=read,daemon=True).start()
            with self.path.open('ab') as journal:
                while not self.stop.is_set():
                    batch=self._take()
                    if not batch:
                        self.stop.wait(.15);continue
                    task=[{'id':i,'text':self.tasks[k]} for i,k in enumerate(batch)]
                    self.proc.stdin.write(json.dumps({'items':task},ensure_ascii=False).encode()+b'\n');self.proc.stdin.flush()
                    until=time.monotonic()+120;line=None
                    while not self.stop.is_set() and time.monotonic()<until:
                        try:line=outputs.get(timeout=.2);break
                        except queue.Empty:pass
                    if self.stop.is_set():break
                    if not line:raise RuntimeError('OPUS_RESPONSE_TIMEOUT_OR_EXIT')
                    result=json.loads(line)['results'];by={r['id']:r for r in result}
                    if len(result)!=len(batch) or set(by)!=set(range(len(batch))):raise RuntimeError('OPUS_PROTOCOL')
                    self.state='ready'
                    with self.lock:
                        for i,k in enumerate(batch):
                            r=by[i];target=r.get('translated','');src=self.tasks[k]
                            if not r.get('error') and good(src,target):
                                self.mem[k]=target;self.new+=1
                                journal.write(json.dumps({'key':k,'target':target},ensure_ascii=False).encode()+b'\n')
                            else:self.rejected[k]='OPUS_TARGET_INVALID'
                            self.inflight.discard(k)
                        journal.flush();os.fsync(journal.fileno())
        except Exception as e:self.state='worker-error:'+type(e).__name__
        finally:
            if self.proc:
                try:self.proc.stdin.close();self.proc.wait(timeout=1.5)
                except (OSError,ValueError,subprocess.TimeoutExpired):pass
            if self.job:
                self.job.close()
            if self.proc:
                try:self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()

