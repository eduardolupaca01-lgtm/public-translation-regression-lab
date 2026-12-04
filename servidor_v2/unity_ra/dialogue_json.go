package unityra

import (
 "errors"
 "strconv"
 "strings"
)
// Recognize a dialogue graph by structure, not a game title. Only passage and
// answer content are extracted; IDs, variables, paths and player inputs never are.
func readDialogueGraph(s string,add func(string,string,string,string)error)(bool,error){
 if !strings.HasPrefix(strings.TrimSpace(s),"{"){return false,nil}
 value,e:=decodeTypedJSON(s);if e!=nil{return true,e}
 root,ok:=value.(map[string]any);if !ok{return false,nil}
 parts,ok:=root["parts"].([]any);if !ok{return false,nil}
 if _,ok:=root["name"].(string);!ok{return false,nil}
 if len(parts)>maxTextUnits{return true,errors.New("DIALOGUE_GRAPH_LIMIT")}
 type row struct{context,text string};rows:=[]row{}
 for i,x:=range parts{
  part,ok:=x.(map[string]any);if !ok{return true,errors.New("DIALOGUE_GRAPH_PART")}
  if _,exists:=part["id"];!exists{return true,errors.New("DIALOGUE_GRAPH_ID")}
  if _,exists:=part["type"];!exists{return true,errors.New("DIALOGUE_GRAPH_TYPE")}
  if p,ok:=part["passage"].(map[string]any);ok{
   if text,ok:=p["content"].(string);ok&&naturalDialogue(text){rows=append(rows,row{"graph/parts/"+strconv.Itoa(i)+"/passage/content",text})}
  }
  if fork,ok:=part["answersFork"].(map[string]any);ok{
   if answers,ok:=fork["answers"].([]any);ok{
    for j,a:=range answers{
     answer,ok:=a.(map[string]any);if !ok{return true,errors.New("DIALOGUE_GRAPH_ANSWER")}
     if text,ok:=answer["content"].(string);ok&&naturalDialogue(text){rows=append(rows,row{"graph/parts/"+strconv.Itoa(i)+"/answers/"+strconv.Itoa(j),text})}
    }
   }
  }
 }
 if len(rows)>maxTextUnits{return true,errors.New("DIALOGUE_GRAPH_LIMIT")}
 texts:=make([]string,len(rows));for i,r:=range rows{texts[i]=r.text}
 dominant:=corpusLocale(texts)
 for _,r:=range rows{if e:=add(r.context,sourceForRow(r.text,dominant),r.text,"");e!=nil{return true,e}}
 return true,nil
}
func graphCandidates(resource string,b []byte)([]Unit,bool,error){
 s,e:=decodeResourceText(b);if e!=nil{return nil,false,e}
 units:=[]Unit{};h:=sha(b)
 handled,e:=readDialogueGraph(s,func(ctx,locale,value,es string)error{
  if len(units)>=maxTextUnits{return errors.New("DIALOGUE_GRAPH_LIMIT")}
  units=append(units,Unit{Resource:resource,Context:ctx,Locale:locale,Text:value,SHA256:h});return nil
 })
 return units,handled,e
}
