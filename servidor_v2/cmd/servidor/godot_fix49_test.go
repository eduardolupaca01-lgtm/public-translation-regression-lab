package main
import("reflect";"strings";"testing")
func TestGodotFix49LiteralJapaneseBracketPreparation(t *testing.T){
    cases:=[]struct{raw string;want []string}{
        {"[図書館へ行く]",[]string{"図書館へ行く"}},
        {"「明日は休みです。」",[]string{"明日は休みです。"}},
        {"【公園への案内】",[]string{"公園への案内"}},
        {"[b][図書館へ行く][/b]",[]string{"図書館へ行く"}},
        {"朝です。[図書館へ行く]",[]string{"朝です。","図書館へ行く"}},
        {"["+strings.Repeat("日本語",12)+"]",[]string{strings.Repeat("日本語",12)}},
        {"[res://日本語.txt]",nil},{"[id_日本語=1]",nil},{"[日本語%name]",nil},
        {"[unknown]日本語[/unknown]",nil},{"[日本語",nil},{"[日本語[別の文]]",nil},
    }
    for _,c:=range cases{if got:=godotPrepareParts(c.raw);!reflect.DeepEqual(got,c.want){t.Errorf("%q: got %#v want %#v",c.raw,got,c.want)}}
}
