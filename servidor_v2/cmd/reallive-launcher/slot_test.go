package main
import("bytes";"testing")
func TestREALLIVESlot(t *testing.T){
 src:=[]byte(`"Good morning, friend."`)
 data:=append(append([]byte{},src...),suffix...)
 if !bytes.Equal(sourceSlot(data),src){t.Fatal("known slot rejected")}
 dst:=[]byte(`"Buenos dias, amigo."`);dst=append(dst,bytes.Repeat([]byte{','},len(src)-len(dst))...)
 if len(dst)!=len(src){t.Fatalf("fixture lengths %d %d",len(dst),len(src))}
 if !validSlot(src,dst){t.Fatal("valid same-size slot rejected")}
 dst[len(dst)-1]='#';if validSlot(src,dst){t.Fatal("command padding accepted")}
 if sourceSlot([]byte(`"unknown"`))!=nil{t.Fatal("missing suffix accepted")}
}
