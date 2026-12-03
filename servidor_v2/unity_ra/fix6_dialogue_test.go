package unityra

import ("strings"; "testing")

func TestRA08Fix6TypedTableExtractsDialogueOnly(t *testing.T) {
 source := "id\tcommand\tspeaker\ttext\tresource\tcondition\n" +
  "line01\tDIALOGUE\tSpeaker\tThe gate is open.\tAssets/scene/path\tflag=1\n" +
  "line02\tDIALOGUE\tSpeaker\tYou should follow me.\tother_asset\tx=2\n" +
  "line03\tDIALOGUE\tSpeaker\tThis is your choice.\tref\t0\n" +
  "line04\tCHOICE\tMe\tFly next to me.\tbranch/route\tunlock=1\n" +
  "line05\tSET_FLAG\t\tset some technical thing\t\t\n"
 units,e:=StructuredCandidates("dialogue/test.txt",[]byte(source));if e!=nil{t.Fatal(e)}
 if len(units)!=4{t.Fatalf("got %d rows",len(units))}
 for _,u:=range units{if u.Locale!="en"||strings.Contains(u.Text,"\t")||!strings.HasSuffix(u.Context,"/text")||u.SHA256!=sha([]byte(source)){t.Fatalf("invalid candidate: %+v",u)}}
 if units[3].Text!="Fly next to me."{t.Fatal("wrong dialogue column")}
 if strings.Contains(units[0].Text,"Speaker")||strings.Contains(units[0].Text,"Assets/"){t.Fatal("technical fields leaked")}
 plan,e:=BuildPreparationPlan(Inventory{State:"partial",Units:units},strings.Repeat("a",64))
 if e!=nil||len(plan.Units)!=4{t.Fatalf("plan %d, %v",len(plan.Units),e)}
}
func TestRA08Fix6TypedJSONNeverTranslatesMetadata(t *testing.T) {
 raw:=[]byte(`{"resourcePath":"Assets/Dialogue/local","nodes":[{"type":"DIALOGUE","id":"line","speaker":"PrivateName","locale":"en","text":"A bright day."},{"command":"CHOICE","text":"Happy?"}],"info":{"text":"Not a dialogue object"}}`)
 units,e:=StructuredCandidates("scenario/schema.txt",raw)
 if e!=nil||len(units)!=2{t.Fatalf("%+v %v",units,e)}
 for _,u:=range units{if u.Text=="Not a dialogue object"||strings.Contains(u.Text,"Assets/"){t.Fatal("metadata translated")}}
 units,e=StructuredCandidates("scenario/metadata.txt",[]byte(`{"resourcePath":"Dialogue/secret","nodeId":"id"}`))
 if e!=nil||len(units)!=0{t.Fatal("metadata not ignored",e)}
 if u,e:=StructuredCandidates("scenario/duplicate.txt",[]byte(`{"type":"DIALOGUE","text":"Hello.","text":"Changed."}`));e==nil||len(u)!=0{t.Fatal("duplicate JSON keys accepted")}
}
func TestRA08Fix6IdentityAndPartialParserFailure(t *testing.T) {
 source:="same\tDIALOGUE\tSpeaker\tHello.\n"+"same\tDIALOGUE\tSpeaker\tHello.\n"
 units,e:=StructuredCandidates("scenario/repeated.txt",[]byte(source))
 if e!=nil||len(units)!=2||units[0].Context==units[1].Context{t.Fatal("row identities lost",e)}
 source+="incomplete\tDIALOGUE\tonly-three\n"
 if units,e=StructuredCandidates("scenario/invalid.txt",[]byte(source));e==nil||len(units)!=0{t.Fatal("partial table accepted")}
 for _,s:=range []string{`"resourcePath": "Dialogue/opening",`,`asset/texture/file`,`row\tDIALOGUE\tspeaker\tHello`,"{\"id\":3}","variable_name"}{if naturalDialogue(strings.ReplaceAll(s,`\t`,"\t")){t.Fatal("technical source accepted",s)}}
 for _,s:=range []string{"Happy?","Like...","<b>Hello {name}!</b>","A bright day."}{if !naturalDialogue(s){t.Fatal("natural text rejected",s)}}
}
func TestRA08Fix6PrivateDiagnostics(t *testing.T) {
 got:=rejectionDetails(map[string]int{"source_structure":75,"quality":2})
 if !strings.Contains(got,"source_structure: 75")||!strings.Contains(got,"quality: 2"){t.Fatal(got)}
 for _,m:=range []map[string]int{{"private dialogue":1},{"quality":-1}}{if strings.Contains(rejectionDetails(m),"private dialogue")||!strings.Contains(rejectionDetails(m),"INVALID"){t.Fatal("unsafe report")}}
}
