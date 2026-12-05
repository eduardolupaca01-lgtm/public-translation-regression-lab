package main

import (
    "flag"
    "fmt"
    "io"
    "os"
    "os/exec"
    "path/filepath"
    "strings"
    srpgra "servidor-v2/srpg_ra"
)
var srpgWorkerPin string
func srpgPackageAssets(p *packageReader)(map[string]srpgra.Asset,error){
    if len(srpgWorkerPin)!=64||p.manifest.Files["IATraductora.exe"]!=srpgWorkerPin{return nil,srpgra.Err("WORKER_PIN")}
    out:=map[string]srpgra.Asset{}
    for _,name:=range srpgra.Required(){
        pkg:=strings.TrimPrefix(name,"engine/");z:=p.files[pkg]
        h:=p.manifest.Files[pkg]
        if z==nil||len(h)!=64||z.UncompressedSize64==0||z.UncompressedSize64>uint64(srpgra.MaxAsset){return nil,srpgra.Err("PACKAGE_ASSET")}
        out[name]=srpgra.Asset{SHA:h,Size:int64(z.UncompressedSize64),Open:z.Open}
    }
    return out,nil
}
func srpgCommand(action,selected,payload string)(string,error){
    abs,e:=filepath.Abs(selected);if e!=nil{return "",srpgra.Err("PATH")}
    game:=filepath.Dir(abs)
    switch action{
    case "inspect":
        p,e:=srpgra.Inspect(abs);if e!=nil{return "",e};return p.Summary(),nil
    case "status":
        if srpgra.InPlaceInstalled(game){return srpgra.InPlaceStatus(abs),nil}
        if srpgra.IsPackedInstalled(game){return srpgra.PackedStatus(abs),nil};return srpgra.Status(abs),nil
    case "install":
        if payload==""{payload,e=os.Executable();if e!=nil{return "",srpgra.Err("PACKAGE")}}
        p,e:=readPackage(payload);if e!=nil{return "",srpgra.Err("PACKAGE_INVALID")};defer p.Close()
        assets,e:=srpgPackageAssets(p);if e!=nil{return "",e}
        profile,e:=srpgra.Inspect(abs);if e!=nil{return "",e}
        native,e:=srpgra.NativeAssets();if e!=nil{return "",e}
        if profile.Packed{
            for n,a:=range native{assets[n]=a}
            if srpgra.IsPackedInstalled(game){if e=srpgra.RetireLegacy(game);e!=nil{return "",e}}
            if srpgra.InPlaceInstalled(game){
                existing,e:=srpgra.ReadInPlace(game);if e!=nil{return "",e}
                same:=true;for n,a:=range assets{if existing.Files[n]!=a.SHA{same=false;break}}
                if same&&existing.Active{if _,e=srpgra.VerifyInPlace(game,true);e!=nil{return "",e};return srpgra.InPlaceStatus(abs),nil}
                if !same{
                    if e=srpgra.RestoreInPlaceArchive(game);e!=nil{return "",e}
                    if e=srpgra.RetireUnmodifiedInPlace(game);e!=nil{return "",e}
                }
            }
            if e=srpgra.InstallInPlace(abs,assets);e!=nil{return "",e}
            // Install the verified native adapter once, not on every launch.
            // No OPUS inference or inventory translation during installation.
            c:=exec.Command(filepath.Join(srpgra.State(game),"engine","IATraductora.exe"),"--srpg-ra-root",game,"native-install");c.Dir=game;srpgHideProcess(c)
            if e=c.Run();e!=nil{return srpgra.InPlaceStatus(abs),srpgra.Err("NATIVE_INSTALL_FAILED")}
            return srpgra.InPlaceStatus(abs),nil
        }
        if e=srpgra.Install(abs,assets);e!=nil{return "",e}
        if e=srpgra.InstallLooseLauncher(game,native[srpgra.LauncherAsset]);e!=nil{_ = srpgra.Restore(game);return "",e}
        return srpgra.Status(abs),nil
    case "restore":
        if srpgra.InPlaceInstalled(game){
            r,e:=srpgra.ReadInPlace(game);if e!=nil{return "",e}
            if !strings.EqualFold(filepath.Base(abs),r.Original){return "",srpgra.Err("ORIGINAL_CHANGED")}
            if e=srpgra.RestoreInPlaceArchive(game);e!=nil{return "",e}
            return srpgra.InPlaceStatus(abs),nil
        }
        if srpgra.IsPackedInstalled(game){if e=srpgra.RetireLegacy(game);e!=nil{return "",e};return "[SRPG_RA02_RETIRED] Original intacto. Partidas y memoria de la copia en IA Traductora/SRPG-RA02-respaldo.",nil}
        if e=srpgra.RestoreLooseLauncher(game);e!=nil{return "",e};return srpgra.Status(abs),nil
    case "prepare","play","now":
        if srpgra.InPlaceInstalled(game){
            r,e:=srpgra.VerifyInPlace(game,true);if e!=nil{return "",e}
            if !strings.EqualFold(filepath.Base(abs),r.Original)||r.Files["engine/IATraductora.exe"]!=srpgWorkerPin{return "",srpgra.Err("WORKER_OR_GAME_PIN")}
            c:=exec.Command(filepath.Join(srpgra.State(game),"engine","IATraductora.exe"),"--srpg-ra-root",game,action);c.Dir=game;srpgHideProcess(c)
            if action=="prepare"{if e=c.Run();e!=nil{return "",srpgra.Err("PREPARATION_FAILED")};return srpgra.InPlaceStatus(abs),nil}
            if e=c.Start();e!=nil{return "",srpgra.Err("WORKER_START")};go func(){_ = c.Wait()}();return "[SRPG_LAUNCH_REQUESTED]",nil
        }
        if srpgra.IsPackedInstalled(game){
            r,e:=srpgra.VerifyPacked(game,true);if e!=nil{return "",e}
            if !strings.EqualFold(filepath.Base(abs),r.Original)||r.Files["engine/IATraductora.exe"]!=srpgWorkerPin{return "",srpgra.Err("WORKER_OR_GAME_PIN")}
            c:=exec.Command(filepath.Join(srpgra.State(game),"engine","IATraductora.exe"),"--srpg-ra-root",game,action);c.Dir=game;srpgHideProcess(c)
            if action=="prepare"{if e=c.Run();e!=nil{return "",srpgra.Err("PREPARATION_FAILED")};return srpgra.PackedStatus(abs),nil}
            if e=c.Start();e!=nil{return "",srpgra.Err("WORKER_START")};go func(){_ = c.Wait()}();return "[SRPG_LAUNCH_REQUESTED]",nil
        }
        r,e:=srpgra.Verify(game);if e!=nil{return "",e}
        if !strings.EqualFold(filepath.Base(abs),r.Original)||len(srpgWorkerPin)!=64||r.Files["engine/IATraductora.exe"]!=srpgWorkerPin{return "",srpgra.Err("WORKER_OR_GAME_PIN")}
        c:=exec.Command(filepath.Join(srpgra.State(game),"engine","IATraductora.exe"),"--srpg-ra-root",game,action)
        c.Dir=game;srpgHideProcess(c)
        if action=="prepare"{
            if e=c.Run();e!=nil{return "",srpgra.Err("PREPARATION_FAILED")}
            return srpgra.Status(abs),nil
        }
        if e=c.Start();e!=nil{return "",srpgra.Err("WORKER_START")}
        go func(){_ = c.Wait()}()
        return "[SRPG_LAUNCH_REQUESTED] Consulta Estado; no demuestra que el plugin este activo.",nil
    default:return "",srpgra.Err("ACTION")
    }
}
func srpgEntrypoint()bool{
    args:=os.Args[1:];has:=false
    for _,a:=range args{if strings.HasPrefix(a,"--srpg-"){has=true}}
    if !has{return false}
    f:=flag.NewFlagSet("SRPG RA07",flag.ContinueOnError);f.SetOutput(io.Discard)
    game:=f.String("game","","");pkg:=f.String("package","","");flags:=map[string]*bool{}
    for _,a:=range []string{"inspect","status","install","restore","prepare","play","now"}{flags[a]=f.Bool("srpg-"+a,false,"")}
    e:=f.Parse(args);count:=0;action:=""
    for a,b:=range flags{if *b{count++;action=a}}
    if e!=nil||count!=1||*game==""||f.NArg()!=0||(*pkg!=""&&action!="install"){fmt.Fprintln(os.Stderr,"SRPG_ARGUMENTS_INVALID");os.Exit(1)}
    s,e:=srpgCommand(action,*game,*pkg)
    if e!=nil{fmt.Fprintln(os.Stderr,e.Error());os.Exit(1)}
    fmt.Println(s);return true
}
