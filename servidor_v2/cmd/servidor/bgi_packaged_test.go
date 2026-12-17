package main

import (
	"os"
	"testing"
)

func TestBGIPackagedAssets(t *testing.T) {
	path := os.Getenv("IA_BGI_PACKAGE")
	if path == "" {
		t.Skip("requires the integrated Windows package")
	}
	pkg, err := readPackage(path)
	if err != nil {
		t.Fatal(err)
	}
	defer pkg.Close()
	assets, launcher, hook, err := bgiPackageAssets(pkg)
	if err != nil {
		t.Fatal(err)
	}
	if len(assets) != len(bgiModelAssets) {
		t.Fatalf("expected %d BGI worker/model assets, got %d", len(bgiModelAssets), len(assets))
	}
	if len(launcher) < 1024 || len(hook) < 1024 || !bgiX86PE(launcher) || !bgiX86PE(hook) {
		t.Fatal("BGI IA.exe and bgi_live.dll must be complete x86 PE32 assets")
	}
}
