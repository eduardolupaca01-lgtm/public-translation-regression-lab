package main

// SoftPAL game-local installer. It never alters the packed data.pac or save
// files. The paired English overlay is the verified starting point. OPUS
// prepares a Spanish table before either game file is replaced.
import (
    "encoding/base64"
    "encoding/binary"
    "encoding/json"
    "errors"
    "io/fs"
    "os"
    "path/filepath"
    "sort"
    "strconv"
    "strings"
)

const (
    softpalReceiptName=".ia-softpal-install-v1"
    softpalLauncherName="SoftPAL IA.exe"
    softpalSideRelative="IA Traductora/.local/SoftPAL"
)
var softpalNotInstalled=errors.New("IA_SOFTPAL_NO_INSTALADO")
type softpalReceipt struct {
    Schema string `json:"schema"`
    State string `json:"state"`
    PatchPolicy string `json:"patch_policy,omitempty"`
    GameEXE string `json:"game_exe"`
    GameSHA string `json:"game_sha256"`
    OriginalScript string `json:"original_script_sha256"`
    OriginalText string `json:"original_text_sha256"`
    NewScript string `json:"new_script_sha256"`
    NewText string `json:"new_text_sha256"`
    PreviousScript string `json:"previous_script_sha256,omitempty"`
    PreviousText string `json:"previous_text_sha256,omitempty"`
    LauncherSHA string `json:"launcher_sha256"`
    EngineFiles map[string]string `json:"engine_files"`
    Translated int `json:"translated"`
    Skipped int `json:"skipped"`
}
type softpalBatchInput struct{
    Schema string `json:"schema"`
    TextSHA string `json:"text_sha256"`
    ScriptSHA string `json:"script_sha256"`
    Entries []struct{
        Index int `json:"index"`
        Raw string `json:"raw_b64"`
    } `json:"entries"`
}
type softpalBatchOutput struct{
    Schema string `json:"schema"`
    RequestSHA string `json:"request_sha256"`
    TextSHA string `json:"text_sha256"`
    ScriptSHA string `json:"script_sha256"`
    Translations []struct{
        Index int `json:"index"`
        Text string `json:"translated"`
    } `json:"translations"`
    Translated int `json:"translated"`
    Skipped int `json:"skipped"`
}
func softpalPath(root,relative string)(string,error){
    return visualNovelResolveUnderRoot(root,relative)
}
func softpalDataFiles(root string)(string,string){
    return filepath.Join(root,"data","script.src"),filepath.Join(root,"data","TEXT.DAT")
}
func softpalReceiptPath(root string)string{return filepath.Join(root,softpalReceiptName)}
func softpalReadReceipt(root string)(softpalReceipt,error){
    var rc softpalReceipt
    raw,e:=visualNovelRegularNoLink(softpalReceiptPath(root),64<<10)
    if e!=nil{return rc,softpalNotInstalled}
    if json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-softpal-install-v1"||
        (rc.State!="ready"&&rc.State!="prepared"&&rc.State!="installed"&&rc.State!="restoring")||
        rc.GameEXE==""||filepath.Base(rc.GameEXE)!=rc.GameEXE||
        len(rc.OriginalScript)!=64||len(rc.OriginalText)!=64||
        len(rc.NewScript)!=64||len(rc.NewText)!=64||
        len(rc.GameSHA)!=64||len(rc.LauncherSHA)!=64||
        (rc.Translated<0||(rc.State=="ready"&&rc.Translated!=0)||(rc.State=="installed"&&rc.Translated<1))||len(rc.EngineFiles)!=len(bgiModelAssets){
        return softpalReceipt{},errors.New("IA_SOFTPAL_RECIBO_INVALIDO")
    }
    return rc,nil
}
func softpalWriteReceipt(root string,rc softpalReceipt,replace bool)error{
    raw,e:=json.Marshal(rc)
    if e!=nil{return e}
    path:=softpalReceiptPath(root)
    if !replace{return bgiWriteExclusive(path,raw,0600)}
    current,e:=visualNovelRegularNoLink(path,64<<10)
    if e!=nil||len(current)==0{return errors.New("IA_SOFTPAL_RECIBO_AJENO")}
    tmp:=path+".stage"
    if e:=bgiWriteExclusive(tmp,raw,0600);e!=nil{return e}
    if e:=os.Rename(tmp,path);e!=nil{_ =os.Remove(tmp);return e}
    return nil
}
func softpalReadSource(root string)([]byte,[]byte,[]byte,error){
    pac,e:=softpalReadRegular(filepath.Join(root,"data.pac"),softpalMaxDataPAC)
    if e!=nil{return nil,nil,nil,softpalBadArchive}
    packed,e:=softpalPACFiles(pac)
    if e!=nil{return nil,nil,nil,e}
    original:=packed["SCRIPT.SRC"]
    if len(original)<32||string(original[:4])!="Sv20"{return nil,nil,nil,softpalBadSource}
    pathScript,pathText:=softpalDataFiles(root)
    script,e:=softpalReadRegular(pathScript,softpalMaxScript)
    if e!=nil{return nil,nil,nil,e}
    table,e:=softpalReadRegular(pathText,softpalMaxText)
    if e!=nil{return nil,nil,nil,e}
    return original,script,table,nil
}
func softpalBuildRequest(plan softpalRelocation,script,table []byte)([]byte,error){
    req:=softpalBatchInput{Schema:"ia-softpal-prepare-v1",
        TextSHA:softpalHash(table),ScriptSHA:softpalHash(script)}
    req.Entries=make([]struct{
        Index int `json:"index"`
        Raw string `json:"raw_b64"`
    },len(plan.Entries))
    for i,entry:=range plan.Entries{
        req.Entries[i].Index=i
        req.Entries[i].Raw=base64.StdEncoding.EncodeToString(entry.Source)
    }
    output,e:=json.Marshal(req)
    if e!=nil||len(output)>4<<20{
        return nil,errors.New("IA_SOFTPAL_PETICION_EXCESIVA")
    }
    return output,nil
}
func softpalReadResults(path string,request,script,table []byte,count int)(map[int]string,int,int,error){
    raw,e:=visualNovelRegularNoLink(path,4<<20)
    if e!=nil{return nil,0,0,errors.New("IA_SOFTPAL_RESULTADO_INACCESIBLE")}
    var got softpalBatchOutput
    if json.Unmarshal(raw,&got)!=nil||got.Schema!="ia-softpal-results-v1"||
        got.RequestSHA!=softpalHash(request)||got.TextSHA!=softpalHash(table)||
        got.ScriptSHA!=softpalHash(script)||got.Translated!=len(got.Translations)||
        got.Translated<1||got.Skipped<0||got.Translated+got.Skipped!=count{
        return nil,0,0,errors.New("IA_SOFTPAL_RESULTADO_INVALIDO")
    }
    translations:=make(map[int]string,len(got.Translations))
    for _,entry:=range got.Translations{
        if entry.Index<0||entry.Index>=count||len(entry.Text)>1024||entry.Text==""{
            return nil,0,0,errors.New("IA_SOFTPAL_RESULTADO_INVALIDO")
        }
        if _,exists:=translations[entry.Index];exists{return nil,0,0,errors.New("IA_SOFTPAL_RESULTADO_DUPLICADO")}
        translations[entry.Index]=entry.Text
    }
    return translations,got.Translated,got.Skipped,nil
}
func softpalModelAssetPaths(root string)map[string]string {
    ret:=make(map[string]string,len(bgiModelAssets))
    for _,name:=range bgiModelAssets {
        ret[name]=filepath.Join(root,filepath.FromSlash(softpalSideRelative+"/engine/"+name))
    }
    return ret
}
func softpalX64PE(raw []byte)bool{
    if len(raw)<128||string(raw[:2])!="MZ"{return false}
    offset:=int(binary.LittleEndian.Uint32(raw[60:64]))
    return offset>=64&&offset+26<=len(raw)&&
        raw[offset]=='P'&&raw[offset+1]=='E'&&
        raw[offset+2]==0&&raw[offset+3]==0&&
        binary.LittleEndian.Uint16(raw[offset+4:offset+6])==0x8664&&
        binary.LittleEndian.Uint16(raw[offset+24:offset+26])==0x20b
}
func softpalReadWorkerAssets(pkg *packageReader)(map[string][]byte,[]byte,error){
    assets:=make(map[string][]byte,len(bgiModelAssets))
    for _,name:=range bgiModelAssets{
        limit:=int64(512<<20)
        if name=="IATraductora.exe"{limit=256<<20}
        raw,e:=bgiReadPackageAsset(pkg,name,limit)
        if e!=nil{return nil,nil,e}
        if name=="IATraductora.exe"&&(len(raw)<1024||string(raw[:2])!="MZ"){
            return nil,nil,errors.New("IA_SOFTPAL_WORKER_INVALIDO")
        }
        assets[name]=raw
    }
    launcher,e:=bgiReadPackageAsset(pkg,"softpal/SoftPAL IA.exe",32<<20)
    if e!=nil||!softpalX64PE(launcher){
        return nil,nil,errors.New("IA_SOFTPAL_LANZADOR_NO_EMPAQUETADO")
    }
    return assets,launcher,nil
}

func softpalInstallPackage(gameExe string,pkg *packageReader) error{
    profile,e:=detectSoftpal(gameExe)
    if e!=nil{return e}
    if profile.Source!="loose" {
        return errors.New("IA_SOFTPAL_REQUIERE_PAREJA_INGLES_VERIFICADA")
    }
    root:=profile.Root
    if _,err:=os.Lstat(softpalReceiptPath(root));err==nil{return errors.New("IA_SOFTPAL_INSTALACION_EXISTENTE")}
    if _,err:=os.Lstat(filepath.Join(root,softpalLauncherName));err==nil{return errors.New("IA_SOFTPAL_LANZADOR_AJENO")}
    original,script,table,e:=softpalReadSource(root)
    if e!=nil{return e}
    plan,e:=softpalPlanRelocation(original,script,table)
    if e!=nil{return e}
    assets,launcher,e:=softpalReadWorkerAssets(pkg)
    if e!=nil{return e}
    engineRoot:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"engine")
    if info,err:=os.Lstat(engineRoot);err==nil||!os.IsNotExist(err){
        _=info
        return errors.New("IA_SOFTPAL_ENGINE_PREVIO_NO_VERIFICADO")
    }
    var dirs []string
    for _,relative:=range []string{
        "IA Traductora","IA Traductora/.local",softpalSideRelative,
        softpalSideRelative+"/engine",
        softpalSideRelative+"/engine/models",
        softpalSideRelative+"/engine/models/opus_ja_es",
        softpalSideRelative+"/engine/models/opus_en_es",
        softpalSideRelative+"/batch",softpalSideRelative+"/backup"}{
        if _,e:=bgiEnsureDirectory(root,relative,&dirs);e!=nil{return e}
    }
    created:=[]string{}
    // The game and two text files are never touched before preparation and
    // OPUS QA completes. The fail-safe prepared receipt handles later faults.
    cleanup:=func(){
        for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])}
        for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}
    }
    hashes:=make(map[string]string,len(assets))
    names:=make([]string,0,len(assets))
    for name:=range assets{names=append(names,name)}
    sort.Strings(names)
    for _,name:=range names{
        dest,e:=softpalPath(root,softpalSideRelative+"/engine/"+name)
        if e!=nil{cleanup();return e}
        if e:=bgiWriteExclusive(dest,assets[name],0600);e!=nil{cleanup();return e}
        created=append(created,dest)
        hashes[name]=softpalHash(assets[name])
    }
    launchPath:=filepath.Join(root,softpalLauncherName)
    if e:=bgiWriteExclusive(launchPath,launcher,0700);e!=nil{cleanup();return e}
    created=append(created,launchPath)
    request,e:=softpalBuildRequest(plan,script,table)
    if e!=nil{cleanup();return e}
    batchDir:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch")
    requestPath:=filepath.Join(batchDir,"request.json")
    if e:=bgiWriteExclusive(requestPath,request,0600);e!=nil{cleanup();return e}
    created=append(created,requestPath)
    // As in the BGI installer, installation writes only verified engine assets.
    // Do NOT start OPUS or modify the game while Servidor is installing.
    // SoftPAL IA.exe starts the game immediately and launches preparation in
    // a separate game-local process. All diagnostics belong to its F10 panel.
    backupDir:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"backup")
    backupScript:=filepath.Join(backupDir,"script.src.original")
    backupText:=filepath.Join(backupDir,"TEXT.DAT.original")
    if e:=bgiWriteExclusive(backupScript,script,0600);e!=nil{cleanup();return e}
    created=append(created,backupScript)
    if e:=bgiWriteExclusive(backupText,table,0600);e!=nil{cleanup();return e}
    created=append(created,backupText)
    gameRaw,e:=os.ReadFile(profile.Executable)
    if e!=nil{cleanup();return e}
    receipt:=softpalReceipt{
        Schema:"ia-softpal-install-v1",State:"ready",
        GameEXE:filepath.Base(profile.Executable),GameSHA:softpalHash(gameRaw),
        OriginalScript:softpalHash(script),OriginalText:softpalHash(table),
        NewScript:softpalHash(script),NewText:softpalHash(table),
        LauncherSHA:softpalHash(launcher),EngineFiles:hashes,
        Translated:0,Skipped:len(plan.Entries),
    }
    if e:=softpalWriteReceipt(root,receipt,false);e!=nil{cleanup();return e}
    return nil
}

func softpalVerifyReceiptGame(root string,rc softpalReceipt)error{
    game:=filepath.Join(root,rc.GameEXE)
    raw,e:=softpalReadRegular(game,64<<20)
    if e!=nil||softpalHash(raw)!=rc.GameSHA{return errors.New("IA_SOFTPAL_JUEGO_CAMBIADO")}
    launcher,e:=softpalReadRegular(filepath.Join(root,softpalLauncherName),32<<20)
    if e!=nil {
        _,statErr:=os.Lstat(filepath.Join(root,softpalLauncherName))
        if rc.State!="restoring"||!os.IsNotExist(statErr){
            return errors.New("IA_SOFTPAL_LANZADOR_AJENO")
        }
    }else if softpalHash(launcher)!=rc.LauncherSHA{
        return errors.New("IA_SOFTPAL_LANZADOR_AJENO")
    }
    return nil
}
func softpalInspect(root string)(string,error){
    rc,e:=softpalReadReceipt(root)
    if e!=nil{return "",e}
    if e:=softpalVerifyReceiptGame(root,rc);e!=nil{return "",e}
    script,text:=softpalDataFiles(root)
    for _,entry:=range []struct{file string; old,new string}{
        {script,rc.OriginalScript,rc.NewScript},{text,rc.OriginalText,rc.NewText},
    }{
        raw,e:=softpalReadRegular(entry.file,softpalMaxText)
        if e!=nil{return "",errors.New("IA_SOFTPAL_ARCHIVO_FALTANTE")}
        current:=softpalHash(raw)
        if current!=entry.old&&current!=entry.new{
            return "",errors.New("IA_SOFTPAL_ARCHIVO_MODIFICADO")
        }
        if rc.State=="installed"&&current!=entry.new{
            return "",errors.New("IA_SOFTPAL_INSTALACION_INCOMPLETA")
        }
    }
    // Persistent translations are always game-local, under the same
    // IA Traductora folder as the SoftPAL worker and OPUS models.
    memoryLabel:="Memoria: IA Traductora/.local/SoftPAL/cache"
    if rc.State=="ready"{
        return "SoftPAL instalado · abre SoftPAL IA.exe · "+memoryLabel,nil
    }
    if rc.State=="prepared"{
        return "SoftPAL pendiente de restauración · "+memoryLabel,nil
    }
    return "SoftPAL instalado · estado="+rc.State+" · español="+strconv.Itoa(rc.Translated)+" · omitidos="+strconv.Itoa(rc.Skipped)+" · "+memoryLabel,nil
}
func softpalRestore(root string)error{
    release,e:=softpalAcquireRestoreGuard(root)
    if e!=nil{return e}
    defer release()
    rc,e:=softpalReadReceipt(root)
    if e!=nil{return e}
    if softpalWorkerActive(root)||softpalCacheActive(root){
        return errors.New("IA_SOFTPAL_CIERRA_EL_JUEGO_Y_LA_TRADUCCION")
    }
    if e:=softpalVerifyReceiptGame(root,rc);e!=nil{return e}
    script,text:=softpalDataFiles(root)
    bDir:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"backup")
    files:=[]struct{current,backup,old,new,previous string}{
        {script,filepath.Join(bDir,"script.src.original"),rc.OriginalScript,rc.NewScript,rc.PreviousScript},
        {text,filepath.Join(bDir,"TEXT.DAT.original"),rc.OriginalText,rc.NewText,rc.PreviousText},
    }
    // No game writes until ALL current resources and original backups have
    // been checked against the exact installation receipt.
    for _,entry:=range files{
        current,e:=softpalReadRegular(entry.current,softpalMaxText)
        if e!=nil{return errors.New("IA_SOFTPAL_ARCHIVO_FALTANTE")}
        actual:=softpalHash(current)
        if actual!=entry.old&&actual!=entry.new&&!(rc.State=="prepared"&&len(entry.previous)==64&&actual==entry.previous){
            return errors.New("IA_SOFTPAL_MODIFICACION_AJENA")
        }
        backup,e:=softpalReadRegular(entry.backup,softpalMaxText)
        if e!=nil||softpalHash(backup)!=entry.old{
            if rc.State!="restoring"||actual!=entry.old{
                return errors.New("IA_SOFTPAL_RESPALDO_INVALIDO")
            }
        }
    }
    // Verify every existing engine file; never remove foreign or symlinked
    // files under .local/SoftPAL/engine, even if a previous cleanup stopped.
    engineRoot:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"engine")
    expected:=make(map[string]string,len(rc.EngineFiles))
    permitted:=make(map[string]bool,len(bgiModelAssets))
    for _,name:=range bgiModelAssets{permitted[name]=true}
    for name,sha:=range rc.EngineFiles{
        if len(sha)!=64||!permitted[name]{
            return errors.New("IA_SOFTPAL_RECIBO_ASSETS_INVALIDOS")
        }
        expected[filepath.Clean(filepath.FromSlash(name))]=sha
    }
    if len(expected)!=len(bgiModelAssets){return errors.New("IA_SOFTPAL_RECIBO_ASSETS_INVALIDOS")}
    allowedDirs:=map[string]bool{
        ".":true,"models":true,
        filepath.Join("models","opus_ja_es"):true,
        filepath.Join("models","opus_en_es"):true,
    }
    if info,e:=os.Lstat(engineRoot);e==nil{
        if !info.IsDir()||info.Mode()&os.ModeSymlink!=0{
            return errors.New("IA_SOFTPAL_ENGINE_AJENO")
        }
        err:=filepath.WalkDir(engineRoot,func(path string,item fs.DirEntry,walkErr error)error{
            if walkErr!=nil{return walkErr}
            rel,e:=filepath.Rel(engineRoot,path)
            if e!=nil{return errors.New("IA_SOFTPAL_ENGINE_RUTA_INVALIDA")}
            if item.IsDir(){
                if !allowedDirs[rel]||item.Type()&os.ModeSymlink!=0{
                    return errors.New("IA_SOFTPAL_ENGINE_AJENO")
                }
                return nil
            }
            want,ok:=expected[rel]
            if !ok||!item.Type().IsRegular(){
                return errors.New("IA_SOFTPAL_ENGINE_ARCHIVO_AJENO")
            }
            raw,e:=softpalReadRegular(path,512<<20)
            if e!=nil||softpalHash(raw)!=want{
                return errors.New("IA_SOFTPAL_ENGINE_MODIFICADO")
            }
            return nil
        })
        if err!=nil{return err}
    }else if !os.IsNotExist(e){
        return errors.New("IA_SOFTPAL_ENGINE_INVALIDO")
    }else if rc.State!="restoring"{
        return errors.New("IA_SOFTPAL_ENGINE_FALTANTE")
    }
    for _,name:=range bgiModelAssets{
        path:=filepath.Join(engineRoot,filepath.FromSlash(name))
        raw,e:=softpalReadRegular(path,512<<20)
        if e!=nil {
            _,statErr:=os.Lstat(path)
            if rc.State!="restoring"||!os.IsNotExist(statErr){
                return errors.New("IA_SOFTPAL_ENGINE_FALTANTE")
            }
        }else if softpalHash(raw)!=rc.EngineFiles[name]{
            return errors.New("IA_SOFTPAL_ENGINE_MODIFICADO")
        }
    }
    // Restore originals individually, without losing the receipt if the
    // second publication encounters a Windows file lock.
    for _,entry:=range files{
        now,e:=softpalReadRegular(entry.current,softpalMaxText)
        if e!=nil{return e}
        if softpalHash(now)==entry.old{continue}
        original,e:=softpalReadRegular(entry.backup,softpalMaxText)
        if e!=nil{return e}
        temp:=entry.current+".ia-restore"
        if e:=bgiWriteExclusive(temp,original,0600);e!=nil{return e}
        if e:=os.Rename(temp,entry.current);e!=nil{
            _=os.Remove(temp);return errors.New("IA_SOFTPAL_ORIGINAL_NO_RESTAURADO")
        }
    }
    if rc.State!="restoring"{
        rc.State="restoring"
        if e:=softpalWriteReceipt(root,rc,true);e!=nil{return e}
    }
    // Journal remains until all owned files are removed. If a file is locked,
    // subsequent Restore can resume with State=restoring.
    for _,name:=range bgiModelAssets{
        file:=filepath.Join(engineRoot,filepath.FromSlash(name))
        if e:=os.Remove(file);e!=nil&&!os.IsNotExist(e){
            return errors.New("IA_SOFTPAL_CIERRA_EL_JUEGO")
        }
    }
    for _,relative:=range []string{
        filepath.Join("models","opus_en_es"),
        filepath.Join("models","opus_ja_es"),"models","",
    }{
        if e:=os.Remove(filepath.Join(engineRoot,relative));e!=nil&&!os.IsNotExist(e){
            return errors.New("IA_SOFTPAL_ENGINE_NO_RESTAURADO")
        }
    }
    launcher:=filepath.Join(root,softpalLauncherName)
    if e:=os.Remove(launcher);e!=nil&&!os.IsNotExist(e){
        return errors.New("IA_SOFTPAL_CIERRA_EL_JUEGO")
    }
    for _,entry:=range files{
        if e:=os.Remove(entry.backup);e!=nil&&!os.IsNotExist(e){
            return errors.New("IA_SOFTPAL_RESPALDO_NO_RETIRADO")
        }
    }
    // Leave SQLite untouched. Remove only own verified result/diagnostic
    // files; stale status/log files must not be mistaken for a new session.
    batchDir:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch")
    for _,name:=range []string{"request.json","results.json","progress.json","worker.status","cache.status","cache.result.json","game.session.json","game.last-error.json","live.request.json","live.result.json","live.status.json","worker.log","worker.lock","worker.pid","script.stage","text.stage"}{
        file:=filepath.Join(batchDir,name)
        if info,e:=os.Lstat(file);e==nil{
            if !info.Mode().IsRegular()||info.Size()>8<<20{
                return errors.New("IA_SOFTPAL_BATCH_AJENO")
            }
            if e:=os.Remove(file);e!=nil{return errors.New("IA_SOFTPAL_BATCH_NO_RESTAURADO")}
        }else if !os.IsNotExist(e){return e}
    }
    if e:=softpalRemoveLiveReady(batchDir);e!=nil{return e}
    if e:=os.Remove(batchDir);e!=nil&&!os.IsNotExist(e){
        return errors.New("IA_SOFTPAL_BATCH_AJENO")
    }
    if e:=os.Remove(bDir);e!=nil&&!os.IsNotExist(e){
        return errors.New("IA_SOFTPAL_RESPALDO_AJENO")
    }
    if e:=os.Remove(softpalReceiptPath(root));e!=nil{
        return errors.New("IA_SOFTPAL_RECIBO_NO_RESTAURADO")
    }
    // Preserved: IA Traductora/.local/SoftPAL/cache and every save file.
    return nil
}
// Session-only ready responses are new in the native live adapter. Validate
// every owned filename before removing anything; the persistent cache is
// outside this directory and must never be removed by Restore.
func softpalRemoveLiveReady(batch string)error{
    folder:=filepath.Join(batch,"live-ready-v3")
    st,e:=os.Lstat(folder)
    if os.IsNotExist(e){return nil}
    if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return errors.New("IA_SOFTPAL_BATCH_AJENO")}
    // Windows TempDir can contain a shortened (8.3) parent path. Compare
    // the canonical child to the canonical parent, not to its alias.
    parent,e:=filepath.EvalSymlinks(batch)
    if e!=nil{return errors.New("IA_SOFTPAL_BATCH_AJENO")}
    actual,e:=filepath.EvalSymlinks(folder)
    if e!=nil||!strings.EqualFold(filepath.Clean(actual),filepath.Join(parent,"live-ready-v3")){return errors.New("IA_SOFTPAL_BATCH_AJENO")}
    entries,e:=os.ReadDir(folder)
    if e!=nil||len(entries)>8192{return errors.New("IA_SOFTPAL_BATCH_AJENO")}
    isHex:=func(s string,n int)bool{
        if len(s)!=n{return false}
        for _,c:=range s{if (c<'0'||c>'9')&&(c<'a'||c>'f'){return false}}
        return true
    }
    for _,entry:=range entries{
        name:=entry.Name()
        owned:=(strings.HasSuffix(name,".json")&&isHex(strings.TrimSuffix(name,".json"),64))||
            (strings.HasPrefix(name,".ia-")&&strings.HasSuffix(name,".tmp")&&isHex(strings.TrimSuffix(strings.TrimPrefix(name,".ia-"),".tmp"),24))
        p:=filepath.Join(folder,name)
        info,err:=os.Lstat(p)
        if !owned||err!=nil||!info.Mode().IsRegular()||info.Size()>8192{return errors.New("IA_SOFTPAL_BATCH_AJENO")}
    }
    for _,entry:=range entries{
        if e:=os.Remove(filepath.Join(folder,entry.Name()));e!=nil{return errors.New("IA_SOFTPAL_BATCH_NO_RESTAURADO")}
    }
    if e:=os.Remove(folder);e!=nil{return errors.New("IA_SOFTPAL_BATCH_NO_RESTAURADO")}
    return nil
}
func sortedSoftpalAssetNames(values map[string]string)[]string{
    keys:=make([]string,0,len(values))
    for name:=range values{keys=append(keys,name)}
    sort.Strings(keys)
    return keys
}
func softpalInstallSummary(root string)string{
    s,e:=softpalInspect(root)
    if e!=nil{return "["+strings.TrimSpace(e.Error())+"]"}
    return "[IA_SOFTPAL_ESTADO] "+s
}

func softpalWorkerActive(root string)bool{
    filename:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch","worker.pid")
    raw,e:=visualNovelRegularNoLink(filename,512)
    if e!=nil{return false}
    var owner struct{
        Schema string `json:"schema"`
        PID int `json:"pid"`
    }
    if json.Unmarshal(raw,&owner)!=nil||owner.Schema!="ia-softpal-worker-v1"||
        owner.PID<1{return false}
    return bgiPIDAlive(owner.PID)
}
