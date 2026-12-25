package main
import ("bufio";"bytes";"encoding/binary";"os";"strings";"testing")
func TestChimeAllCatalogueAndMemory(t *testing.T){
 source:=probeNeutralMO(binary.LittleEndian)
 q,e:=chimeQueueFromMO(source);if e!=nil{t.Fatal(e)}
 c:=q.count();if c.Entries!=5||c.Pending!=2||c.Dictionary!=3||c.Indexed!=5{t.Fatal(c)}
 dir:=t.TempDir();if e=q.openMemory(dir);e!=nil{t.Fatal(e)}
 tasks:=q.remaining();if len(tasks)!=2{t.Fatal(tasks)}
 for _,task:=range tasks{var target string
  switch task.Text{case "Keep %d\n%s":target="Conserva %d\n%s";case "A name":target="Un nombre";default:t.Fatal(task)}
  if e=q.commit(task,chimeReply{ID:task.ID,Translated:target});e!=nil{t.Fatal(e)}
 }
 q.journal.Close()
 c,targets:=q.snapshot();if c.New!=2||c.Pending!=0||c.Applied!=5{t.Fatal(c)}
 full,n,e:=chimeBuildFull(source,targets);if e!=nil||n!=5{t.Fatal(n,e)}
 idx,e:=chimeReadIndex(bytes.NewReader(full),int64(len(full)));if e!=nil{t.Fatal(e)}
 x:=idx.entries[0];mo:=full[x.off:x.off+x.size]
 if e=chimeNativeSequentialMO(mo);e!=nil{t.Fatal(e)}
 if probeValue(mo,4,binary.LittleEndian)!="Conserva %d\n%s"{t.Fatal("control")}
 q2,e:=chimeQueueFromMO(source);if e!=nil{t.Fatal(e)}
 if e=q2.openMemory(dir);e!=nil{t.Fatal(e)};defer q2.journal.Close()
 if c=q2.count();c.Cached!=2||c.Pending!=0{t.Fatal(c)}
}
func TestChimeControlsAndReply(t *testing.T){
 for _,v:=range []string{"Sin número\n%s","Conserva %s\n%d","Conserva %d %s","Conserva %d\n%s\uFFFD"}{if chimeValidTarget("Keep %d\n%s",v){t.Fatal("bad target",v)}}
 if !chimeValidTarget("Keep %d\n%s","Conserva %d\n%s"){t.Fatal("valid target")}
 items:=[]chimeTask{{ID:2,Text:"Hello"},{ID:1,Text:"World"}}
 r,e:=chimeReadReply(bufio.NewReader(strings.NewReader("{\"results\":[{\"id\":1,\"translated\":\"Mundo\"},{\"id\":2,\"translated\":\"Hola\"}]}\n")),items)
 if e!=nil||r[0].Translated!="Hola"||r[1].Translated!="Mundo"{t.Fatal(r,e)}
 if _,e=chimeReadReply(bufio.NewReader(strings.NewReader("{\"results\":[{\"id\":1},{\"id\":1}]}\n")),items);e==nil{t.Fatal("duplicate")}
}
func TestChimeFullOwnership(t *testing.T){
 root:=t.TempDir();source:=probeNeutralMO(binary.LittleEndian)
 original,e:=chimeProbeMakeArchive(source);if e!=nil{t.Fatal(e)}
 full,_,e:=chimeBuildFull(source,map[string]string{"Save":"Guardar"});if e!=nil{t.Fatal(e)}
 v:=chimeVariantSet{SourceSHA:chimeSHA(source),Original:original,Full:full}
 if e=chimeSelectPack(root,"full",v);e!=nil{t.Fatal(e)}
 if got,e:=chimeOwnedPack(root,v);got!="full"||e!=nil{t.Fatal(got,e)}
 if e=chimeSelectPack(root,"original",v);e!=nil{t.Fatal(e)}
 if _,e=os.Stat(root+"/"+chimeProbeFilename);!os.IsNotExist(e){t.Fatal("not restored")}
}
