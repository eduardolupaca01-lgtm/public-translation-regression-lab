//go:build windows && amd64

package main

import (
 "bytes"
 "encoding/hex"
 "os"
 "path/filepath"
 "testing"
)

// Exercise the native memory transaction through real Windows memory APIs
// using a synthetic x86-shaped parser frame in our own test process.
// No game executable, private save, or copyrighted text is distributed.
func TestREALLIVEChoiceParserNativeMemory(t *testing.T){
 var block uintptr
 for a:=uintptr(0x20000000);a<0x40000000;a+=0x1000000{
  block,_,_=kernel32.NewProc("VirtualAlloc").Call(a,0x10000,0x3000,4)
  if block!=0{break}
 }
 if block==0||block>0xfffeffff{t.Fatal("low-address test allocation unavailable")}
 defer kernel32.NewProc("VirtualFree").Call(block,0,0x8000)
 mem:=uint32(block);frameAddr:=mem+0x2000;parent:=mem+0x2200;buf:=mem+0x4000;script:=mem+0x6000;object:=mem+0x7000
 root:=t.TempDir()
 if err:=os.Mkdir(filepath.Join(root,"requests"),0700);err!=nil{t.Fatal(err)}
 d:=debugger{handle:^uintptr(0),base:0x400000,ipc:root,requested:map[string]bool{},pending:map[string]bool{},applied:map[string]bool{},catalog:map[string]bool{},warm:map[string]translationResult{}}
 d.status.ChoiceVerified=true
 write:=func(addr uint32,b []byte){t.Helper();if !d.write(addr,b){t.Fatalf("native fixture write: %x",addr)}}
 // All three known native selection routes, short and longer target.
 for i,parentRVA:=range []uint32{0x1273b1,0x12757a,0x61f38}{
  raw:=append([]byte("Choose a path"),0);body:=[]byte("Elige un camino alternativo")
  if i==1{body=[]byte("Sigue")}
  if i==2{raw=append([]byte(`Choose "A"`),0);body=[]byte(`Elige "A" ahora`)}
  id:=choiceKey(raw[:len(raw)-1]);d.catalog[id]=true;d.warm[id]=translationResult{ID:id,TextHex:hex.EncodeToString(body)}
  quoted:=choiceLiteral(raw)
  scriptData:=append(append([]byte{},quoted...),0x0a,0x34,0x12,'}')
  original:=bytes.Repeat([]byte{0x5a},128);copy(original,raw)
  write(buf,original);write(script,scriptData)
  savedParent:=make([]byte,16);put32(savedParent,4,d.base+parentRVA);put32(savedParent,12,object)
  write(parent,savedParent)
  frame:=make([]byte,0x5c)
  put32(frame,0x04,object) // [EBP-30]: selection group object
  put32(frame,0x14,0x1234) // native allocation handle
  put32(frame,0x1c,0x1000) // native capacity
  put32(frame,0x24,buf)
  put32(frame,0x28,0xffffffff)
  cursor:=script+uint32(len(quoted))
  put32(frame,0x30,cursor)
  put32(frame,0x34,parent)
  put32(frame,0x38,d.base+choiceBuildReturn)
  put32(frame,0x4c,object+0x100)
  put32(frame,0x58,1)
  write(frameAddr-0x34,frame)
  c:=wowContext{Ebp:frameAddr,Eax:object+0x100,Edx:0xffffffff,Esi:cursor,Edi:buf+uint32(len(raw)-1),Ebx:uint32(len(raw))}
  before:=c
  edit,ok:=d.choiceEnter(&c)
  if !ok{t.Fatalf("route %x rejected: %s",parentRVA,d.status.ChoiceLastGuard)}
  expected:=before;expected.Ebx=uint32(len(body)+1)
  if c!=expected{t.Fatal("choice altered non-length register")}
  target:=append([]byte{},original...)
  n:=max(len(raw),len(body)+1)
  clear(target[:n]);copy(target,body)
  if !bytes.Equal(d.read(buf,len(target)),target){t.Fatal("native label mismatch or out-of-bounds modification")}
  if !bytes.Equal(d.read(script,len(scriptData)),scriptData)||!bytes.Equal(d.read(frameAddr-0x34,len(frame)),frame)||!bytes.Equal(d.read(parent,len(savedParent)),savedParent){t.Fatal("script or branch frame changed")}
  if !d.rollbackChoice(edit)||!bytes.Equal(d.read(buf,len(original)),original){t.Fatal("native rollback failed")}
  // The count pass must never alter the label or register state.
  put32(frame,0x38,d.base+choiceCountReturn);put32(frame,0x58,0);write(frameAddr-0x34,frame)
  c=before
  if _,ok=d.choiceEnter(&c);ok||c!=before||!bytes.Equal(d.read(buf,len(original)),original){t.Fatal("count pass changed")}
  // Dynamic or non-literal source bytes must remain untouched even
  // when the final visible value would have a matching catalogue ID.
  put32(frame,0x38,d.base+choiceBuildReturn);put32(frame,0x58,1);write(frameAddr-0x34,frame)
  bad:=append([]byte{},scriptData...);bad[0]='#';write(script,bad);c=before
  if _,ok=d.choiceEnter(&c);ok||c!=before||d.status.ChoiceLastGuard!="source-literal"||!bytes.Equal(d.read(buf,len(original)),original){t.Fatal("non-literal accepted")}
 }
 if d.status.ChoiceMenuMain==0||d.status.ChoiceMenuOther==0||d.status.ChoiceMenuWindow==0||d.status.ChoiceCountPass!=3{t.Fatal("native paths not covered")}
}
