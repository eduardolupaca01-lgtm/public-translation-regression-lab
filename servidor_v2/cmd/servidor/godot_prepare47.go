package main

// Read-only preparation of verified Godot 1.x–4.x export text resources. Never
// deserialize Godot objects, decompile scripts, extract files, launch the
// game, or touch save data. Use the installed, package-verified local worker.
import (
	"crypto/md5"
	"crypto/rand"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strings"
	"syscall"
	"time"
	"unicode/utf8"
)

const godotPrepareLimit = 100000
const godotPrepareFileLimit = 8 << 20
const godotPrepareBytesLimit = 256 << 20
const godotPrepareTextLimit = 16 << 20
const godotPreparePlanLimit = 32 << 20
const godotPrepareSchema = "ia-godot-prepare-v1"

var godotPrepareLetters = regexp.MustCompile("[A-Za-z\\x{3040}-\\x{30ff}\\x{3400}-\\x{9fff}]")
var godotPrepareKey = regexp.MustCompile("^[A-Z0-9_]+$|^[A-Za-z_][\\pL\\pN_]*(?:\\.[\\pL\\pN_]+)+$|^(?:res|user|https?):")
var godotPrepareColor = regexp.MustCompile("^color=(#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?|black|white|red|green|blue|yellow|orange|purple|pink|cyan|magenta|gray|grey|brown|lime|navy|teal|aqua|gold|silver|violet|coral)$")
var godotPrepareProperty = regexp.MustCompile("(?m)^\\s*(?:text|dialogue|caption|message|tooltip_text|bbcode_text|bbcode|title|description|prompt|choice_text|option_text|button_text|answer_text|reply_text|display_text|menu_text|label_text|dialogue_text|quest_description|skill_description|choice_label|option_label|(?:popup/)?item_[0-9]+/text|tab_[0-9]+/(?:title|text))\\s*=\\s*(\"(?:[^\"\\\\\\r\\n]|\\\\.)*\")\\s*$")
var godotPrepareCode = regexp.MustCompile("^IA_[A-Z0-9_]{3,106}$")

type godotPreparePlan struct {
	Schema string   `json:"schema"`
	Target string   `json:"target_sha256"`
	Sources []string `json:"sources"`
	Resources int   `json:"resources"`
	Ignored int     `json:"ignored"`
	Limited bool    `json:"limited"`
}
type godotPrepareReport struct {
	Schema string `json:"schema"`
	Candidates int `json:"candidates"`
	Accepted int `json:"accepted"`
	Hits int `json:"cache_hits"`
	Rejected int `json:"rejected"`
	Resources int `json:"resources"`
	Ignored int `json:"ignored"`
	Limited bool `json:"limited"`
}

// Only conventional standalone menu captions are exceptions to the identifier guard.
func godotMenuCaption(s string) bool {
 switch strings.TrimSpace(s) { case "START","PLAY","CONTINUE","LOAD","SAVE","OPTIONS","SETTINGS","EXIT","QUIT","BACK","RESUME","GALLERY","CREDITS","HELP","MENU","LANGUAGE","CONTROLS","AUDIO","VIDEO","PAUSE","RETURN","NEXT","PREVIOUS","GAMEPLAY","VIDEOS","TUTORIAL","HISTORY","INVENTORY","STATUS","ABOUT","NEWS","UPDATES","GUIDE","RETRY","CONFIRM","CANCEL","YES","NO","SOUND","MUSIC","DISPLAY","GRAPHICS","SURVIVOR","BUILDER","LEADER","FARMER","REST","CLOSE","BUILDING","TASKS","QUESTS","SKILLS","ABILITIES","EQUIPMENT","MAP","JOURNAL","CHARACTERS","SHOP","BUY","SELL","TALK","ATTACK","DEFEND","CRAFT","TRAIN","SELECT","ACCEPT","DECLINE","DIFFICULTY","NEW","NORMAL","EASY","HARD": return true }
 return false
}

// A slash between words in a sentence is prose; resource paths, URLs,
// slash commands and standalone path-like tokens remain excluded.
var godotFractionToken=regexp.MustCompile("^\\(?[0-9]+/[0-9]+[.,;:!?)]*$")
var godotPercentNumber=regexp.MustCompile("[0-9]+([.,][0-9]+)*[  ]*%")

func godotPercentOK(s string)bool{
 if strings.Count(s,"%")!=len(godotPercentNumber.FindAllStringIndex(s,-1)){return false}
 for i:=0;i+1<len(s);i++{if s[i]=='%'&&strings.ContainsRune("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_",rune(s[i+1])){return false}}
 return true
}
func godotDisplayKey(s string)bool{
 if len(s)==1&&strings.Contains("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",s){return true}
 switch s{case "Space","Enter","Return","Esc","Escape","Tab","Backspace","Delete","Shift","Ctrl","Control","Alt","Up","Down","Left","Right","Left Mouse Button","Right Mouse Button","Middle Mouse Button","LMB","RMB","MMB","F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12":return true}
 return false
}

func godotProseSlash(s string)bool{
 if !strings.Contains(s,"/"){return true}
 if !strings.Contains(s," ")||strings.Contains(s,"//")||strings.HasPrefix(strings.TrimSpace(s),"/"){return false}
 for _,word:=range strings.Fields(s){
  if strings.Contains(word,"/")&&!godotFractionToken.MatchString(word)&&(strings.Contains(word,".")||strings.Contains(word,":")||strings.HasPrefix(word,"/")||strings.HasSuffix(word,"/")){return false}
 }
 return true
}
func godotPrepareEligible(s string) bool {
	n:=utf8.RuneCountInString(s)
	return utf8.ValidString(s)&&n>=2&&n<=4096&&godotPrepareLetters.MatchString(s)&&
		(!godotPrepareKey.MatchString(strings.TrimSpace(s))||godotMenuCaption(s))&&!strings.ContainsAny(s,"[]{}\\\n\r\t<>=\x00")&&godotProseSlash(s)&&godotPercentOK(s)
}

// Match the native bridge's restricted BBCode and line-break segmentation.
// A whole unsupported expression is not admitted piecemeal.
func godotPrepareParts(s string) []string {
	if godotPrepareEligible(s){return []string{s}}
	if !utf8.ValidString(s)||utf8.RuneCountInString(s)>65536||strings.ContainsAny(s,"\r\t\x00"){return nil}
	var out,stack []string
	piece:=func(part string)bool{
		core:=strings.TrimSpace(part)
		if core==""{return true}
		if godotPrepareEligible(core){out=append(out,core);return len(out)<=256}
		return !godotPrepareLetters.MatchString(core)&&!strings.ContainsAny(core,"[]{}%\\<>/=")
	}
	start:=0
	for i:=0;i<len(s);{
		if s[i]!='['&&s[i]!=']'&&s[i]!='\n'{i++;continue}
		if !piece(s[start:i]){return nil}
		switch s[i]{
		case '\n':i++
		case '[':
			k:=strings.IndexByte(s[i+1:],']')
			if k<0||k>63{return nil}
			tag:=s[i+1:i+1+k]
			if godotDisplayKey(tag){i+=k+2;start=i;continue}
			if strings.HasPrefix(tag,"/"){
				if len(stack)==0||stack[len(stack)-1]!=tag[1:]{return nil}
				stack=stack[:len(stack)-1]
			}else{
				name:=tag
				switch tag{
				case "b","i","u","s","center","left","right","fill":
				default:if !godotPrepareColor.MatchString(tag){return nil};name="color"
				}
				stack=append(stack,name);if len(stack)>8{return nil}
			}
			i+=k+2
		default:return nil
		}
		start=i
	}
	// Native RichTextLabel permits simple styles to remain open until the
	// end of the message. Preserve these literal tags, not arbitrary layout.
	for _,tag:=range stack{if tag!="b"&&tag!="i"&&tag!="u"&&tag!="s"&&tag!="color"{return nil}}
	if !piece(s[start:]){return nil}
	return out
}

func godotPrepareField(key string)bool{
	switch strings.ToLower(strings.TrimSpace(key)){
	case "text","texts","dialogue","dialogues","dialog","dialogs","line","lines","message","messages","caption","captions","choice","choices","option","options","description","title","label","prompt","content","body","narration","subtitle","subtitles","tutorial","tooltip","hint","en","en_us","en-us","english","ja","ja_jp","ja-jp","japanese","source","english_text","text_en","english_description","description_en","japanese_text","text_ja","japanese_description","description_ja","bbcode","bbcode_text","tooltip_text","choice_text","option_text","button_text","answer_text","reply_text","display_text","menu_text","label_text","dialogue_text","quest_description","skill_description","answers","replies","buttons","choice_label","option_label":
		return true
	}
	return false
}
func godotPrepareTextName(name string)bool{
	name=strings.ToLower(name)
	for _,key:=range []string{"dialog","conversation","choice","option","localiz","localis","story","narrative","translat","text","script"}{
		if strings.Contains(name,key){return true}
	}
	return false
}
func godotPrepareJSON(value any,selected bool,depth int,add func(string)){
	if depth>32{return}
	switch v:=value.(type){
	case string:if selected{add(v)}
	case []any:for _,item:=range v{godotPrepareJSON(item,selected,depth+1,add)}
	case map[string]any:
		// Stable ordering; an object under a selected field still does not
		// authorize IDs, filenames, commands, player data or arbitrary keys.
		keys:=make([]string,0,len(v));for k:=range v{keys=append(keys,k)};sort.Strings(keys)
		for _,k:=range keys{godotPrepareJSON(v[k],godotPrepareField(k),depth+1,add)}
	}
}
// Imported DialogueResource is a data file, not GDScript. Admit only its
// declared text fields, including escaped and multiline string literals.
var godotDialogueText=regexp.MustCompile("(?m)^[ \\t]*&?\"(?:text|dialogue|caption|description|message)\"[ \\t]*:[ \\t]*(\"(?:[^\"\\\\]|\\\\.)*\")[ \\t]*,?[ \\t]*\\r?$")
func godotDialogueResource(text string)bool{
 first:=strings.SplitN(text,"\n",2)[0]
 return strings.HasPrefix(first,"[gd_resource ")&&strings.Contains(first,"script_class=\"DialogueResource\"")&&strings.Contains(text,"path=\"res://addons/dialogue_manager/dialogue_resource.gd\"")
}
// Only named English/Japanese narrative files, not player settings,
// saved games, arbitrary configuration keys or other language files.
var godotStoryINIField=regexp.MustCompile("(?mi)^[ \\t]*(?:text|dialogue|narration|caption|choice[0-9]*)[ \\t]*=[ \\t]*(\"(?:[^\"\\\\]|\\\\.)*\")[ \\t]*\\r?$")
func godotStoryININame(name string)bool{
 if !strings.EqualFold(path.Ext(name),".ini")||!godotPrepareTextName(name){return false}
 stem:=strings.TrimSuffix(path.Base(name),path.Ext(name))
 if strings.HasSuffix(stem,"EN")||strings.HasSuffix(stem,"JA"){return true}
 stem=strings.ToLower(stem)
 for _,suffix:=range []string{".en","_en","-en",".ja","_ja","-ja"}{if strings.HasSuffix(stem,suffix){return true}}
 return false
}
func godotPrepareExtract(name string,raw []byte,add func(string))bool{
 if len(raw)>=4&&string(raw[:4])=="RSRC"&&(strings.EqualFold(path.Ext(name),".scn")||strings.EqualFold(path.Ext(name),".res")||strings.EqualFold(path.Ext(name),".tres")){
  messages,ok:=godotReadBinaryDisplay(raw);if !ok{return false}
  for _,message:=range messages{add(message)}
  return len(messages)>0
 }
	// Native optimized localisation catalogues contain actual translated
	// message values, not readable source text or executable scripts.
	if strings.EqualFold(path.Ext(name),".translation")||strings.EqualFold(path.Ext(name),".xl"){
		messages,ok:=godotReadOptimizedTranslation(raw)
		if !ok{return false}
		for _,message:=range messages{add(message)}
		return true
	}
	if !utf8.Valid(raw)||strings.ContainsRune(string(raw),0){return false}
	text:=strings.TrimPrefix(string(raw),"\ufeff")
	switch strings.ToLower(path.Ext(name)){
	case ".json":
		var data any
		if json.Unmarshal([]byte(text),&data)!=nil{return false}
		godotPrepareJSON(data,godotPrepareTextName(name),0,add)
	case ".csv":
		r:=csv.NewReader(strings.NewReader(text));r.FieldsPerRecord=-1
		headers,e:=r.Read();if e!=nil{return false}
		var cols []int;for i,h:=range headers{if godotPrepareField(h){cols=append(cols,i)}}
		if len(cols)==0{return false}
		for{
			row,e:=r.Read();if e==io.EOF{break};if e!=nil{return false}
			for _,i:=range cols{if i<len(row){add(row[i])}}
		}
	case ".ini":
		if !godotStoryININame(name){return false}
		for _,m:=range godotStoryINIField.FindAllStringSubmatch(text,-1){
			var value string
			literal:=strings.ReplaceAll(strings.ReplaceAll(m[1],"\r\n","\n"),"\n","\\n")
			if json.Unmarshal([]byte(literal),&value)==nil{add(value)}
		}
	case ".txt":
		if !godotPrepareTextName(name){return false}
		if godotQuotedVNCandidate(text) {
			values, _, ok := godotQuotedVN(text)
			if !ok { return false }
			for _, value := range values { add(value) }
			return len(values) > 0
		}
		for _,line:=range strings.Split(strings.ReplaceAll(text,"\r\n","\n"),"\n"){add(line)}
	case ".tscn",".tres":
		if godotDialogueResource(text){
		 for _,m:=range godotDialogueText.FindAllStringSubmatch(text,-1){
		  var value string;literal:=strings.ReplaceAll(strings.ReplaceAll(m[1],"\r\n","\n"),"\n","\\n");if json.Unmarshal([]byte(literal),&value)==nil{add(value)}
		 }
		}
		for _,m:=range godotPrepareProperty.FindAllStringSubmatch(text,-1){
			var s string;if json.Unmarshal([]byte(m[1]),&s)==nil{add(s)}
		}
	default:return false
	}
	return true
}
func godotPrepareScan(d godotDetection,target string)(godotPreparePlan,error){
	result:=godotPreparePlan{Schema:godotPrepareSchema,Target:target,Sources:[]string{}}
	seen:=map[string]bool{}
	var readBytes uint64
	textBytes:=0
	visit:=func(f *os.File,name string,off,size uint64,checksum [16]byte)error{
		// Keep historical local:// resources distinct from project paths.
		if strings.HasPrefix(name,"local://"){result.Ignored++;return nil}
		ext:=strings.ToLower(path.Ext(name))
		if ext!=".json"&&ext!=".csv"&&ext!=".tscn"&&ext!=".tres"&&ext!=".scn"&&ext!=".res"&&ext!=".translation"&&ext!=".xl"&&!(ext==".txt"&&godotPrepareTextName(name))&&!godotStoryININame(name){
			result.Ignored++;return nil
		}
		if size==0||size>godotPrepareFileLimit||readBytes+size>godotPrepareBytesLimit||len(result.Sources)>=godotPrepareLimit||textBytes>=godotPrepareTextLimit{
			result.Ignored++;result.Limited=true;return nil
		}
		raw:=make([]byte,int(size))
		if _,e:=f.ReadAt(raw,int64(off));e!=nil||md5.Sum(raw)!=checksum{return godotErr("PREPARACION_RECURSO_INTEGRO_NO_VERIFICADO")}
		readBytes+=size
		// Accumulate only if the complete resource parses successfully.
		local:=[]string{}
		ok:=godotPrepareExtract(name,raw,func(s string){
			if len(local)>=godotPrepareLimit{return}
			for _,part:=range godotPrepareParts(s){if len(local)<godotPrepareLimit{local=append(local,part)}}
		})
		if !ok{result.Ignored++;return nil}
		result.Resources++
		if len(local)>=godotPrepareLimit{result.Limited=true}
		for _,s:=range local{
			if seen[s]{continue}
			if len(result.Sources)>=godotPrepareLimit||textBytes+len(s)+16>godotPrepareTextLimit{result.Limited=true;continue}
			seen[s]=true;textBytes+=len(s)+16;result.Sources=append(result.Sources,s)
		}
		return nil
	}
	if e:=godotPackInventoryVisit(d.PackPath,d.PackOffset,true,visit);e!=nil{return result,e}
	for _,extra:=range d.Extras{if e:=godotPackInventoryVisit(extra,0,false,visit);e!=nil{return result,e}}
	return result,nil
}

func godotPrepareProfile(d godotDetection)bool{
	return d.ExportReady&&godotAdmittedPack(d)&&(d.Kind=="external-pck"||d.Kind=="embedded-pck")
}
func godotPrepareAvailable(d godotDetection)bool{
	if !godotPrepareProfile(d)||!godotAbsent(filepath.Join(d.Root,".ia-godot-install.lock")){return false}
	side:=filepath.Join(d.Root,godotSide)
	m,e:=godotOwnerAt(side)
	if e!=nil||m.Bridge!=hash(godotBridgeFor(d))||!godotTargetNamesMatch(m.Target,d)||godotIdle(side)!=nil{return false}
	return godotPrepareActivation(d,m)==nil
}
func godotPrepareActivation(d godotDetection,m godotOwner)error{
	root:=d.Root
	bridge:=godotBridgeFor(d)
	if len(bridge)==0||m.Bridge!=hash(bridge)||m.Override!=hash([]byte(godotOverrideFor(bridge))){return godotErr("PREPARACION_ADAPTADOR_NO_VERIFICADO")}
	for name,want:=range map[string]string{"override.cfg":m.Override,filepath.Join(godotHook,"bridge.gd"):m.Bridge}{
		raw,e:=godotRead(filepath.Join(root,name),256<<10)
		if e!=nil||hash(raw)!=want{return godotErr("PREPARACION_ACTIVACION_NO_VERIFICADA")}
	}
	return nil
}
// Preserve internal codes; diagnose OS errors without disclosing paths.
func godotIOPhase(phase string,e error)error{
	if e==nil{return nil}
	if strings.HasPrefix(e.Error(),"IA_"){return e}
	var errno syscall.Errno
	if errors.As(e,&errno){return godotErr(fmt.Sprintf("%s_OS_%d",phase,uint64(errno)))}
	return godotErr(phase+"_FALLO")
}
func godotPrepare(selected string,p *packageReader,progress func(string))(string,error){
	if runtime.GOOS!="windows"{return "",godotErr("PREPARACION_REQUIERE_WINDOWS")}
	if progress==nil{progress=func(string){}}
	d,e:=detectGodot(selected);if e!=nil{return "",e}
	if !godotPrepareProfile(d){return "",godotErr("PREPARACION_PERFIL_NO_HABILITADO")}
	release,e:=godotLock(d.Root);if e!=nil{return "",e};defer release()
	d,e=detectGodot(selected);if e!=nil||!godotPrepareProfile(d){return "",godotErr("PREPARACION_JUEGO_NO_VERIFICADO")}
	side:=filepath.Join(d.Root,godotSide)
	m,e:=godotOwnerAt(side);if e!=nil{return "",e}
	if e=godotIdle(side);e!=nil{return "",e}
	if e=godotPrepareActivation(d,m);e!=nil{return "",e}
	target,e:=godotTargetFor(d);if e!=nil||target==nil||!godotSameTarget(m.Target,target){return "",godotErr("JUEGO_ORIGINAL_DISTINTO")}
	want,e:=godotPayload(p);if e!=nil{return "",e}
	if e=godotVerifyEngine(side,m,want);e!=nil{return "",e}
	progress("Escaneando recursos de texto verificables...")
	plan,e:=godotPrepareScan(d,target.PackSHA);if e!=nil{return "",e}
	after,e:=godotTargetFor(d);if e!=nil||!godotSameTarget(target,after){return "",godotErr("JUEGO_ORIGINAL_DISTINTO")}
	if len(plan.Sources)==0{
		return fmt.Sprintf("IA_GODOT_PREPARACION_SIN_TEXTOS | recursos legibles=%d | omitidos=%d | traduccion durante el juego",plan.Resources,plan.Ignored),nil
	}
	var random [16]byte
	if _,e=rand.Read(random[:]);e!=nil{return "",godotErr("PREPARACION_NONCE")}
	nonce:=hex.EncodeToString(random[:])
	planPath:=filepath.Join(side,"prepare-"+nonce+".json")
	resultPath:=filepath.Join(side,"prepare-result-"+nonce+".json")
	progressPath:=filepath.Join(side,"prepare-progress-"+nonce+".json")
	diagnostic:=filepath.Join(side,"prepare-diagnostic-"+nonce+".json")
	for _,f:=range []string{planPath,resultPath,progressPath,diagnostic}{if !godotAbsent(f){return "",godotErr("PREPARACION_ARCHIVO_EXISTENTE")}}
	raw,e:=json.Marshal(plan);if e!=nil||len(raw)>godotPreparePlanLimit{return "",godotErr("PREPARACION_PLAN_INVALIDO")}
	if e=createNew(planPath,raw);e!=nil{return "",godotIOPhase("PREPARACION_PLAN",e)}
	defer func(){for _,f:=range []string{planPath,resultPath,progressPath,diagnostic}{if godotFile(f){_ =os.Remove(f)}}}()
	exe:=filepath.Join(side,"engine","IATraductora.exe")
	cmd:=exec.Command(exe,"--godot-root",d.Root,"--godot-prepare",nonce,"--diagnostic-file",diagnostic)
	cmd.Dir=d.Root
	progress(fmt.Sprintf("Preparando OPUS: 0/%d textos. No abras el juego.",len(plan.Sources)))
	if e=cmd.Start();e!=nil{return "",godotIOPhase("PREPARACION_MOTOR",e)}
	done:=make(chan error,1)
	go func(){done<-cmd.Wait()}()
	ticker:=time.NewTicker(time.Second);defer ticker.Stop()
	waiting:=true
	for waiting{
		select{
		case e=<-done:waiting=false
		case <-ticker.C:
			var status struct{Done int;Total int}
			if b,err:=godotRead(progressPath,4096);err==nil&&json.Unmarshal(b,&status)==nil&&status.Total==len(plan.Sources)&&status.Done>=0&&status.Done<=status.Total{
				progress(fmt.Sprintf("Preparando OPUS: %d/%d textos. No abras el juego.",status.Done,status.Total))
			}
		}
	}
	if e!=nil{
		var status struct{Code string}
		if b,err:=godotRead(diagnostic,4096);err==nil&&json.Unmarshal(b,&status)==nil&&godotPrepareCode.MatchString(status.Code){return "",errors.New(status.Code)}
		return "",godotIOPhase("PREPARACION_MOTOR",e)
	}
	if e=godotIdle(side);e!=nil{return "",e}
	var report godotPrepareReport
	raw,e=godotRead(resultPath,4096)
	if e!=nil||json.Unmarshal(raw,&report)!=nil||report.Schema!="ia-godot-prepare-result-v1"||
		report.Candidates!=len(plan.Sources)||report.Accepted<0||report.Hits<0||report.Rejected<0||
		report.Accepted+report.Hits+report.Rejected!=report.Candidates||report.Resources!=plan.Resources||report.Ignored!=plan.Ignored||report.Limited!=plan.Limited{
		return "",godotErr("PREPARACION_RESULTADO_NO_VERIFICADO")
	}
	return fmt.Sprintf("IA_GODOT_PREPARACION_LISTA | candidatos=%d | nuevas=%d | memoria=%d | rechazadas=%d | recursos=%d | omitidos=%d | limite=%t",report.Candidates,report.Accepted,report.Hits,report.Rejected,report.Resources,report.Ignored,report.Limited),nil
}

const godotAutoPlanName = "auto-prepare-v5.json"

// Optional local plan. No worker or game is launched during installation.
// Reuse the read-only inventory and verify the same original again before
// publishing the plan. Unsupported/unreadable resources remain live-only.
func godotStageAutoPlan(d godotDetection,target *godotTarget,side string)error{
 if !godotPrepareProfile(d)||target==nil||target.PackSHA==""{return nil}
 destination:=filepath.Join(side,godotAutoPlanName)
 if !godotAbsent(destination){return nil}
 plan,e:=godotPrepareScan(d,target.PackSHA)
 if e!=nil||len(plan.Sources)==0{return nil}
 after,e:=godotTargetFor(d);if e!=nil||!godotSameTarget(target,after){return godotErr("JUEGO_ORIGINAL_DISTINTO")}
 raw,e:=json.Marshal(plan);if e!=nil||len(raw)>godotPreparePlanLimit{return nil}
 return godotIOPhase("PREPARACION_AUTOMATICA_PLAN",createNew(destination,raw))
}
