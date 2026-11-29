package main

import (
	"bytes"
	"crypto/md5"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"syscall"
	"testing"
)

func godotFix1Pack(t *testing.T, entries map[string][]byte) []byte {
	t.Helper()
	u:=binary.LittleEndian
	var data,dir bytes.Buffer
	names:=make([]string,0,len(entries));for name:=range entries{names=append(names,name)};sort.Strings(names)
	for _,name:=range names{
		raw:=entries[name]
		p:=[]byte("res://"+name);for len(p)%4!=0{p=append(p,0)}
		binary.Write(&dir,u,uint32(len(p)));dir.Write(p)
		binary.Write(&dir,u,uint64(data.Len()));binary.Write(&dir,u,uint64(len(raw)))
		digest:=md5.Sum(raw);dir.Write(digest[:]);binary.Write(&dir,u,uint32(0))
		data.Write(raw)
	}
	h:=make([]byte,104);copy(h,"GDPC")
	u.PutUint32(h[4:],4);u.PutUint32(h[8:],4);u.PutUint32(h[12:],7);u.PutUint32(h[16:],2)
	u.PutUint32(h[20:],2);u.PutUint64(h[24:],104);u.PutUint64(h[32:],uint64(104+data.Len()))
	var count [4]byte;u.PutUint32(count[:],uint32(len(entries)))
	out:=append(h,data.Bytes()...);out=append(out,count[:]...)
	return append(out,dir.Bytes()...)
}

func TestGodotFix1ReadOnlyPreparation(t *testing.T){
	entries:=map[string][]byte{
		"project.binary":godotR2Config("application/run/main_scene"),
		"dialogue.json":[]byte("{\"lines\":[{\"text\":\"Thank you for your help.\",\"id\":\"Internal dialogue identifier\"},{\"choices\":[\"You'll have your money.\",\"Does the rent include the leak?\"]},{\"text\":\"[b]Next scene[/b]\\nおはようございます。\"},{\"text\":\"Hello %s\"}],\"save_name\":\"Private name\"}"),
		"translations.csv":[]byte("key,en,ja\nINTERNAL,Continue please,おはようございます。\n"),
		"dialogue.txt":[]byte("Thank you for your help.\nHello {player}\n"),
		"probe.gdc":[]byte("Do not interpret compiled script bytes."),
		"save.txt":[]byte("Do not read an unrelated text file."),
		"broken.json":[]byte("{\"text\":\"Do not admit invalid JSON.\""),
	}
	pck:=godotFix1Pack(t,entries)
	want:=[]string{"Thank you for your help.","You'll have your money.","Does the rent include the leak?","Next scene","おはようございます。","Continue please"}
	sort.Strings(want)
	for _,embedded:=range []bool{false,true}{
		root:=t.TempDir();p:=filepath.Join(root,"Game.pck")
		raw:=pck;off:=int64(0)
		if embedded{
			p=filepath.Join(root,"Game.exe");prefix:=bytes.Repeat([]byte{0x31},4096);off=int64(len(prefix))
			raw=append(prefix,pck...);tail:=make([]byte,12);binary.LittleEndian.PutUint64(tail,uint64(len(pck)));copy(tail[8:],"GDPC");raw=append(raw,tail...)
		}
		if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
		d:=godotDetection{PackPath:p,PackOffset:off,Version:"4.7.2",PackFormat:4,ExportReady:true}
		plan,e:=godotPrepareScan(d,hash(raw));if e!=nil{t.Fatal(e)}
		sort.Strings(plan.Sources)
		if !reflect.DeepEqual(plan.Sources,want)||plan.Resources!=3||plan.Ignored!=4||plan.Limited{t.Fatal(plan)}
		if got,e:=os.ReadFile(p);e!=nil||!bytes.Equal(got,raw){t.Fatal("original changed",e)}
		bad:=append([]byte(nil),raw...)
		at:=bytes.Index(bad,entries["dialogue.json"]);if at<0{t.Fatal("fixture location")}
		bad[at+1]^=1
		if e=os.WriteFile(p,bad,0600);e!=nil{t.Fatal(e)}
		if _,e=godotPrepareScan(d,hash(bad));e==nil{t.Fatal("bad text resource checksum accepted")}
	}
}

func TestGodotFix1SafeSegments(t *testing.T){
	for _,s:=range []string{"Hello %s","[url=https://example.invalid]Link[/url]","[center]Unclosed layout","[b]Wrong close[/i]","res://script.gd","SAVE_KEY","{name} hello","[img]image.png[/img]","a.ñ"}{
		if got:=godotPrepareParts(s);len(got)!=0{t.Fatal(s,got)}
	}
	got:=godotPrepareParts("[b]Thank you for your help.[/b]\n[color=#AABBCC]Continue please[/color]")
	if !reflect.DeepEqual(got,[]string{"Thank you for your help.","Continue please"}){t.Fatal(got)}
}

func TestGodotFix1PreparationAvailabilityAndRecovery(t *testing.T){
	root:=t.TempDir();side:=filepath.Join(root,godotSide);hook:=filepath.Join(root,godotHook)
	if e:=os.Mkdir(side,0700);e!=nil{t.Fatal(e)};if e:=os.Mkdir(hook,0700);e!=nil{t.Fatal(e)}
	exe:=filepath.Join(root,"Game.exe")
	if e:=os.WriteFile(exe,[]byte("synthetic"),0600);e!=nil{t.Fatal(e)}
	d:=godotDetection{Root:root,Kind:"embedded-pck",Version:"4.7.2",PackFormat:4,ExportReady:true,Launcher:exe,PackPath:exe}
	m:=godotOwner{Schema:godotSchema,Bridge:hash(godotBridgeModern47),Override:hash([]byte(godotOverride)),Target:&godotTarget{Kind:d.Kind,Launcher:"Game.exe",Pack:"Game.exe"}}
	writeOwner:=func(){raw,e:=json.Marshal(m);if e!=nil{t.Fatal(e)};if e=os.WriteFile(filepath.Join(side,"owner-v1.json"),raw,0600);e!=nil{t.Fatal(e)}}
	writeOwner()
	if godotPrepareAvailable(d){t.Fatal("inactive installation admitted")}
	if e:=os.WriteFile(filepath.Join(hook,"bridge.gd"),godotBridgeModern47,0600);e!=nil{t.Fatal(e)}
	if e:=os.WriteFile(filepath.Join(root,"override.cfg"),[]byte(godotOverride),0600);e!=nil{t.Fatal(e)}
	if !godotPrepareAvailable(d){t.Fatal("current profile unavailable")}
	active:=filepath.Join(side,"active.lock")
	if e:=os.WriteFile(active,nil,0600);e!=nil{t.Fatal(e)}
	if godotPrepareAvailable(d){t.Fatal("active game admitted")}
	if e:=os.Remove(active);e!=nil{t.Fatal(e)}
	m.Bridge=hash(godotBridgeModernR15);writeOwner()
	if e:=os.WriteFile(filepath.Join(hook,"bridge.gd"),godotBridgeModernR15,0600);e!=nil{t.Fatal(e)}
	if godotPrepareAvailable(d){t.Fatal("old bridge admitted")}
	if !godotKnownBridgeSHA(m.Bridge){t.Fatal("lost R15 recovery")}
	if e:=godotRecover(exe);e!=nil{t.Fatal(e)}
	if !godotAbsent(filepath.Join(root,"override.cfg"))||!godotAbsent(hook){t.Fatal("old activation not restored")}
	for _,v:=range []string{"4.0","4.2","4.3","4.4","4.5","4.6","3.6","2.1.6"}{
		other:=d;other.Version=v
		if godotPrepareProfile(other){t.Fatal("mismatched format admitted",v)}
	}
}

func TestGodotFix1SafeInstallDiagnostic(t *testing.T){
	e:=&os.PathError{Op:"rename",Path:"E:\\private\\game",Err:syscall.Errno(5)}
	got:=godotIOPhase("PUBLICAR_PUENTE",e).Error()
	if got!="IA_GODOT_PUBLICAR_PUENTE_OS_5"||strings.Contains(got,"private"){t.Fatal(got)}
	if godotIOPhase("PHASE",errors.New("IA_GODOT_EXISTENTE")).Error()!="IA_GODOT_EXISTENTE"{t.Fatal("known code lost")}
}

func TestGodotFix4MenuCaptionsKeepIdentifiersProtected(t *testing.T){
 for _,source:=range []string{"START","PLAY","CONTINUE","OPTIONS","SETTINGS","EXIT"}{
  if got:=godotPrepareParts(source);!reflect.DeepEqual(got,[]string{source}){t.Fatal(source,got)}
 }
 for _,source:=range []string{"SAVE_KEY","INTERNAL","MENU_START","1234","res://file.gd","[url=https://example.invalid]PLAY[/url]"}{
  if godotPrepareEligible(source){t.Fatal("technical source admitted",source)}
 }
}

func TestGodotFix42ExpandedInventoryAndProse(t *testing.T){
 if !godotPrepareEligible("Buy courses/upgrades to improve skills."){t.Fatal("ordinary prose rejected")}
 for _,v:=range []string{"Open res://script.gd","folder/file.txt","https://example.invalid/path"}{if godotPrepareEligible(v){t.Fatal("path admitted",v)}}
 var values []string
 for i:=0;i<5200;i++{values=append(values,fmt.Sprintf("Authored dialogue line number %d.",i))}
 data,err:=json.Marshal(map[string][]string{"dialogues":values});if err!=nil{t.Fatal(err)}
 raw:=godotFix1Pack(t,map[string][]byte{"project.binary":godotR2Config("application/run/main_scene"),"dialogue.json":data})
 p:=filepath.Join(t.TempDir(),"Game.pck");if err=os.WriteFile(p,raw,0600);err!=nil{t.Fatal(err)}
 plan,err:=godotPrepareScan(godotDetection{PackPath:p,PackFormat:4,Version:"4.7.2"},hash(raw));if err!=nil||len(plan.Sources)!=len(values)||plan.Limited{t.Fatal(len(plan.Sources),plan.Limited,err)}
 if after,err:=os.ReadFile(p);err!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",err)}
}
