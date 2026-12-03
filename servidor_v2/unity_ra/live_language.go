package unityra

import (
 "fmt"
 "os"
 "path/filepath"
 "regexp"
 "sort"
 "strings"
 "unicode"
 "errors"
)

var raLanguageMarkup=regexp.MustCompile(`<[^<>\r\n]*>|\{[^{}\r\n]*\}|\[[^\[\]\r\n]*\]`)
var raEnglishWords=regexp.MustCompile(`(?i)\b(the|you|your|you're|we|we're|they|their|this|that|these|those|with|without|please|thank|thanks|would|could|should|don't|doesn't|can't|isn't|it's|what|where|when|which|have|has|are)\b`)
var raEnglishMenus=map[string]bool{}
func init(){for _,s:=range strings.Split("start|continue|new game|load|load game|save|save game|settings|options|exit|quit|quit game|back|cancel|confirm|apply|yes|no|help|credits|close|resume|paused|skip|retry|inventory|quests|map|language|controls|audio|video|welcome|hello","|"){raEnglishMenus[s]=true}}
func preparationLocale(u Unit)string{
 if u.Locale=="en"||u.Locale=="ja"{return u.Locale}
 if u.Locale!=""&&u.Locale!="und"{return ""}
 clean:=raLanguageMarkup.ReplaceAllString(u.Text," ")
 kana,han,latin:=false,false,false
 for _,r:=range clean{if unicode.In(r,unicode.Hiragana,unicode.Katakana){kana=true};if unicode.In(r,unicode.Han){han=true};if unicode.In(r,unicode.Latin){latin=true}}
 if kana{return "ja"};if han||!latin{return ""}
 label:=strings.Trim(strings.ToLower(strings.Join(strings.Fields(clean)," "))," .!:?")
 if raEnglishMenus[label]||raEnglishWords.MatchString(clean){return "en"}
 return ""
}
func preparationOmissions(p PreparationPlan)string{
 if len(p.OmittedReasons)==0{return ""}
 keys:=make([]string,0,len(p.OmittedReasons));for k:=range p.OmittedReasons{keys=append(keys,k)};sort.Strings(keys)
 var lines []string
 for _,k:=range keys{switch k{case "language","text_or_identity","duplicate","budget":default:return "\r\n[UNITY_RA_OMISSION_COUNTS_INVALID]"};if p.OmittedReasons[k]<0{return "\r\n[UNITY_RA_OMISSION_COUNTS_INVALID]"};lines=append(lines,fmt.Sprintf("%s: %d",k,p.OmittedReasons[k]))}
 return "\r\n[UNITY_RA_PREPARATION_OMISSIONS] "+strings.Join(lines," | ")
}
func guardLegacyStage(root string)error{
 entries,e:=os.ReadDir(root);if e!=nil{return errors.New("GAME_ROOT_UNREADABLE")}
 for _,entry:=range entries{
  if strings.EqualFold(entry.Name(),"UnityRA"){return errors.New("LEGACY_INSTALLATION_USE_PREVIOUS_EXE_OR_CLEAN_COPY")}
  if strings.EqualFold(entry.Name(),deploymentDir)&&entry.Name()!=deploymentDir{return errors.New("STAGE_UNSAFE")}
 }
 return nil
}
func ExpectedDataDirectory(exe string)string{return filepath.Join(filepath.Dir(exe),deploymentDir)}
