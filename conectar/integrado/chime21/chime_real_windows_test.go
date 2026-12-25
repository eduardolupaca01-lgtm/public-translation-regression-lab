//go:build windows

package main

import("context";"encoding/binary";"os";"path/filepath";"strings";"sync/atomic";"testing";"time")
func TestChimeRealOPUS(t *testing.T){
 worker:=os.Getenv("CHIME_TEST_WORKER")
 if worker==""{t.Skip("real worker is supplied by package build")}
 src,_,e:=chimeOrderedTargets(probeNeutralMO(binary.LittleEndian),map[string]string{"A name":"Thank you for your help.","Keep %d\n%s":"こんにちは。"},true)
 if e!=nil{t.Fatal(e)}
 q,e:=chimeQueueFromMO(src);if e!=nil{t.Fatal(e)}
 dir:=t.TempDir();if e=q.openMemory(dir);e!=nil{t.Fatal(e)}
 ctx,cancel:=context.WithTimeout(context.Background(),180*time.Second);defer cancel()
 var ready atomic.Bool
 if e=chimeRunOPUS(ctx,worker,filepath.Join(dir,"worker-cache"),q,func(){ready.Store(true)});e!=nil{t.Fatal(e)}
 c,targets:=q.snapshot();q.journal.Close()
 if !ready.Load()||c.Rejected!=0||c.Pending!=0||c.New!=2||(!strings.Contains(strings.ToLower(targets["Thank you for your help."]),"graci")&&!strings.Contains(strings.ToLower(targets["Thank you for your help."]),"agrade"))||targets["こんにちは。"]=="こんにちは。"||targets["こんにちは。"]==""{t.Fatal(c,targets)}
 q2,e:=chimeQueueFromMO(src);if e!=nil{t.Fatal(e)};if e=q2.openMemory(dir);e!=nil{t.Fatal(e)};defer q2.journal.Close()
 if c=q2.count();c.Cached!=2||c.Pending!=0{t.Fatal(c)}
 h:=chimeNewHUD(q2,&ready,false);defer h.close()
 until:=time.Now().Add(4*time.Second);for !h.available.Load()&&time.Now().Before(until){time.Sleep(50*time.Millisecond)}
 if !h.available.Load(){t.Fatal("F10 panel native window creation")}
 t.Log("CHIME21_REAL_OPUS_EN_JA_ES_MEMORY_AND_NATIVE_PANEL_CREATED")
}
