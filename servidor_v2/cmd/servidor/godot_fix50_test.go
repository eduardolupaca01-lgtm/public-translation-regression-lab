package main
import("reflect";"testing")
func TestGodotFix50QuotedDialogueInventory(t *testing.T){
 raw:="# not dialogue\n@bg scene_1\n\"ミナ:\n「明日は休みです。♥\n公園へ行きます」\"\n\n\"ルナ: こんにちは。\"\n"
 values,names,ok:=godotQuotedVNFix50(raw)
 if !ok||!reflect.DeepEqual(names,[]string{"ミナ","ルナ"})||!reflect.DeepEqual(values,[]string{"ミナ","「明日は休みです。♥","公園へ行きます」","ルナ","こんにちは。"}){t.Fatal(values,names,ok)}
 for _,bad:=range []string{"@bg scene\n\"ミナ: こんにちは","\"ミナ: こんにちは\"\nforeign code\n\"ルナ: こんにちは\"","\"ミナ: こんにちは\""}{if _,_,ok:=godotQuotedVNFix50(bad);ok{t.Fatal("invalid record accepted")}}
 var found []string
 if !godotPrepareExtract("data/story/fixture.txt",[]byte(raw),func(v string){found=append(found,v)})||!reflect.DeepEqual(found,values){t.Fatal(found)}
}
