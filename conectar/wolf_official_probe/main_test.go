package main

import (
    "archive/zip"
    "encoding/json"
    "os"
    "path/filepath"
    "reflect"
    "strings"
    "testing"
)
func writeFile(t *testing.T,root,rel,content string) {
    t.Helper();p:=filepath.Join(root,filepath.FromSlash(rel))
    if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(p,[]byte(content),0600);e!=nil{t.Fatal(e)}
}
func makeGame(t *testing.T,root string) {
    t.Helper()
    for _,p:=range []string{"GamePro.exe","Config.exe","Data/BasicData/Game.dat","Data/BasicData/CommonEvent.dat","Data/BasicData/DataBase.dat","Data/BasicData/DataBase.project","Data/MapData/Map000.mps","Data/Game.data","Data/Text/labels.txt","Data/MapData/map.png","Data/Animation/large.png","Data/SE/test.wav","dump/db/DataBase.json","Save/one.sav"}{writeFile(t,root,p,"neutral fixture")}
}
func makeWorkbook(p string)error{
    if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{return e}
    f,e:=os.Create(p);if e!=nil{return e};z:=zip.NewWriter(f)
    parts:=map[string]string{
        "xl/sharedStrings.xml":`<sst><si><t>Code (No Change)</t></si><si><t>Original text (No Change)</t></si><si><t>DB-U-22-42-4</t></si><si><t>The library opens at nine.</t></si><si><t>COMMON-0-2-0</t></si><si><r><t>Open </t></r><r><t>the door.</t></r></si></sst>`,
        "xl/worksheets/sheet1.xml":`<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="F1" t="s"><v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v></c><c r="F2" t="s"><v>3</v></c></row><row r="3"><c r="A3" t="s"><v>4</v></c><c r="F3" t="s"><v>5</v></c></row><row r="4"><c r="A4" t="inlineStr"><is><t>SecretNeutral-12</t></is></c><c r="F4" t="inlineStr"><is><t>Another neutral sentence.</t></is></c></row><row r="5"><c r="A5" t="inlineStr"><is><t>DB-U-22-43-4</t></is></c><c r="F5"><f>1+1</f><v>2</v></c></row></sheetData></worksheet>`,
    }
    for n,s:=range parts{w,e:=z.Create(n);if e!=nil{f.Close();return e};if _,e=w.Write([]byte(s));e!=nil{f.Close();return e}}
    if e=z.Close();e!=nil{f.Close();return e};return f.Close()
}
func TestMain(m *testing.M) {
    // Neutral subprocess, not the official executable and not a game.
    if len(os.Args)>1&&os.Args[1]=="-mode"{
        if len(os.Args)!=7||os.Args[2]!="EXTRACT"||os.Args[3]!="-gamedata"||os.Args[5]!="-mes_lang"||os.Args[6]!="EN"{os.Exit(20)}
        if e:=makeWorkbook(filepath.Join(os.Args[4],"WOLF_Translation_Support_Tool_Data","WOLF_Translation_Text.xlsx"));e!=nil{os.Exit(21)}
        os.Exit(0)
    }
    os.Exit(m.Run())
}
func TestStageAndPrivateCopy(t *testing.T){
    top:=t.TempDir();root:=filepath.Join(top,"IA Traductora",".local","WOLF","juego");makeGame(t,root)
    got,exe,private,e:=chooseGame(top);if e!=nil||got!=root||exe!="GamePro.exe"||!private{t.Fatalf("chooseGame %v %v %v %v",got,exe,private,e)}
    dst:=t.TempDir();m,bytes,e:=stageGame(root,dst,exe);if e!=nil||len(m)!=9||bytes<=0{t.Fatalf("stage count %d bytes %d err %v",len(m),bytes,e)}
    for _,p:=range []string{"Data/MapData/map.png","Data/Animation/large.png","Data/SE/test.wav","dump/db/DataBase.json","Save/one.sav"}{if _,e:=os.Stat(filepath.Join(dst,filepath.FromSlash(p)));!os.IsNotExist(e){t.Errorf("copied nonresource %s",p)}}
    if !unchanged(root,m){t.Fatal("source not unchanged")}
    writeFile(t,dst,"Data/BasicData/DataBase.dat","simulated output")
    if !unchanged(root,m){t.Fatal("private output affected source")}
    if args:=toolArgs(dst);!reflect.DeepEqual(args,[]string{"-mode","EXTRACT","-gamedata",dst,"-mes_lang","EN"}){t.Fatal(args)}
}
func TestWorkbook(t *testing.T){
    p:=filepath.Join(t.TempDir(),"WOLF_Translation_Text.xlsx");if e:=makeWorkbook(p);e!=nil{t.Fatal(e)}
    rep,e:=inspectWorkbook(p);if e!=nil{t.Fatal(e)}
    if rep.Rows!=4||rep.NonemptySource!=4||rep.DatabaseLikeRows!=1||rep.FormulaRows!=1||rep.CodeShapes["DB-U-#-#-#"]!=2||rep.CodeShapes["?-#"]!=1{t.Fatalf("%+v",rep)}
    b,_:=json.Marshal(rep);for _,s:=range []string{"library","door","SecretNeutral","Another neutral"}{if strings.Contains(string(b),s){t.Fatal("report exposed workbook data")}}
}
func TestOfficialCLIContract(t *testing.T){
    exe,e:=os.Executable();if e!=nil{t.Fatal(e)}
    dir:=filepath.Join(t.TempDir(),"with spaces");if e=os.Mkdir(dir,0700);e!=nil{t.Fatal(e)}
    code,timed,e:=runOfficial(exe,dir);if e!=nil||timed||code==nil||*code!=0{t.Fatalf("%v %v %v",code,timed,e)}
    rep,e:=inspectWorkbook(filepath.Join(dir,"WOLF_Translation_Support_Tool_Data","WOLF_Translation_Text.xlsx"));if e!=nil||rep.DatabaseLikeRows!=1{t.Fatalf("report %+v error %v",rep,e)}
}
func TestRefuseLinks(t *testing.T){
    root:=t.TempDir();makeGame(t,root)
    target:=filepath.Join(root,"Data","BasicData","notAllowed.dat")
    if e:=os.Symlink(filepath.Join(root,"GamePro.exe"),target);e!=nil{t.Skip("symlink creation unavailable")}
    if _,_,e:=stageGame(root,t.TempDir(),"GamePro.exe");e==nil{t.Fatal("accepted link")}
}
