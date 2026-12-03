package unityra

import (
 "encoding/csv"
 "encoding/json"
 "errors"
 "io"
 "regexp"
 "sort"
 "strconv"
 "strings"
 "unicode"
)

var scriptID = regexp.MustCompile(`^[A-Za-z0-9_.:-]{1,160}$`)
var metadataLine = regexp.MustCompile(`^\s*"[A-Za-z_][A-Za-z0-9_]*"\s*:`)
var codeOnly = regexp.MustCompile(`^[A-Za-z0-9_.-]+(?:[/\\_][A-Za-z0-9_.-]+)+$`)
var englishShort = regexp.MustCompile(`(?i)^(happy|sad|like|easy|nice|fine|great|good|bad|okay|perhaps|exactly|absolutely|seriously|really|ready|understood|listen|stop|go|wait|huh|hey)[.!?…]*$`)

// Do not feed commands, IDs or resource paths to a natural-language model.
// Values containing placeholders or rich-text tags are retained unchanged.
func naturalDialogue(s string) bool {
 v := strings.TrimSpace(s)
 if !usable(v) || strings.ContainsRune(v, '\t') || metadataLine.MatchString(v) { return false }
 if (strings.HasPrefix(v, "{") || strings.HasPrefix(v, "[")) && json.Valid([]byte(v)) { return false }
 if codeOnly.MatchString(v) { return false }
 low := strings.ToLower(v)
 for _, p := range []string{"assets/", "resources/", "dialogue/", "sprites/", "res://", "file://", "http://", "https://"} {
  if strings.HasPrefix(low, p) { return false }
 }
 return true
}
func corpusLocale(rows []string) string {
 en, ja := map[string]bool{}, map[string]bool{}
 for _, s := range rows {
  if !naturalDialogue(s) { continue }
  switch preparationLocale(Unit{Text: s}) { case "en": en[s] = true; case "ja": ja[s] = true }
 }
 if len(en) >= 3 && len(en) >= 4*len(ja) { return "en" }
 if len(ja) >= 3 && len(ja) >= 4*len(en) { return "ja" }
 return ""
}
func sourceForRow(s, dominant string) string {
 if l := preparationLocale(Unit{Text: s}); l != "" { return l }
 if dominant == "en" {
  latin, other := false, false
  for _, r := range raLanguageMarkup.ReplaceAllString(s, " ") {
   if unicode.In(r, unicode.Latin) { latin = true } else if unicode.IsLetter(r) { other = true }
  }
  if latin && !other { return "en" }
 }
 return "und"
}

// Detect typed text by content, not by a game's name or Unity version.
// Recognized metadata never falls through to line-by-line translation.
func readTypedDialogue(s string, add func(string, string, string, string) error) (bool, error) {
 v := strings.TrimSpace(s)
 if strings.HasPrefix(v, "{") || strings.HasPrefix(v, "[") {
  if json.Valid([]byte(v)) {
   value, e := decodeTypedJSON(v)
   if e != nil { return true, e }
   var walk func(any, string, int) error
   nodes := 0
   walk = func(x any, p string, depth int) error {
    nodes++
    if nodes > 100000 || depth > 48 { return errors.New("DIALOGUE_JSON_LIMIT") }
    switch n := x.(type) {
    case map[string]any:
     kind, _ := n["type"].(string)
     if kind == "" { kind, _ = n["command"].(string) }
     k := strings.ToUpper(kind)
     if k == "DIALOGUE" || k == "CHOICE" || k == "NARRATION" || k == "SAY" {
      if text, ok := n["text"].(string); ok && naturalDialogue(text) {
       lang, _ := n["locale"].(string)
       if lang != "en" && lang != "ja" { lang = sourceForRow(text, "") }
       if e := add(p+"/text", lang, text, ""); e != nil { return e }
      }
     }
     for _, key := range sortedDialogueKeys(n) {
      if e := walk(n[key], p+"/"+ptr(key), depth+1); e != nil { return e }
     }
    case []any:
     for i, item := range n {
      if e := walk(item, p+"/"+strconv.Itoa(i), depth+1); e != nil { return e }
     }
    }
    return nil
   }
   return true, walk(value, "json", 0)
  }
  if strings.HasPrefix(v, "{\"") || strings.HasPrefix(v, "[{\"") { return true, errors.New("DIALOGUE_JSON_INVALID") }
 }
 if !strings.ContainsRune(s, '\t') { return false, nil }
 r := csv.NewReader(strings.NewReader(s)); r.Comma = '\t'; r.FieldsPerRecord = -1; r.LazyQuotes = true
 type line struct { id, text string; number int }
 lines := []line{}; known := false
 for n := 1; ; n++ {
  if n > maxTextUnits+1 { return true, errors.New("DIALOGUE_TABLE_LIMIT") }
  row, e := r.Read()
  if e == io.EOF { break }
  if e != nil { return true, errors.New("DIALOGUE_TABLE_INVALID") }
  if len(row) < 2 { continue }
  command := strings.ToUpper(strings.TrimSpace(row[1]))
  if command != "DIALOGUE" && command != "CHOICE" && command != "NARRATION" && command != "SAY" { continue }
  known = true
  if len(row) < 4 { return true, errors.New("DIALOGUE_TABLE_COLUMNS") }
  id := strings.TrimSpace(row[0])
  if !scriptID.MatchString(id) { return true, errors.New("DIALOGUE_TABLE_IDENTITY") }
  if !naturalDialogue(row[3]) { continue }
  lines = append(lines, line{id, row[3], n})
 }
 if !known { return true, errors.New("DIALOGUE_TABLE_SCHEMA_UNSUPPORTED") }
 texts := make([]string, len(lines)); for i, l := range lines { texts[i] = l.text }
 dominant := corpusLocale(texts)
 for _, l := range lines {
  if e := add("script:"+l.id+"/row:"+strconv.Itoa(l.number)+"/text", sourceForRow(l.text, dominant), l.text, ""); e != nil { return true, e }
 }
 return true, nil
}
func sortedDialogueKeys(m map[string]any) []string {
 keys := make([]string, 0, len(m)); for k := range m { keys = append(keys, k) }; sort.Strings(keys); return keys
}

// Token parsing rejects duplicate keys before converting a typed object.
func decodeTypedJSON(s string) (any, error) {
 d := json.NewDecoder(strings.NewReader(s)); d.UseNumber(); nodes := 0
 var walk func(int) (any, error)
 walk = func(depth int) (any, error) {
  nodes++
  if nodes > 100000 || depth > 48 { return nil, errors.New("DIALOGUE_JSON_LIMIT") }
  token, e := d.Token(); if e != nil { return nil, errors.New("DIALOGUE_JSON_INVALID") }
  delim, ok := token.(json.Delim); if !ok { return token, nil }
  switch delim {
  case '{':
   obj := map[string]any{}
   for d.More() {
    key, e := d.Token(); if e != nil { return nil, errors.New("DIALOGUE_JSON_INVALID") }
    k, ok := key.(string); if !ok { return nil, errors.New("DIALOGUE_JSON_INVALID") }
    if _, exists := obj[k]; exists { return nil, errors.New("DIALOGUE_JSON_DUPLICATE_KEY") }
    v, e := walk(depth+1); if e != nil { return nil, e }; obj[k] = v
   }
   end, e := d.Token(); if e != nil || end != json.Delim('}') { return nil, errors.New("DIALOGUE_JSON_INVALID") }; return obj, nil
  case '[':
   arr := []any{}
   for d.More() { v, e := walk(depth+1); if e != nil { return nil, e }; arr = append(arr, v) }
   end, e := d.Token(); if e != nil || end != json.Delim(']') { return nil, errors.New("DIALOGUE_JSON_INVALID") }; return arr, nil
  default: return nil, errors.New("DIALOGUE_JSON_INVALID")
  }
 }
 value, e := walk(0); if e != nil { return nil, e }
 if _, e = d.Token(); e != io.EOF { return nil, errors.New("DIALOGUE_JSON_TRAILING") }
 return value, nil
}
