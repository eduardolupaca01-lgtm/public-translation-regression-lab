package main

import ("testing";"reflect")

func TestGodotFix53ImplicitDialogicEffect(t *testing.T) {
    raw:="[shake rate=20.0 level=5 connected=1]Wait here [i]friend[/i]."
    want:=[]string{"Wait here","friend"}
    if got:=godotPrepareParts(raw);!reflect.DeepEqual(got,want){t.Fatalf("got %#v want %#v",got,want)}
    for _,bad:=range []string{"[wave unknown=1]Please follow me.","[url=https://example.org]Click here.","[shake rate=20.0]Wait here[/b]"} {
        if godotPrepareParts(bad)!=nil{t.Fatalf("unsafe markup accepted: %q",bad)}
    }
}
