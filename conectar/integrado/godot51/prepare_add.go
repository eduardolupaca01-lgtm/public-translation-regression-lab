func godotSpeakerMarker(s string,pos,end int,tag string) bool {
 if len(tag)<2||len(tag)>24||strings.HasPrefix(tag," ")||strings.HasSuffix(tag," ")||end+1>=len(s)||!strings.ContainsRune(" \r\n",rune(s[end+1])){return false}
 start:=strings.LastIndexByte(s[:pos],'\n')+1
 if strings.TrimSpace(s[start:pos])!=""{return false}
 for _,c:=range tag{if !strings.ContainsRune("ABCDEFGHIJKLMNOPQRSTUVWXYZ ",c){return false}}
 return true
}
