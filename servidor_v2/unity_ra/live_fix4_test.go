package unityra

import (
 "strings"
 "testing"
)

func TestRA08Fix4ShortPhrasesAndLongPlan(t *testing.T){
 for _,text:=range []string{"Not really...","Mysterious Voice","Not yet.","Of course!","I’m here."}{
  if preparationLocale(Unit{Locale:"und",Text:text})!="en"{t.Fatalf("missing English phrase %q",text)}
 }
 if preparationLocale(Unit{Locale:"und",Text:"Alice"})!=""{t.Fatal("proper name guessed")}
 raw:=strings.Repeat("You are here. ",200)
 u:=prepUnit("StreamingAssets/dialogue/en.txt","long","en",raw)
 p,e:=BuildPreparationPlan(Inventory{State:"surveyed",Units:[]Unit{u}},strings.Repeat("a",64))
 if e!=nil||len(p.Units)!=1||p.Units[0].Text!=raw{t.Fatalf("long text lost: %v",e)}
}
