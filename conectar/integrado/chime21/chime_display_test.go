package main
import("os";"path/filepath";"strings";"testing")
func TestChimeDisplayTemporaryRestore(t *testing.T){
 root,side:=t.TempDir(),t.TempDir()
 p:=filepath.Join(root,"config.json")
 original:="{\r\n  \"vsync\": true,\r\n  \"window-mode\": \"Fullscreen\",\r\n  \"resolution\": [1920,1080]\r\n}\r\n"
 if e:=os.WriteFile(p,[]byte(original),0600);e!=nil{t.Fatal(e)}
 r:=chimeBeginDisplay(root,side,"auto")
 if r.Status!="temporary-mode-applied"||r.Effective!="Windowed"||!r.Changed{t.Fatal(r)}
 b,_:=os.ReadFile(p);if string(b)!=strings.Replace(original,"Fullscreen","Windowed",1){t.Fatal("other setting changed")}
 // Game changes another setting; keep it when restoring original mode.
 newer:=strings.Replace(string(b),"true","false",1)
 if e:=os.WriteFile(p,[]byte(newer),0600);e!=nil{t.Fatal(e)}
 if s,e:=chimeRestoreDisplay(root,side);s!="restored"||e!=nil{t.Fatal(s,e)}
 b,_=os.ReadFile(p);if string(b)!=strings.Replace(original,"true","false",1){t.Fatal("restore lost user settings")}
 // Interrupted session is recovered before preparing the next one.
 r=chimeBeginDisplay(root,side,"Borderless");if r.Effective!="Borderless"||!r.Changed{t.Fatal(r)}
 r=chimeBeginDisplay(root,side,"auto");if r.Original!="Fullscreen"||r.Effective!="Windowed"{t.Fatal(r)}
 // User explicitly changed presentation while playing: don't overwrite.
 if e:=os.WriteFile(p,[]byte(strings.Replace(original,"Fullscreen","Borderless",1)),0600);e!=nil{t.Fatal(e)}
 if s,e:=chimeRestoreDisplay(root,side);s!="user-changed"||e!=nil{t.Fatal(s,e)}
 b,_=os.ReadFile(p);if !strings.Contains(string(b),"Borderless"){t.Fatal("user mode lost")}
}
func TestChimeDisplayRefusesUnknownOrAmbiguous(t *testing.T){
 for _,raw:=range []string{
  `{"window-mode":"Unknown"}`,`{"window-mode":"Fullscreen","window-mode":"Fullscreen"}`,
  `{"window-mode":"Fullscreen","window-\u006dode":"Fullscreen"}`,`{"nested":{"window-mode":"Fullscreen"}}`,
 }{
  root,side:=t.TempDir(),t.TempDir();p:=filepath.Join(root,"config.json")
  if e:=os.WriteFile(p,[]byte(raw),0600);e!=nil{t.Fatal(e)}
  if r:=chimeBeginDisplay(root,side,"auto");r.Changed||r.Status!="unavailable"{t.Fatal(r)}
  b,_:=os.ReadFile(p);if string(b)!=raw{t.Fatal("modified unknown config")}
 }
 root,side:=t.TempDir(),t.TempDir()
 if r:=chimeBeginDisplay(root,side,"auto");r.Changed||r.Status!="unavailable"{t.Fatal(r)}
 if _,e:=os.Stat(filepath.Join(root,"config.json"));!os.IsNotExist(e){t.Fatal("invented game config")}
}
