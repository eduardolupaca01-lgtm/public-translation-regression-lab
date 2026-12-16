package main

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"regexp"
)

type visualNovelBridgeSession struct {
	Schema string `json:"schema"`
	Token string `json:"token"`
	Port int `json:"port"`
	PID int `json:"pid"`
	StartUnix int64 `json:"start_unix"`
}

type visualNovelStatusReport struct {
	Installed bool
	WorkerReady bool
	SessionReady bool
	Code string
}

var visualNovelTokenPattern = regexp.MustCompile(`^[0-9a-f]{64}$`)

// visualNovelInspectInstall is read-only: it never creates folders, repairs
// files, or changes the selected game. It separates adapter installation,
// OPUS worker presence, and authenticated bridge-session publication.
func visualNovelInspectInstall(gameRoot string) (visualNovelStatusReport, error) {
	root, err := filepath.Abs(gameRoot)
	if err != nil { return visualNovelStatusReport{}, errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
	info, err := os.Lstat(root)
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return visualNovelStatusReport{}, errors.New("IA_VISUAL_NOVEL_ROOT_INVALID")
	}
	receiptPath := filepath.Join(root, visualNovelReceiptName)
	receiptRaw, err := visualNovelRegularNoLink(receiptPath, 16<<10)
	if err != nil {
		return visualNovelStatusReport{Code:"IA_VISUAL_NOVEL_NO_INSTALADA"}, nil
	}
	var receipt visualNovelInstallReceipt
	if json.Unmarshal(receiptRaw, &receipt) != nil || len(receipt.OriginalSHA256)!=64 || len(receipt.InstalledSHA256)!=64 {
		return visualNovelStatusReport{Code:"IA_VISUAL_NOVEL_RECIBO_INVALIDO"}, nil
	}
	contentRoot, contentErr := visualNovelContentRoot(root, receipt.ContentRoot)
	if contentErr != nil {
		return visualNovelStatusReport{Code:"IA_VISUAL_NOVEL_CONTENT_ROOT_INVALIDO"}, nil
	}
	loader, err := visualNovelRegularNoLink(filepath.Join(contentRoot,"index.html"),1<<20)
	if err != nil || visualNovelSHA256(loader)!=receipt.InstalledSHA256 {
		return visualNovelStatusReport{Installed:false,Code:"IA_VISUAL_NOVEL_LOADER_MODIFICADO"}, nil
	}
	bridgePath:=filepath.Join(contentRoot,"data","IATraductora","visual_novel_live.js")
	bridge,err:=visualNovelRegularNoLink(bridgePath,256<<10)
	if err!=nil || !regexp.MustCompile(`ia-visual-novel-live-v1`).Match(bridge) {
		return visualNovelStatusReport{Installed:true,Code:"IA_VISUAL_NOVEL_ADAPTADOR_INCOMPLETO"},nil
	}
	engine:=filepath.Join(root,"IA Traductora",".local","VisualNovel","engine")
	workerPath:=filepath.Join(engine,"IATraductora.exe")
	worker,err:=visualNovelRegularNoLink(workerPath,256<<20)
	if err!=nil || len(worker)<1024 || string(worker[:2])!="MZ" {
		return visualNovelStatusReport{Installed:true,Code:"IA_VISUAL_NOVEL_WORKER_NO_INSTALADO"},nil
	}
	models:=[]string{
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm","models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json","models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json","models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm","models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json","models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json","models/opus_en_es/OPUS_LICENSE.txt",
	}
	for _,name:=range models {
		p,err:=visualNovelRegularNoLink(filepath.Join(engine,filepath.FromSlash(name)),256<<20)
		if err!=nil || len(p)==0 {
			return visualNovelStatusReport{Installed:true,WorkerReady:false,Code:"IA_VISUAL_NOVEL_MODELOS_INCOMPLETOS"},nil
		}
	}
	if receipt.GameEXE=="" || filepath.Base(receipt.GameEXE)!=receipt.GameEXE || len(receipt.LauncherSHA256)!=64 {
		return visualNovelStatusReport{Installed:true,Code:"IA_VISUAL_NOVEL_LAUNCHER_NO_INSTALADO"},nil
	}
	launcher,launcherErr:=visualNovelRegularNoLink(filepath.Join(root,"Visual Novel IA.exe"),16<<20)
	if launcherErr!=nil || visualNovelSHA256(launcher)!=receipt.LauncherSHA256 {
		return visualNovelStatusReport{Installed:true,Code:"IA_VISUAL_NOVEL_LAUNCHER_NO_INSTALADO"},nil
	}

	sessionPath:=filepath.Join(contentRoot,"data","IATraductora","bridge.json")
	sessionRaw,err:=visualNovelRegularNoLink(sessionPath,4096)
	if err!=nil {
		return visualNovelStatusReport{Installed:true,WorkerReady:true,Code:"IA_VISUAL_NOVEL_WORKER_SIN_SESION"},nil
	}
	if string(sessionRaw)=="{}" || len(sessionRaw)==0 {
		return visualNovelStatusReport{Installed:true,WorkerReady:true,Code:"IA_VISUAL_NOVEL_WORKER_SIN_SESION"},nil
	}
	var session visualNovelBridgeSession
	if json.Unmarshal(sessionRaw,&session)!=nil || session.Schema!="ia-traductora-bridge-v1" ||
		!visualNovelTokenPattern.MatchString(session.Token) || session.Port<1 || session.Port>65535 || session.PID<=0 || session.StartUnix<=0 {
		return visualNovelStatusReport{Installed:true,WorkerReady:true,Code:"IA_VISUAL_NOVEL_SESION_INVALIDA"},nil
	}
	return visualNovelStatusReport{Installed:true,WorkerReady:true,SessionReady:true,Code:"IA_VISUAL_NOVEL_SESION_PUBLICADA"},nil
}
