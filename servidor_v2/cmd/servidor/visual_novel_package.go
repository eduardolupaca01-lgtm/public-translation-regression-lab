package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"path"
	"strings"
)

// visualNovelVerifyOwnedInstall validates the receipt, loader, backup, bridge,
// worker and every model before allowing a repeated install to continue.
func mustVisualNovelRelative(root, filename string) string {
	rel, err := filepath.Rel(root, filename)
	if err != nil { return "" }
	return rel
}

// Accept exactly the previous distributed bridge when upgrading a validated
// installation. A local edit must never be mistaken for a beta file.
const visualNovelBetaBridgeSHA = "236ae8a7add2396d022894a2f02190404ead7756770a6c39882b0ea0c7ce6c5f"

func visualNovelEnsureBridge(root string, bridge []byte) error {
	return visualNovelEnsureBridgeAt(root, root, bridge)
}

func visualNovelEnsureBridgeAt(root, contentRoot string, bridge []byte) error {
	if len(bridge)==0 || len(bridge)>256<<10 || !bytes.Contains(bridge,[]byte("ia-visual-novel-live-v1")) {
		return errors.New("IA_VISUAL_NOVEL_BRIDGE_INVALID")
	}
	contentRel,err:=visualNovelContentRelative(root,contentRoot)
	if err!=nil{return err}
	content,err:=visualNovelContentRoot(root,contentRel)
	if err!=nil{return err}
	dir,err:=visualNovelResolveUnderRoot(content,"data/IATraductora")
	if err!=nil{return err}
	if err=os.MkdirAll(dir,0700);err!=nil{return errors.New("IA_VISUAL_NOVEL_BRIDGE_DIR_CREATE_FAILED")}
	file:=filepath.Join(dir,"visual_novel_live.js")
	if existing,readErr:=visualNovelRegularNoLink(file,256<<10);readErr==nil {
		if visualNovelSHA256(existing)!=visualNovelSHA256(bridge){
			if visualNovelSHA256(existing)!=visualNovelBetaBridgeSHA {return errors.New("IA_VISUAL_NOVEL_BRIDGE_CHANGED")}
			temp := file+".vnm-update.tmp"
			if err=visualNovelWriteExclusive(temp,bridge,0600);err!=nil{return err}
			if err=os.Rename(temp,file);err!=nil{_ = os.Remove(temp);return errors.New("IA_VISUAL_NOVEL_BRIDGE_UPDATE_FAILED")}
		}
	} else if os.IsNotExist(readErr) {
		if err=visualNovelWriteExclusive(file,bridge,0600);err!=nil{return err}
	} else { return errors.New("IA_VISUAL_NOVEL_BRIDGE_PATH_INVALID") }
	session:=filepath.Join(dir,"bridge.json")
	if sessionRaw,readErr:=visualNovelRegularNoLink(session,4096);os.IsNotExist(readErr) {
		if err=visualNovelWriteExclusive(session,[]byte("{}"),0600);err!=nil{return err}
	} else if readErr!=nil { return errors.New("IA_VISUAL_NOVEL_SESSION_PATH_INVALID") } else if string(sessionRaw)!="{}" {
		var active visualNovelBridgeSession
		if json.Unmarshal(sessionRaw,&active)!=nil || active.Schema!="ia-traductora-bridge-v1" ||
			!visualNovelTokenPattern.MatchString(active.Token) || active.Port<1 || active.Port>65535 || active.PID<=0 || active.StartUnix<=0 {
			return errors.New("IA_VISUAL_NOVEL_SESSION_FOREIGN_FILE")
		}
	}
	return nil
}

func visualNovelRecordEngineOwnership(root string, assets map[string][]byte) error {
	receiptPath:=filepath.Join(root,visualNovelReceiptName)
	raw,err:=visualNovelRegularNoLink(receiptPath,16<<10)
	if err!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_MISSING_OR_INVALID")}
	var receipt visualNovelInstallReceipt
	if json.Unmarshal(raw,&receipt)!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID")}
	engine:=filepath.Join(root,"IA Traductora",".local","VisualNovel","engine")
	receipt.EngineFiles=make(map[string]string,len(assets))
	for name,expected:=range assets {
		if name=="visual-novel/visual_novel_live.js" || strings.HasPrefix(name,"visual-novel/") { continue }
		if filepath.IsAbs(name)||path.Clean(name)!=name||strings.Contains(name,"..") { return errors.New("IA_VISUAL_NOVEL_ENGINE_ASSET_PATH_INVALID") }
		file,resolveErr:=visualNovelResolveUnderRoot(engine,name)
		if resolveErr!=nil{return resolveErr}
		data,readErr:=visualNovelRegularNoLink(file,256<<20)
		if readErr!=nil||visualNovelSHA256(data)!=visualNovelSHA256(expected){return errors.New("IA_VISUAL_NOVEL_ENGINE_ASSET_SHA_INVALID")}
		receipt.EngineFiles[name]=visualNovelSHA256(expected)
	}
	updated,err:=json.Marshal(receipt);if err!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_ENCODE_FAILED")}
	return os.WriteFile(receiptPath,updated,0600)
}

func visualNovelVerifyOwnedInstall(root string, assets map[string][]byte, manifest map[string]string) (bool, error) {
	return visualNovelVerifyOwnedInstallAt(root, root, assets, manifest)
}

func visualNovelVerifyOwnedInstallAt(root, contentRoot string, assets map[string][]byte, manifest map[string]string) (bool, error) {
	contentRel, contentErr := visualNovelContentRelative(root, contentRoot)
	if contentErr != nil { return false, contentErr }
	content, contentErr := visualNovelContentRoot(root, contentRel)
	if contentErr != nil { return false, contentErr }
	receiptPath:=filepath.Join(root,visualNovelReceiptName)
	raw,err:=visualNovelRegularNoLink(receiptPath,16<<10)
	if os.IsNotExist(err) {
		// Adopt only the exact previous installer output: the backup must
		// regenerate the current loader byte-for-byte and the bridge must
		// match the package pin. Arbitrary patched loaders are never adopted.
		loader,le:=visualNovelRegularNoLink(filepath.Join(content,"index.html"),1<<20)
		backupPath, pathErr := visualNovelResolveUnderRoot(root, visualNovelBackupRelative)
		if pathErr != nil { return false, pathErr }
		backup,be:=visualNovelRegularNoLink(backupPath,1<<20)
		legacyPath:=filepath.Join(root,filepath.FromSlash(visualNovelLegacyBackupRelative))
		if be!=nil && os.IsNotExist(be) {
			if legacy,legacyErr:=visualNovelRegularNoLink(legacyPath,1<<20);legacyErr==nil {
				backup=legacy;be=nil;backupPath=legacyPath
			}
		}
		bridge,je:=visualNovelRegularNoLink(filepath.Join(content,filepath.FromSlash(visualNovelBridgeRelative)),256<<10)
		bridgeValid:=je==nil && (visualNovelSHA256(bridge)==manifest["visual-novel/visual_novel_live.js"] || visualNovelSHA256(bridge)==visualNovelBetaBridgeSHA)
		bridgeMissing:=os.IsNotExist(je)
		if le==nil && be==nil && (bridgeValid || bridgeMissing) {
			expected,injectErr:=visualNovelInjectLoader(backup)
			if injectErr==nil && bytes.Equal(expected,loader) {
				receipt:=visualNovelInstallReceipt{OriginalSHA256:visualNovelSHA256(backup),InstalledSHA256:visualNovelSHA256(loader),BackupPath:filepath.ToSlash(mustVisualNovelRelative(root,backupPath)),ContentRoot:contentRel}
				encoded,_:=json.Marshal(receipt)
				if backupPath == filepath.Join(root, filepath.FromSlash(visualNovelLegacyBackupRelative)) {
					newPath, resolveErr := visualNovelResolveUnderRoot(root, visualNovelBackupRelative)
					if resolveErr != nil { return false, resolveErr }
					if err := os.MkdirAll(filepath.Dir(newPath), 0700); err != nil { return false, errors.New("IA_VISUAL_NOVEL_BACKUP_MIGRATION_FAILED") }
					if err := visualNovelWriteExclusive(newPath, backup, 0600); err != nil { return false, err }
					if visualNovelSHA256(backup) != receipt.OriginalSHA256 { _ = os.Remove(newPath); return false, errors.New("IA_VISUAL_NOVEL_BACKUP_SHA_INVALID") }
					receipt.BackupPath = filepath.ToSlash(visualNovelBackupRelative)
					encoded, _ = json.Marshal(receipt)
					_ = os.Remove(backupPath)
					_ = os.Remove(filepath.Dir(backupPath))
				}
				if writeErr:=visualNovelWriteExclusive(receiptPath,encoded,0600);writeErr!=nil{return false,writeErr}
				return true,nil
			}
		}
		return false,nil
	}
	if err!=nil { return false,errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID") }
	var receipt visualNovelInstallReceipt
	if json.Unmarshal(raw,&receipt)!=nil || len(receipt.OriginalSHA256)!=64 || len(receipt.InstalledSHA256)!=64 {
		return false,errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID")
	}
	recordedContent := receipt.ContentRoot
	if recordedContent == "" { recordedContent = "." }
	if filepath.Clean(filepath.FromSlash(recordedContent)) != filepath.Clean(filepath.FromSlash(contentRel)) {
		return false, errors.New("IA_VISUAL_NOVEL_CONTENT_ROOT_MISMATCH")
	}
	loader,err:=visualNovelRegularNoLink(filepath.Join(content,"index.html"),1<<20)
	if err!=nil || visualNovelSHA256(loader)!=receipt.InstalledSHA256 {
		return false,errors.New("IA_VISUAL_NOVEL_LOADER_CHANGED_NO_REINSTALL")
	}
	backupPath,err:=visualNovelResolveUnderRoot(root,receipt.BackupPath)
	if err!=nil { return false,err }
	backup,err:=visualNovelRegularNoLink(backupPath,1<<20)
	if err!=nil || visualNovelSHA256(backup)!=receipt.OriginalSHA256 {
		return false,errors.New("IA_VISUAL_NOVEL_BACKUP_SHA_INVALID")
	}
	if filepath.ToSlash(receipt.BackupPath)==visualNovelLegacyBackupRelative {
		newBackup,resolveErr:=visualNovelResolveUnderRoot(root,visualNovelBackupRelative)
		if resolveErr!=nil{return false,resolveErr}
		if err=os.MkdirAll(filepath.Dir(newBackup),0700);err!=nil{return false,errors.New("IA_VISUAL_NOVEL_BACKUP_MIGRATION_FAILED")}
		if existing,readErr:=visualNovelRegularNoLink(newBackup,1<<20);readErr==nil {
			if visualNovelSHA256(existing)!=receipt.OriginalSHA256{return false,errors.New("IA_VISUAL_NOVEL_BACKUP_MIGRATION_COLLISION")}
		} else if os.IsNotExist(readErr) {
			if err=visualNovelWriteExclusive(newBackup,backup,0600);err!=nil{return false,err}
		} else {return false,errors.New("IA_VISUAL_NOVEL_BACKUP_MIGRATION_PATH_INVALID")}
		receipt.BackupPath=filepath.ToSlash(visualNovelBackupRelative)
		updated,marshalErr:=json.Marshal(receipt)
		if marshalErr!=nil{return false,errors.New("IA_VISUAL_NOVEL_RECEIPT_ENCODE_FAILED")}
		if err=os.WriteFile(filepath.Join(root,visualNovelReceiptName),updated,0600);err!=nil{return false,errors.New("IA_VISUAL_NOVEL_RECEIPT_UPDATE_FAILED")}
		_ = os.Remove(backupPath)
		_ = os.Remove(filepath.Dir(backupPath))
		backupPath=newBackup
	}
	bridge,err:=visualNovelRegularNoLink(filepath.Join(content,filepath.FromSlash(visualNovelBridgeRelative)),256<<10)
	if err!=nil && !os.IsNotExist(err) { return false,errors.New("IA_VISUAL_NOVEL_BRIDGE_CHANGED") }
	if err==nil && visualNovelSHA256(bridge)!=visualNovelBetaBridgeSHA && visualNovelSHA256(bridge)!=manifest["visual-novel/visual_novel_live.js"] {
		return false,errors.New("IA_VISUAL_NOVEL_BRIDGE_CHANGED")
	}
	engine:=filepath.Join(root,"IA Traductora",".local","VisualNovel","engine")
	if _,err=os.Lstat(engine);os.IsNotExist(err) {
		return true,nil
	} else if err!=nil {
		return false,errors.New("IA_VISUAL_NOVEL_ENGINE_PATH_INVALID")
	}
	required:=[]string{"IATraductora.exe",
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
		"models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json","models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
		"models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
		"models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json","models/opus_en_es/OPUS_LICENSE.txt"}
	for _,name:=range required {
		if name=="IATraductora.exe" { continue }
		expected:=manifest[name]
		file:=filepath.Join(engine,filepath.FromSlash(name))
		data,e:=visualNovelRegularNoLink(file,256<<20)
		if e!=nil || len(expected)!=64 || visualNovelSHA256(data)!=expected {
			return false,errors.New("IA_VISUAL_NOVEL_OWNED_ASSET_CHANGED")
		}
	}
	worker,workerErr:=visualNovelRegularNoLink(filepath.Join(engine,"IATraductora.exe"),256<<20)
	if workerErr!=nil || !bytes.HasPrefix(worker,[]byte("MZ")) {
		return false,errors.New("IA_VISUAL_NOVEL_OWNED_WORKER_INVALID")
	}
	return true,nil
}

// visualNovelInstallPackage consumes only the authenticated package reader.
// A valid prior receipt makes retries idempotent: it never reinjects index.html
// or overwrites any game-owned or user-modified file.
func visualNovelInstallPackage(gameRoot, gameEXE string, pkg *packageReader) error {
	return visualNovelInstallPackageAt(gameRoot, gameRoot, gameEXE, pkg)
}

func visualNovelInstallPackageAt(gameRoot, contentRoot, gameEXE string, pkg *packageReader) error {
	if pkg==nil || pkg.files==nil { return errors.New("IA_VISUAL_NOVEL_PACKAGE_MISSING") }
	names:=[]string{
		"IATraductora.exe",
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
		"models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
		"models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
		"models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json",
		"models/opus_ja_es/OPUS_LICENSE.txt","models/opus_en_es/OPUS_LICENSE.txt",
		"visual-novel/visual_novel_live.js",
		"visual-novel/Visual Novel IA.exe",
	}
	assets:=make(map[string][]byte,len(names))
	for _,name:=range names {
		file:=pkg.files[name]
		pin,ok:=pkg.manifest.Files[name]
		if file==nil || !ok || len(pin)!=64 { return errors.New("IA_VISUAL_NOVEL_PACKAGE_ASSET_MISSING") }
		limit:=int64(256<<20)
		if name=="visual-novel/visual_novel_live.js" { limit=256<<10 }
		raw,err:=readZip(file,limit)
		if err!=nil || visualNovelSHA256(raw)!=pin { return errors.New("IA_VISUAL_NOVEL_PACKAGE_ASSET_SHA_INVALID") }
		assets[name]=raw
	}
	installed,err:=visualNovelVerifyOwnedInstallAt(gameRoot,contentRoot,assets,pkg.manifest.Files)
	if err!=nil { return err }
	if installed {
		if err=visualNovelEnsureBridgeAt(gameRoot,contentRoot,assets["visual-novel/visual_novel_live.js"]);err!=nil{return err}
		if err=visualNovelEnsureLauncher(gameRoot,gameEXE,assets["visual-novel/Visual Novel IA.exe"]);err!=nil{return err}
		engine:=filepath.Join(gameRoot,"IA Traductora",".local","VisualNovel","engine")
		if _,statErr:=os.Lstat(engine);os.IsNotExist(statErr) {
			if _,err=visualNovelExtractWorkerAssets(gameRoot,assets,pkg.manifest.Files);err!=nil{return err}
		} else {
			workerPath:=filepath.Join(engine,"IATraductora.exe")
			current,e:=visualNovelRegularNoLink(workerPath,256<<20)
			if e!=nil || !bytes.HasPrefix(current,[]byte("MZ")) { return errors.New("IA_VISUAL_NOVEL_OWNED_WORKER_INVALID") }
			if visualNovelSHA256(current)!=pkg.manifest.Files["IATraductora.exe"] {
				tmp:=workerPath+".vnm-update.tmp"
				old:=workerPath+".vnm-update.old"
				if _,e=os.Lstat(tmp);!os.IsNotExist(e){return errors.New("IA_VISUAL_NOVEL_WORKER_UPDATE_TEMP_EXISTS")}
				if _,e=os.Lstat(old);!os.IsNotExist(e){return errors.New("IA_VISUAL_NOVEL_WORKER_UPDATE_BACKUP_EXISTS")}
				if e=visualNovelWriteExclusive(tmp,assets["IATraductora.exe"],0600);e!=nil{return e}
				if e=os.Rename(workerPath,old);e!=nil{_ = os.Remove(tmp);return errors.New("IA_VISUAL_NOVEL_WORKER_UPDATE_STAGE_FAILED")}
				if e=os.Rename(tmp,workerPath);e!=nil{_ = os.Rename(old,workerPath);_ = os.Remove(tmp);return errors.New("IA_VISUAL_NOVEL_WORKER_UPDATE_FAILED")}
				_ = os.Remove(old)
			}
		}
		if err=visualNovelRecordEngineOwnership(gameRoot,assets);err!=nil{return err}
		return nil
	}
	bridge:=assets["visual-novel/visual_novel_live.js"]
	if len(bridge)==0 { return errors.New("IA_VISUAL_NOVEL_BRIDGE_ASSET_MISSING") }
	if err:=visualNovelInstallSidecarAt(gameRoot,contentRoot,bridge);err!=nil{return err}
	if err=visualNovelEnsureLauncher(gameRoot,gameEXE,assets["visual-novel/Visual Novel IA.exe"]);err!=nil{
		_ = visualNovelRestoreSidecar(gameRoot)
		return err
	}
	engine,err:=visualNovelExtractWorkerAssets(gameRoot,assets,pkg.manifest.Files)
	if err!=nil {
		_ = visualNovelRestoreSidecar(gameRoot)
		return err
	}
	for _,name:=range append([]string{"IATraductora.exe"},
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
		"models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json",
		"models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
		"models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
		"models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json",
		"models/opus_en_es/OPUS_LICENSE.txt") {
		if st,e:=os.Lstat(filepath.Join(engine,filepath.FromSlash(name)));e!=nil || !st.Mode().IsRegular() || st.Mode()&os.ModeSymlink!=0 || st.Size()==0 {
			_ = os.RemoveAll(engine)
			_ = visualNovelRestoreSidecar(gameRoot)
			return errors.New("IA_VISUAL_NOVEL_INSTALL_VERIFY_FAILED")
		}
	}
	if err=visualNovelRecordEngineOwnership(gameRoot,assets);err!=nil{return err}
	return nil
}
