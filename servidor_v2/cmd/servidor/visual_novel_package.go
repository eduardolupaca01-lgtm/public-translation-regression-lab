package main

import (
	"errors"
	"os"
	"path/filepath"
)

// visualNovelInstallPackage consumes only the authenticated package reader.
// It verifies all assets before touching the game, installs the adapter,
// then extracts worker/models into a fresh engine directory. Any later error
// triggers hash-verified rollback of the loader and sidecar.
func visualNovelInstallPackage(gameRoot string, pkg *packageReader) error {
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
	bridge:=assets["visual-novel/visual_novel_live.js"]
	if len(bridge)==0 { return errors.New("IA_VISUAL_NOVEL_BRIDGE_ASSET_MISSING") }
	if err:=visualNovelInstallSidecar(gameRoot,bridge);err!=nil{return err}
	engine,err:=visualNovelExtractWorkerAssets(gameRoot,assets,pkg.manifest.Files)
	if err!=nil {
		_ = visualNovelRestoreSidecar(gameRoot)
		return err
	}
	// Confirm the isolated runtime is complete before returning installation success.
	for _,name:=range append([]string{"IATraductora.exe"},
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm") {
		if st,e:=os.Lstat(filepath.Join(engine,filepath.FromSlash(name)));e!=nil || !st.Mode().IsRegular() || st.Mode()&os.ModeSymlink!=0 || st.Size()==0 {
			_ = os.RemoveAll(engine)
			_ = visualNovelRestoreSidecar(gameRoot)
			return errors.New("IA_VISUAL_NOVEL_INSTALL_VERIFY_FAILED")
		}
	}
	return nil
}
