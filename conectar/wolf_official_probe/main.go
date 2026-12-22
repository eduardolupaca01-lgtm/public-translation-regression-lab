package main

import (
    "archive/zip"
    "bufio"
    "context"
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "encoding/xml"
    "errors"
    "flag"
    "fmt"
    "io"
    "os"
    "os/exec"
    "path/filepath"
    "regexp"
    "runtime"
    "sort"
    "strconv"
    "strings"
    "time"
)

const (
    version = "wolf-official-probe-v1"
    maxFile = 32 << 20
    maxStage = 256 << 20
    maxWorkbook = 32 << 20
    maxXML = 96 << 20
)
type FileRecord struct {
    Path string `json:"path"`
    Bytes int64 `json:"bytes"`
    SHA256 string `json:"sha256"`
}
type WorkbookReport struct {
    Rows int `json:"rows"`
    NonemptySource int `json:"nonempty_source"`
    DatabaseLikeRows int `json:"database_like_rows"`
    CodeShapes map[string]int `json:"code_shapes"`
    FormulaRows int `json:"formula_rows"`
    DuplicateCodes int `json:"duplicate_codes"`
    SHA256 string `json:"sha256"`
    Bytes int64 `json:"bytes"`
    ValidHeader bool `json:"valid_header"`
}
type Report struct {
    Schema string `json:"schema"`
    State string `json:"state"`
    GameExe string `json:"game_exe,omitempty"`
    GameSHA string `json:"game_sha256,omitempty"`
    ToolSHA string `json:"tool_sha256,omitempty"`
    PrivateCopy bool `json:"private_copy"`
    CopiedFiles int `json:"copied_files"`
    CopiedBytes int64 `json:"copied_bytes"`
    Core []FileRecord `json:"core_resources,omitempty"`
    SourceUnchanged bool `json:"source_unchanged"`
    ExitCode *int `json:"official_exit_code,omitempty"`
    DurationMS int64 `json:"duration_ms"`
    Workbook *WorkbookReport `json:"workbook,omitempty"`
    Error string `json:"error,omitempty"`
    Cleanup bool `json:"stage_cleaned"`
    NativePresentationVerified bool `json:"native_presentation_verified"`
    MediaCopied bool `json:"media_copied"`
}
var safeRootFiles = map[string]bool{
    "game.exe":true, "gamepro.exe":true, "config.exe":true, "game.ini":true, "config.ini":true,
    "gurugurusmf4.dll":true,
}
var safeExtensions = map[string]bool{".dat":true,".project":true,".mps":true,".txt":true,".csv":true,".ini":true,".json":true}
var allowedDirs = []string{"BasicData","MapData","Text","Evtext","AddLanguage","SystemFile"}
var coreNames = map[string]bool{
    "commonevent.dat":true,"database.dat":true,"cdatabase.dat":true,"sysdatabase.dat":true,
    "database.project":true,"cdatabase.project":true,"sysdatabase.project":true,"game.dat":true,
}
func regular(p string) (os.FileInfo,error) {
    st,e:=os.Lstat(p); if e!=nil{return nil,e}
    if !st.Mode().IsRegular() || isReparse(st) {return nil,errors.New("NOT_REGULAR")}
    return st,nil
}
func plainDir(p string) error {
    st,e:=os.Lstat(p);if e!=nil{return e}
    if !st.IsDir() || st.Mode()&os.ModeSymlink!=0 || isReparse(st){return errors.New("UNSAFE_DIR")}
    return nil
}
func safePath(p string) error {
    abs,e:=filepath.Abs(p);if e!=nil{return e}
    for q:=filepath.Dir(abs);;q=filepath.Dir(q) {
        if e=plainDir(q);e!=nil{return e}
        if filepath.Dir(q)==q{break}
    }
    return nil
}
func sumFile(p string)(string,error) {
    if _,e:=regular(p);e!=nil{return "",e}
    f,e:=os.Open(p); if e!=nil{return "",e};defer f.Close()
    h:=sha256.New(); if _,e=io.Copy(h,f);e!=nil{return "",e}
    return hex.EncodeToString(h.Sum(nil)),nil
}
func chooseGame(input string)(string,string,bool,error) {
    p,e:=filepath.Abs(strings.Trim(strings.TrimSpace(input),"\""));if e!=nil{return "","",false,e}
    if st,e:=os.Stat(p);e==nil&&!st.IsDir(){p=filepath.Dir(p)}
    if e=plainDir(p);e!=nil{return "","",false,e}
    if e=safePath(filepath.Join(p,"dummy"));e!=nil{return "","",false,e}
    local:=filepath.Join(p,"IA Traductora",".local","WOLF","juego")
    private:=false
    if _,e:=os.Lstat(local);e==nil {
        if e=safePath(filepath.Join(local,"dummy"));e!=nil{return "","",false,e}
        p=local;private=true
    } else if strings.EqualFold(filepath.Base(p),"juego") && strings.EqualFold(filepath.Base(filepath.Dir(p)),"WOLF") {private=true}
    if e=plainDir(filepath.Join(p,"Data"));e!=nil{return "","",false,errors.New("GAME_DATA_MISSING")}
    for _,n:=range []string{"GamePro.exe","Game.exe"}{
        if _,e=regular(filepath.Join(p,n));e==nil{return p,n,private,nil}
    }
    return "","",false,errors.New("WOLF_EXE_MISSING")
}
func copyOne(root,dest,rel string,manifest *[]FileRecord,total *int64) error {
    src:=filepath.Join(root,rel)
    if e:=safePath(src);e!=nil{return e}
    st,e:=regular(src);if e!=nil{return e}
    if st.Size()>maxFile || st.Size()<0 || *total+st.Size()>maxStage || len(*manifest)>=2000 {return errors.New("STAGE_LIMIT")}
    dst:=filepath.Join(dest,rel)
    if e=os.MkdirAll(filepath.Dir(dst),0700);e!=nil{return e}
    in,e:=os.Open(src);if e!=nil{return e};defer in.Close()
    out,e:=os.OpenFile(dst,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return e}
    h:=sha256.New()
    n,ce:=io.Copy(io.MultiWriter(out,h),io.LimitReader(in,st.Size()+1))
    closeErr:=out.Close()
    if ce!=nil{return ce};if closeErr!=nil{return closeErr}
    if n!=st.Size(){return errors.New("SOURCE_CHANGED")}
    *total+=n
    *manifest=append(*manifest,FileRecord{filepath.ToSlash(rel),n,hex.EncodeToString(h.Sum(nil))})
    return nil
}
func stageGame(root,dest,exeName string)([]FileRecord,int64,error) {
    var m []FileRecord;var total int64
    entries,e:=os.ReadDir(root);if e!=nil{return nil,0,e}
    for _,ent:=range entries {
        if !safeRootFiles[strings.ToLower(ent.Name())]{continue}
        if e=copyOne(root,dest,ent.Name(),&m,&total);e!=nil{return m,total,e}
    }
    if _,e=regular(filepath.Join(dest,exeName));e!=nil{return m,total,errors.New("STAGE_EXE_MISSING")}
    for _,n:=range []string{"Game.data","Game.dat"} {
        rel:=filepath.Join("Data",n)
        if _,e=os.Lstat(filepath.Join(root,rel));e==nil{
            if e=copyOne(root,dest,rel,&m,&total);e!=nil{return m,total,e}
        }
    }
    for _,group:=range allowedDirs {
        rel:=filepath.Join("Data",group);src:=filepath.Join(root,rel)
        if _,e=os.Lstat(src);os.IsNotExist(e){continue}
        if e=plainDir(src);e!=nil{return m,total,e}
        e=filepath.WalkDir(src,func(p string,d os.DirEntry,err error)error{
            if err!=nil{return err}
            st,e:=d.Info();if e!=nil{return e}
            if st.Mode()&os.ModeSymlink!=0||isReparse(st){return errors.New("REPARSE_IN_DATA")}
            if d.IsDir(){return nil}
            if !safeExtensions[strings.ToLower(filepath.Ext(d.Name()))]{return nil}
            r,e:=filepath.Rel(root,p);if e!=nil{return e}
            return copyOne(root,dest,r,&m,&total)
        })
        if e!=nil{return m,total,e}
    }
    if _,e=regular(filepath.Join(dest,"Data","BasicData","Game.dat"));e!=nil{return m,total,errors.New("GAME_DAT_MISSING")}
    return m,total,nil
}
func unchanged(root string,m []FileRecord)bool{
    for _,f:=range m{got,e:=sumFile(filepath.Join(root,filepath.FromSlash(f.Path)));if e!=nil||got!=f.SHA256{return false}}
    return true
}
func toolArgs(stage string)[]string{return []string{"-mode","EXTRACT","-gamedata",stage,"-mes_lang","EN"}}
func runOfficial(tool,stage string)(code *int,timedout bool,err error){
    ctx,cancel:=context.WithTimeout(context.Background(),120*time.Second);defer cancel()
    c:=exec.CommandContext(ctx,tool,toolArgs(stage)...)
    c.Dir=filepath.Dir(tool)
    c.Stdout=io.Discard;c.Stderr=io.Discard
    quiet(c)
    err=c.Run()
    if c.ProcessState!=nil{v:=c.ProcessState.ExitCode();code=&v}
    return code,ctx.Err()==context.DeadlineExceeded,err
}
type SharedItem struct {Text []string `xml:"t"`; Runs []struct{Text string `xml:"t"`} `xml:"r"`}
func itemText(i SharedItem)string{if len(i.Runs)>0{var s strings.Builder;for _,r:=range i.Runs{s.WriteString(r.Text)};return s.String()};return strings.Join(i.Text,"")}
type Cell struct{ Ref string `xml:"r,attr"`; Type string `xml:"t,attr"`; Value string `xml:"v"`; Inline SharedItem `xml:"is"`; Formula *string `xml:"f"` }
type Row struct{ Cells []Cell `xml:"c"` }
func readXML(z *zip.File,limit int64) ([]byte,error) {
    if z.UncompressedSize64>uint64(limit){return nil,errors.New("WORKBOOK_XML_LIMIT")}
    r,e:=z.Open();if e!=nil{return nil,e};defer r.Close()
    b,e:=io.ReadAll(io.LimitReader(r,limit+1));if e!=nil{return nil,e}
    if int64(len(b))>limit||strings.Contains(strings.ToLower(string(b)),"<!doctype"){return nil,errors.New("WORKBOOK_XML_UNSAFE")}
    return b,nil
}
func colName(ref string)string{n:=0;for n<len(ref)&&ref[n]>='A'&&ref[n]<='Z'{n++};return ref[:n]}
func resolve(c Cell,ss []string)(string,error){
    if c.Type=="s"{i,e:=strconv.Atoi(c.Value);if e!=nil||i<0||i>=len(ss){return "",errors.New("WORKBOOK_SHARED_STRING")};return ss[i],nil}
    if c.Type=="inlineStr"{return itemText(c.Inline),nil};return c.Value,nil
}
var codeAllowed=regexp.MustCompile(`^[a-zA-Z0-9 _+./:()\-]{1,100}$`)
var digit=regexp.MustCompile(`[0-9]+`)
var databaseLike=regexp.MustCompile(`(?i)^(?:[UCS]?DB[UCS]?|DATA\s*BASE|DATABASE|USERDB|SYSTEMDB|COMMONDB|[UCS]-DB)(?:[^A-Z]|$)`)
var letters=regexp.MustCompile(`[A-Za-z]+`)
var allowedWords=map[string]bool{"DB":true,"UDB":true,"CDB":true,"SDB":true,"DBU":true,"DBC":true,"DBS":true,"DATABASE":true,"USERDB":true,"COMMONDB":true,"SYSTEMDB":true,"DATA":true,"BASE":true,"TYPE":true,"ROW":true,"FIELD":true,"COMMON":true,"MAP":true,"EV":true,"PAGE":true,"GAME":true,"TILE":true,"CSV":true,"TXT":true,"PICTURE":true,"USER":true,"SYSTEM":true,"VARIABLE":true,"CONSTANT":true,"U":true,"C":true,"S":true}
func shape(code string)string{
    if !codeAllowed.MatchString(code){return "other"}
    return letters.ReplaceAllStringFunc(digit.ReplaceAllString(code,"#"),func(word string)string{word=strings.ToUpper(word);if allowedWords[word]{return word};return "?"})
}
func inspectWorkbook(path string)(WorkbookReport,error){
    rep:=WorkbookReport{CodeShapes:map[string]int{}}
    st,e:=regular(path);if e!=nil{return rep,e}
    if st.Size()>maxWorkbook||st.Size()==0{return rep,errors.New("WORKBOOK_LIMIT")}
    rep.Bytes=st.Size();rep.SHA256,e=sumFile(path);if e!=nil{return rep,e}
    zr,e:=zip.OpenReader(path);if e!=nil{return rep,e};defer zr.Close()
    if len(zr.File)>256{return rep,errors.New("WORKBOOK_ENTRY_LIMIT")}
    files:=map[string]*zip.File{};var total uint64
    for _,f:=range zr.File{
        if files[f.Name]!=nil||strings.HasPrefix(strings.ToLower(f.Name),"xl/externallinks/")||strings.HasSuffix(strings.ToLower(f.Name),".bin"){return rep,errors.New("WORKBOOK_UNSAFE_ENTRY")}
        if f.UncompressedSize64>uint64(2*maxXML)-total{return rep,errors.New("WORKBOOK_EXPANDED_LIMIT")};files[f.Name]=f;total+=f.UncompressedSize64
    }
    var ss []string
    if f:=files["xl/sharedStrings.xml"];f!=nil{
        b,e:=readXML(f,maxXML);if e!=nil{return rep,e}
        var t struct{Items []SharedItem `xml:"si"`};if e=xml.Unmarshal(b,&t);e!=nil{return rep,e}
        for _,item:=range t.Items{ss=append(ss,itemText(item))}
        if len(ss)>500000{return rep,errors.New("WORKBOOK_STRINGS_LIMIT")}
    }
    var sheets []string
    for n:=range files{if strings.HasPrefix(n,"xl/worksheets/sheet")&&strings.HasSuffix(n,".xml"){sheets=append(sheets,n)}}
    sort.Strings(sheets)
    if len(sheets)!=1{return rep,errors.New("WORKBOOK_SHEET_COUNT")}
    b,e:=readXML(files[sheets[0]],maxXML);if e!=nil{return rep,e}
    var sheet struct{Rows []Row `xml:"sheetData>row"`}
    if e=xml.Unmarshal(b,&sheet);e!=nil{return rep,e}
    if len(sheet.Rows)==0||len(sheet.Rows)>100001{return rep,errors.New("WORKBOOK_ROW_LIMIT")}
    codeCol,sourceCol:="",""
    for _,c:=range sheet.Rows[0].Cells{
        val,e:=resolve(c,ss);if e!=nil{return rep,e}
        switch strings.ToLower(strings.TrimSpace(val)){case "code (no change)","code":codeCol=colName(c.Ref);case "original text (no change)","original text":sourceCol=colName(c.Ref)}
    }
    if codeCol==""||sourceCol==""||codeCol==sourceCol{return rep,errors.New("WORKBOOK_HEADER")}
    rep.ValidHeader=true
    codes:=map[string]bool{}
    for _,row:=range sheet.Rows[1:]{
        if len(row.Cells)>64{return rep,errors.New("WORKBOOK_COLUMN_LIMIT")}
        code,source:="","";formula:=false
        for _,c:=range row.Cells{
            if c.Formula!=nil{formula=true}
            k:=colName(c.Ref);if k!=codeCol&&k!=sourceCol{continue}
            val,e:=resolve(c,ss);if e!=nil{return rep,e}
            if k==codeCol{code=val}else{source=val}
        }
        if strings.TrimSpace(code)==""{continue}
        rep.Rows++
        if formula{rep.FormulaRows++}
        if codes[code]{rep.DuplicateCodes++};codes[code]=true
        if strings.TrimSpace(source)!=""{rep.NonemptySource++}
        rep.CodeShapes[shape(code)]++
        if databaseLike.MatchString(code)&&!formula&&strings.TrimSpace(source)!=""{rep.DatabaseLikeRows++}
    }
    return rep,nil
}
func validTool(path string)bool{
    n:=strings.ToLower(filepath.Base(path));return strings.HasSuffix(n,".exe")&&strings.Contains(n,"wolf")&&strings.Contains(n,"translation")&&strings.Contains(n,"support")
}
func prompt(r *bufio.Reader,msg string)string{
    fmt.Print(msg);s,_:=r.ReadString('\n');return strings.Trim(strings.TrimSpace(s),"\"")
}
func main(){
    game:=flag.String("game","","Carpeta del juego o GamePro.exe")
    tool:=flag.String("tool","","EXE oficial de WOLF Translation Support Tool")
    keep:=flag.Bool("keep",false,"Conservar copia de prueba privada local")
    flag.Parse()
    interactive:=*game==""||*tool==""
    reader:=bufio.NewReader(os.Stdin)
    if interactive{defer func(){fmt.Print("\nPulsa Enter para cerrar.");reader.ReadString('\n')}()}
    fmt.Println("IA Traductora | WOLF | Prueba del lector oficial")
    fmt.Println("Solo EXTRACT en copia temporal. No traduce, no abre el juego y no cambia recursos originales.")
    if runtime.GOOS!="windows"{fmt.Println("Esta prueba interactiva debe ejecutarse en Windows.");return}
    if *game==""{*game=prompt(reader,"Ruta de GamePro.exe o carpeta del juego: ")}
    if *tool==""{*tool=prompt(reader,"Ruta del EXE oficial (extraido del ZIP): ")}
    if *game==""||*tool==""{fmt.Println("Cancelado.");return}
    outdir,e:=os.MkdirTemp("","IA-WOLF-PROBE-");if e!=nil{fmt.Println("No se pudo crear carpeta temporal.");return}
    report:=Report{Schema:version,State:"starting",NativePresentationVerified:false}
    t:=time.Now()
    stage:=filepath.Join(outdir,"game")
    var m []FileRecord;var root string
    defer func(){
        if root!=""&&len(m)>0{report.SourceUnchanged=unchanged(root,m)}
        if !*keep{report.Cleanup=os.RemoveAll(stage)==nil}
        report.DurationMS=time.Since(t).Milliseconds()
        b,_:=json.MarshalIndent(report,"","  ")
        dest:=filepath.Join(outdir,"wolf-official-probe.json")
        if e:=os.WriteFile(dest,append(b,'\n'),0600);e!=nil{fmt.Println("No se pudo escribir el informe.");fmt.Println(string(b));return}
        fmt.Println("Resultado:",report.State)
        fmt.Println("Informe:",dest)
        if report.Error!=""{fmt.Println("Codigo:",report.Error)}
        if !*keep && !report.Cleanup{fmt.Println("No se pudo borrar por completo la copia temporal. Cierra la herramienta y revisa:",stage)}
        if *keep{fmt.Println("Copia de prueba conservada localmente:",stage)}
        fmt.Println("Comparte solo el informe JSON, no el juego ni su Excel.")
    }()
    var exeName string
    root,exeName,report.PrivateCopy,e=chooseGame(*game)
    if e!=nil{report.State="invalid_game";report.Error="GAME_LAYOUT";return}
    report.GameExe=exeName
    fullTool,e:=filepath.Abs(strings.Trim(strings.TrimSpace(*tool),"\""))
    if e!=nil||!validTool(fullTool){report.State="invalid_tool";report.Error="OFFICIAL_EXE_NAME";return}
    if e=safePath(fullTool);e!=nil{report.State="invalid_tool";report.Error="OFFICIAL_EXE_PATH";return}
    if report.ToolSHA,e=sumFile(fullTool);e!=nil{report.State="invalid_tool";report.Error="OFFICIAL_EXE_READ";return}
    if report.GameSHA,e=sumFile(filepath.Join(root,exeName));e!=nil{report.State="invalid_game";report.Error="GAME_EXE_READ";return}
    if e=os.Mkdir(stage,0700);e!=nil{report.State="stage_failed";report.Error="TEMP_DIR";return}
    m,report.CopiedBytes,e=stageGame(root,stage,exeName);report.CopiedFiles=len(m)
    for _,f:=range m{if coreNames[strings.ToLower(filepath.Base(f.Path))]{report.Core=append(report.Core,f)}}
    if e!=nil{report.State="stage_failed";report.Error="STAGE_COPY";return}
    fmt.Printf("Copia temporal: %d archivos, %.2f MB, sin imagenes ni audio.\n",len(m),float64(report.CopiedBytes)/1e6)
    fmt.Println("Ejecutando EXTRACT oficial. Limite de prueba: 120 segundos.")
    code,timed,runErr:=runOfficial(fullTool,stage);report.ExitCode=code
    p:=filepath.Join(stage,"WOLF_Translation_Support_Tool_Data","WOLF_Translation_Text.xlsx")
    if timed{report.State="official_timeout";report.Error="EXTRACT_TIMEOUT";return}
    if runErr!=nil{report.State="official_failed";report.Error="EXTRACT_EXIT";return}
    if e=safePath(p);e!=nil{report.State="no_workbook";report.Error="EXTRACT_NO_WORKBOOK";return}
    w,e:=inspectWorkbook(p);report.Workbook=&w
    if e!=nil{report.State="workbook_unverified";report.Error="XLSX_STRUCTURE";return}
    if w.NonemptySource==0{report.State="workbook_empty";return}
    if w.DatabaseLikeRows>0{report.State="database_rows_found"}else{report.State="workbook_rows_found_db_unknown"}
}
