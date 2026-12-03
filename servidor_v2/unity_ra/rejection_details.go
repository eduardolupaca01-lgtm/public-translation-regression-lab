package unityra

import ("fmt"; "sort"; "strings")

// A fixed vocabulary, no raw game text, errors, paths or credentials.
func rejectionDetails(counts map[string]int) string {
 if len(counts)==0{return ""}
 allowed:=map[string]bool{"source_structure":true,"output_structure":true,"quality":true,"controls":true,"incomplete":true,"model":true}
 keys:=make([]string,0,len(counts))
 for key,value:=range counts {
  if !allowed[key]||value<0||int64(value)>2147483647{return "\r\n[UNITY_RA_REJECTION_COUNTS_INVALID]"}
  keys=append(keys,key)
 }
 sort.Strings(keys);parts:=make([]string,0,len(keys))
 for _,key:=range keys{parts=append(parts,fmt.Sprintf("%s: %d",key,counts[key]))}
 return "\r\n[UNITY_RA_REJECTION_DETAILS] "+strings.Join(parts," | ")
}
