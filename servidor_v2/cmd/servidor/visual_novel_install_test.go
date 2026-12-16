package main

import (
	"archive/zip"
	"encoding/json"
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestVisualNovelInjectLoaderPreservesOriginalAndAddsOneBridge(t *testing.T) {
	original := []byte(`<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body><main>game</main></body></html>`)
	got, err := visualNovelInjectLoader(original)
	if err != nil { t.Fatal(err) }
	if strings.Count(string(got), visualNovelScriptTag) != 1 { t.Fatal("bridge script must be inserted exactly once") }
	if !strings.Contains(string(got), visualNovelScriptTag+"\n</body>") { t.Fatal("bridge must load before body closes") }
	if string(original) == string(got) { t.Fatal("expected a new loader image") }
	if strings.Contains(string(original), visualNovelScriptTag) { t.Fatal("original input was mutated") }
}

func TestVisualNovelInjectLoaderRejectsAmbiguousOrForeignLoader(t *testing.T) {
	cases := [][]byte{
		[]byte(""),
		[]byte(`<html><script src="data/ENGINE.js"></script></html>`),
		[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></body></body>`),
		[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><script src="visual_novel_live.js"></script></body>`),
		[]byte(`<html><script src="other.js"></script></body>`),
	}
	for i, input := range cases { if _, err := visualNovelInjectLoader(input); err == nil { t.Fatalf("case %d unexpectedly accepted", i) } }
}

func TestVisualNovelResolveUnderRootRejectsTraversalAndSymlinks(t *testing.T) {
	root := t.TempDir()
	if _, err := visualNovelResolveUnderRoot(root, "../outside"); err == nil { t.Fatal("traversal accepted") }
	if _, err := visualNovelResolveUnderRoot(root, filepath.Join("data", "bridge.js")); err != nil { t.Fatal(err) }
	target := filepath.Join(root, "target")
	if err := os.WriteFile(target, []byte("x"), 0600); err != nil { t.Fatal(err) }
	link := filepath.Join(root, "link")
	if err := os.Symlink(target, link); err != nil { t.Skip("symlinks unavailable") }
	if _, err := visualNovelResolveUnderRoot(root, "link"); err == nil { t.Fatal("symlink accepted") }
}

func TestVisualNovelWriteExclusiveNeverOverwrites(t *testing.T) {
	path := filepath.Join(t.TempDir(), "owned.js")
	if err := visualNovelWriteExclusive(path, []byte("first"), 0600); err != nil { t.Fatal(err) }
	if err := visualNovelWriteExclusive(path, []byte("second"), 0600); err == nil { t.Fatal("overwrite unexpectedly allowed") }
	got, err := os.ReadFile(path); if err != nil { t.Fatal(err) }
	if string(got) != "first" { t.Fatalf("existing file changed: %q", got) }
}

func TestVisualNovelSHA256Stable(t *testing.T) {
	if got := visualNovelSHA256([]byte("abc")); got != "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" {
		t.Fatalf("unexpected digest: %s", got)
	}
}

func TestVisualNovelInstallAndRestoreRoundTrip(t *testing.T) {
	root := t.TempDir()
	original := []byte(`<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body>game</body></html>`)
	if err := os.MkdirAll(filepath.Join(root,"data"),0700); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),original,0600); err != nil { t.Fatal(err) }
	bridge := []byte(`(function (root) { "use strict"; var schema="ia-visual-novel-live-v1"; })(window);`)
	if err := visualNovelInstallSidecar(root,bridge); err != nil { t.Fatal(err) }
	installed,err := os.ReadFile(filepath.Join(root,"index.html")); if err != nil { t.Fatal(err) }
	if !strings.Contains(string(installed),visualNovelScriptTag) { t.Fatal("loader missing bridge tag") }
	if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
	restored,err := os.ReadFile(filepath.Join(root,"index.html")); if err != nil { t.Fatal(err) }
	if string(restored)!=string(original) { t.Fatal("original loader not restored byte-for-byte") }
	if _,err := os.Lstat(filepath.Join(root,visualNovelReceiptName)); !os.IsNotExist(err) { t.Fatal("receipt still exists after restore") }
}

func TestVisualNovelRestoreRefusesModifiedLoader(t *testing.T) {
	root := t.TempDir()
	original := []byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>x</body></html>`)
	if err := os.MkdirAll(filepath.Join(root,"data"),0700); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),original,0600); err != nil { t.Fatal(err) }
	bridge := []byte(`(function (root) { "use strict"; var schema="ia-visual-novel-live-v1"; })(window);`)
	if err := visualNovelInstallSidecar(root,bridge); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),[]byte("user edit"),0600); err != nil { t.Fatal(err) }
	if err := visualNovelRestoreSidecar(root); err == nil { t.Fatal("restore overwrote user-modified loader") }
	got,_ := os.ReadFile(filepath.Join(root,"index.html"))
	if string(got)!="user edit" { t.Fatal("modified loader was overwritten") }
}

func TestVisualNovelExtractWorkerAssetsChecksPinsAndDoesNotOverwrite(t *testing.T) {
	root := t.TempDir()
	worker := append([]byte("MZ"), make([]byte, 2048)...)
	assets := map[string][]byte{"IATraductora.exe":worker}
	manifest := map[string]string{}
	models := []string{
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm","models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json","models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json","models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm","models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json","models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json","models/opus_en_es/OPUS_LICENSE.txt",
	}
	for i,name := range models { assets[name]=[]byte{byte(i+1),byte(i+2),byte(i+3)}; manifest[name]=visualNovelSHA256(assets[name]) }
	engine,err:=visualNovelExtractWorkerAssets(root,assets,manifest)
	if err!=nil { t.Fatal(err) }
	for _,name:=range append([]string{"IATraductora.exe"},models...) {
		if _,err:=os.Stat(filepath.Join(engine,filepath.FromSlash(name)));err!=nil { t.Fatalf("missing %s: %v",name,err) }
	}
	if _,err:=visualNovelExtractWorkerAssets(root,assets,manifest);err==nil { t.Fatal("existing engine directory overwritten") }
}
func TestVisualNovelExtractWorkerAssetsRejectsBadModelHash(t *testing.T) {
	root:=t.TempDir()
	assets:=map[string][]byte{"IATraductora.exe":append([]byte("MZ"),make([]byte,2048)...)}
	manifest:=map[string]string{}
	models:=[]string{"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm","models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm"}
	for _,name:=range models { assets[name]=[]byte("model"); manifest[name]=strings.Repeat("0",64) }
	if _,err:=visualNovelExtractWorkerAssets(root,assets,manifest);err==nil { t.Fatal("bad model hash accepted") }
	if _,err:=os.Stat(filepath.Join(root,"IA Traductora",".local","VisualNovel","engine"));!os.IsNotExist(err){t.Fatal("partial engine directory remains")}
}

func TestVisualNovelAssetsFromPackageRequiresManifestPins(t *testing.T) {
	var buf bytes.Buffer
	zw:=zip.NewWriter(&buf)
	assets:=map[string][]byte{
		"IATraductora.exe":append([]byte("MZ"),make([]byte,2048)...),
		"models/opus_ja_es/model.bin":[]byte("ja-model"),
		"models/opus_ja_es/source.spm":[]byte("ja-source"),
		"models/opus_ja_es/target.spm":[]byte("ja-target"),
		"models/opus_ja_es/config.json": []byte("{}"),
		"models/opus_ja_es/shared_vocabulary.json": []byte("{}"),
		"models/opus_ja_es/source_vocabulary.json": []byte("{}"),
		"models/opus_ja_es/target_vocabulary.json": []byte("{}"),
		"models/opus_ja_es/OPUS_LICENSE.txt": []byte("license"),
		"models/opus_en_es/model.bin":[]byte("en-model"),
		"models/opus_en_es/source.spm":[]byte("en-source"),
		"models/opus_en_es/target.spm":[]byte("en-target"),
		"models/opus_en_es/config.json": []byte("{}"),
		"models/opus_en_es/shared_vocabulary.json": []byte("{}"),
		"models/opus_en_es/source_vocabulary.json": []byte("{}"),
		"models/opus_en_es/target_vocabulary.json": []byte("{}"),
		"models/opus_en_es/OPUS_LICENSE.txt": []byte("license"),
		"visual-novel/visual_novel_live.js":[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`),
	}
	pins:=map[string]string{}
	for name,raw:=range assets {
		w,err:=zw.Create(name);if err!=nil{t.Fatal(err)}
		if _,err=w.Write(raw);err!=nil{t.Fatal(err)}
		pins[name]=visualNovelSHA256(raw)
	}
	if err:=zw.Close();err!=nil{t.Fatal(err)}
	got,bridge,err:=visualNovelAssetsFromPackage(buf.Bytes(),pins)
	if err!=nil{t.Fatal(err)}
	if len(got)!=17||len(bridge)==0{t.Fatalf("incomplete pinned package assets: got %d",len(got))}
	pins["models/opus_en_es/model.bin"]=strings.Repeat("0",64)
	if _,_,err:=visualNovelAssetsFromPackage(buf.Bytes(),pins);err==nil{t.Fatal("mismatched manifest pin accepted")}
}

func TestVisualNovelUsesSingleTranslatorFolderAndRestoresOnlyOwnedFiles(t *testing.T) {
	root:=t.TempDir()
	original:=[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>game</body></html>`)
	if err:=os.MkdirAll(filepath.Join(root,"data"),0700);err!=nil{t.Fatal(err)}
	if err:=os.WriteFile(filepath.Join(root,"index.html"),original,0600);err!=nil{t.Fatal(err)}
	bridge:=[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	if err:=visualNovelInstallSidecar(root,bridge);err!=nil{t.Fatal(err)}
	backup:=filepath.Join(root,filepath.FromSlash(visualNovelBackupRelative))
	if _,err:=os.Stat(backup);err!=nil{t.Fatalf("backup not stored inside IA Traductora: %v",err)}
	if _,err:=os.Stat(filepath.Join(root,"IA Traductora Visual Novel"));!os.IsNotExist(err){t.Fatal("second translator folder was created")}
	shared:=filepath.Join(root,"IA Traductora")
	if err:=os.WriteFile(filepath.Join(shared,"keep.txt"),[]byte("shared engine data"),0600);err!=nil{t.Fatal(err)}
	engine:=filepath.Join(shared,".local","VisualNovel","engine")
	owned:=filepath.Join(engine,"models","opus_ja_es","model.bin")
	if err:=os.MkdirAll(filepath.Dir(owned),0700);err!=nil{t.Fatal(err)}
	ownedBytes:=[]byte("owned model")
	if err:=os.WriteFile(owned,ownedBytes,0600);err!=nil{t.Fatal(err)}
	raw,err:=visualNovelRegularNoLink(filepath.Join(root,visualNovelReceiptName),16<<10);if err!=nil{t.Fatal(err)}
	var receipt visualNovelInstallReceipt
	if err=json.Unmarshal(raw,&receipt);err!=nil{t.Fatal(err)}
	receipt.EngineFiles=map[string]string{"models/opus_ja_es/model.bin":visualNovelSHA256(ownedBytes)}
	encoded,err:=json.Marshal(receipt);if err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(root,visualNovelReceiptName),encoded,0600);err!=nil{t.Fatal(err)}
	foreign:=filepath.Join(root,"data","IATraductora","foreign.txt")
	if err=os.WriteFile(foreign,[]byte("foreign adapter data"),0600);err!=nil{t.Fatal(err)}
	if err=visualNovelRestoreSidecar(root);err!=nil{t.Fatal(err)}
	got,err:=os.ReadFile(filepath.Join(root,"index.html"));if err!=nil{t.Fatal(err)}
	if string(got)!=string(original){t.Fatal("original loader was not restored")}
	if _,err=os.Stat(filepath.Join(shared,"keep.txt"));err!=nil{t.Fatal("shared IA Traductora content was removed")}
	if _,err=os.Stat(foreign);err!=nil{t.Fatal("foreign data/IATraductora file was removed")}
	if _,err=os.Stat(owned);!os.IsNotExist(err){t.Fatal("owned Visual Novel model was not removed")}
	if _,err=os.Stat(filepath.Join(root,"IA Traductora Visual Novel"));!os.IsNotExist(err){t.Fatal("legacy duplicate translator folder remains")}
}

func TestVisualNovelAdoptsAndMigratesPreviousBetaBackup(t *testing.T) {
	root:=t.TempDir()
	original:=[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>game</body></html>`)
	installed,err:=visualNovelInjectLoader(original);if err!=nil{t.Fatal(err)}
	legacy:=filepath.Join(root,filepath.FromSlash(visualNovelLegacyBackupRelative))
	if err=os.MkdirAll(filepath.Dir(legacy),0700);err!=nil{t.Fatal(err)}
	if err=os.WriteFile(legacy,original,0600);err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(root,"index.html"),installed,0600);err!=nil{t.Fatal(err)}
	bridge:=[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	assets:=map[string][]byte{"visual-novel/visual_novel_live.js":bridge}
	manifest:=map[string]string{"visual-novel/visual_novel_live.js":visualNovelSHA256(bridge)}
	installedAlready,err:=visualNovelVerifyOwnedInstall(root,assets,manifest)
	if err!=nil{t.Fatal(err)}
	if !installedAlready{t.Fatal("previous beta installation was not adopted")}
	if err=visualNovelEnsureBridge(root,bridge);err!=nil{t.Fatal(err)}
	bridgePath:=filepath.Join(root,filepath.FromSlash(visualNovelBridgeRelative))
	installedBridge,err:=os.ReadFile(bridgePath);if err!=nil||string(installedBridge)!=string(bridge){t.Fatal("missing beta bridge was not safely restored")}
	if _,err=os.Stat(legacy);!os.IsNotExist(err){t.Fatal("legacy duplicate backup folder was not migrated")}
	newBackup:=filepath.Join(root,filepath.FromSlash(visualNovelBackupRelative))
	backup,err:=os.ReadFile(newBackup);if err!=nil{t.Fatal(err)}
	if string(backup)!=string(original){t.Fatal("migrated backup bytes changed")}
	receiptRaw,err:=os.ReadFile(filepath.Join(root,visualNovelReceiptName));if err!=nil{t.Fatal(err)}
	var receipt visualNovelInstallReceipt
	if err=json.Unmarshal(receiptRaw,&receipt);err!=nil{t.Fatal(err)}
	if receipt.BackupPath!=visualNovelBackupRelative{t.Fatalf("unexpected backup path: %s",receipt.BackupPath)}
	second,err:=visualNovelVerifyOwnedInstall(root,assets,manifest)
	if err!=nil||!second{t.Fatalf("reinstall was not idempotent: %v %v",second,err)}
}

func TestVisualNovelMigratesLegacyBackupWithExistingReceipt(t *testing.T) {
	root:=t.TempDir()
	original:=[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>game</body></html>`)
	installed,err:=visualNovelInjectLoader(original);if err!=nil{t.Fatal(err)}
	legacy:=filepath.Join(root,filepath.FromSlash(visualNovelLegacyBackupRelative))
	if err=os.MkdirAll(filepath.Dir(legacy),0700);err!=nil{t.Fatal(err)}
	if err=os.WriteFile(legacy,original,0600);err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(root,"index.html"),installed,0600);err!=nil{t.Fatal(err)}
	receipt:=visualNovelInstallReceipt{
		OriginalSHA256:visualNovelSHA256(original),
		InstalledSHA256:visualNovelSHA256(installed),
		BackupPath:visualNovelLegacyBackupRelative,
	}
	raw,err:=json.Marshal(receipt);if err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(root,visualNovelReceiptName),raw,0600);err!=nil{t.Fatal(err)}
	bridge:=[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	assets:=map[string][]byte{"visual-novel/visual_novel_live.js":bridge}
	manifest:=map[string]string{"visual-novel/visual_novel_live.js":visualNovelSHA256(bridge)}
	adopted,err:=visualNovelVerifyOwnedInstall(root,assets,manifest)
	if err!=nil||!adopted{t.Fatalf("legacy receipt not adopted: %v %v",adopted,err)}
	if _,err=os.Stat(legacy);!os.IsNotExist(err){t.Fatal("legacy duplicate backup directory remains")}
	newBackup:=filepath.Join(root,filepath.FromSlash(visualNovelBackupRelative))
	copy,err:=os.ReadFile(newBackup);if err!=nil||string(copy)!=string(original){t.Fatal("legacy backup not migrated exactly")}
	updated,err:=os.ReadFile(filepath.Join(root,visualNovelReceiptName));if err!=nil{t.Fatal(err)}
	var got visualNovelInstallReceipt;if err=json.Unmarshal(updated,&got);err!=nil{t.Fatal(err)}
	if got.BackupPath!=visualNovelBackupRelative{t.Fatalf("receipt path not migrated: %s",got.BackupPath)}
}


func TestVisualNovelElectronSidecarInstallRestoreUsesResourcesApp(t *testing.T) {
	root := t.TempDir()
	content := filepath.Join(root, "resources", "app")
	if err := os.MkdirAll(content, 0700); err != nil { t.Fatal(err) }
	original := []byte(`<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body>electron game</body></html>`)
	loader := filepath.Join(content, "index.html")
	if err := os.WriteFile(loader, original, 0600); err != nil { t.Fatal(err) }
	bridge := []byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	if err := visualNovelInstallSidecarAt(root, content, bridge); err != nil { t.Fatal(err) }

	raw, err := visualNovelRegularNoLink(filepath.Join(root, visualNovelReceiptName), 16<<10)
	if err != nil { t.Fatal(err) }
	var receipt visualNovelInstallReceipt
	if err := json.Unmarshal(raw, &receipt); err != nil { t.Fatal(err) }
	if receipt.ContentRoot != "resources/app" { t.Fatalf("wrong content root receipt: %q", receipt.ContentRoot) }
	if _, err := os.Lstat(filepath.Join(root, "index.html")); !os.IsNotExist(err) {
		t.Fatal("Electron installation must not create or patch a root-level index.html")
	}
	installed, err := os.ReadFile(loader)
	if err != nil { t.Fatal(err) }
	if strings.Count(string(installed), visualNovelScriptTag) != 1 {
		t.Fatal("Electron loader did not receive exactly one adapter script")
	}
	if _, err := os.Stat(filepath.Join(content, "data", "IATraductora", "visual_novel_live.js")); err != nil {
		t.Fatalf("Electron bridge was not installed beside resources/app data: %v", err)
	}
	report, err := visualNovelInspectInstall(root)
	if err != nil { t.Fatal(err) }
	if report.Code != "IA_VISUAL_NOVEL_WORKER_NO_INSTALADO" {
		t.Fatalf("status did not inspect Electron content root: %#v", report)
	}
	if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
	restored, err := os.ReadFile(loader)
	if err != nil { t.Fatal(err) }
	if !bytes.Equal(restored, original) { t.Fatal("Electron index.html was not restored byte-for-byte") }
	if _, err := os.Lstat(filepath.Join(content, "data", "IATraductora")); !os.IsNotExist(err) {
		t.Fatal("Electron sidecar was not removed")
	}
	if _, err := os.Lstat(filepath.Join(root, visualNovelReceiptName)); !os.IsNotExist(err) {
		t.Fatal("Electron receipt was not removed")
	}
}
