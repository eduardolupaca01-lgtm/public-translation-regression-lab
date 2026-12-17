//go:build windows

package main

// SoftPAL's shared OPUS worker is a PyInstaller onefile process: Task Manager
// shows a bootloader parent and a Python child. Killing only the parent PID
// can orphan the child and hold the game folder open after closing the game.
// A per-launch Windows Job Object terminates the WHOLE process tree.
import (
    "encoding/binary"
    "errors"
    "os"
    "os/exec"
    "sync"
    "syscall"
    "time"
    "unsafe"
)

const (
    jobObjectExtendedLimitInformation=9
    jobObjectKillOnClose=0x2000
    processSetQuota=0x0100
    processTerminate=0x0001
    processQueryLimitedInformation=0x1000
    processSynchronize=0x00100000
)

type softpalJob struct {
    job uintptr
    cmd *exec.Cmd
    done chan error
    lock sync.Mutex
    finished bool
    exitErr error
}

func newSoftpalJob() (uintptr,error){
    create:=kernel32.NewProc("CreateJobObjectW")
    job,_,_:=create.Call(0,0)
    if job==0{return 0,errors.New("IA_SOFTPAL_JOB_NO_CREADO")}
    // JOBOBJECT_EXTENDED_LIMIT_INFORMATION: x64 length 144; its
    // BASIC_LIMIT_INFORMATION.LimitFlags occupies offset 16.
    // This launcher is compiled strictly Windows AMD64.
    var info [144]byte
    binary.LittleEndian.PutUint32(info[16:20],jobObjectKillOnClose)
    ok,_,_:=kernel32.NewProc("SetInformationJobObject").Call(
        job,jobObjectExtendedLimitInformation,
        uintptr(unsafe.Pointer(&info[0])),uintptr(len(info)))
    if ok==0{
        kernel32.NewProc("CloseHandle").Call(job)
        return 0,errors.New("IA_SOFTPAL_JOB_NO_CONFIGURADO")
    }
    return job,nil
}

func assignSoftpalJob(job uintptr,pid int)error{
    if job==0||pid<=0{return errors.New("IA_SOFTPAL_JOB_PID_INVALIDO")}
    handle,_,_:=kernel32.NewProc("OpenProcess").Call(
        processSetQuota|processTerminate|processQueryLimitedInformation|processSynchronize,
        0,uintptr(pid))
    if handle==0{return errors.New("IA_SOFTPAL_JOB_NO_ACCEDE_PROCESO")}
    defer kernel32.NewProc("CloseHandle").Call(handle)
    success,_,_:=kernel32.NewProc("AssignProcessToJobObject").Call(job,handle)
    if success==0{return errors.New("IA_SOFTPAL_JOB_ASIGNACION_FALLO")}
    return nil
}

func startSoftpalJob(cmd *exec.Cmd, log *os.File)(*softpalJob,error){
    job,err:=newSoftpalJob()
    if err!=nil{_ =log.Close();return nil,err}
    if err=cmd.Start();err!=nil{
        kernel32.NewProc("CloseHandle").Call(job)
        _=log.Close()
        return nil,err
    }
    if err=assignSoftpalJob(job,cmd.Process.Pid);err!=nil{
        // Fail closed; do not leave an unmanaged onefile subprocess running.
        _=cmd.Process.Kill()
        _=cmd.Wait()
        kernel32.NewProc("CloseHandle").Call(job)
        _=log.Close()
        return nil,err
    }
    r:=&softpalJob{job:job,cmd:cmd,done:make(chan error,1)}
    go func(){
        err:=cmd.Wait()
        _=log.Close()
        r.done<-err
    }()
    return r,nil
}

// finish always closes the job object (and therefore all child processes),
// irrespective of whether the bootloader parent ended normally.
func (r *softpalJob) finish(maxWait time.Duration) bool{
    if r==nil{return true}
    r.lock.Lock()
    defer r.lock.Unlock()
    if r.finished{return true}
    completed:=false
    select {
    case err:=<-r.done:
        r.exitErr=err
        completed=true
    case <-time.After(maxWait):
        // Windows Job Object owns the PyInstaller bootloader and its children.
        kernel32.NewProc("TerminateJobObject").Call(r.job,0)
        select{
        case <-r.done:
        case <-time.After(3*time.Second):
        }
    }
    kernel32.NewProc("CloseHandle").Call(r.job)
    r.job=0
    r.finished=true
    return completed
}

func softpalWorkerCommand(worker string,args ...string)*exec.Cmd{
    cmd:=exec.Command(worker,args...)
    // Never inherit the game's own folder as working directory: this
    // is one cause of "Carpeta en uso" after the game closes.
    cmd.Dir=os.TempDir()
    cmd.SysProcAttr=&syscall.SysProcAttr{
        HideWindow:true,CreationFlags:0x08000000,
    }
    return cmd
}
