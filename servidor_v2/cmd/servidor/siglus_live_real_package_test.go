package main

import (
	"os"
	"testing"
)

// TestSiglusLiveRealPackageAssets runs in the full Windows packaging workflow
// after pack.py creates the actual Servidor.exe. It verifies that the real
// package contains the complete OPUS + Siglus CLI + native x86 live runtime.
func TestSiglusLiveRealPackageAssets(t *testing.T) {
	filename := os.Getenv("IA_SIGLUS_REAL_PACKAGE")
	if filename == "" {
		t.Skip("real Servidor.exe package not supplied")
	}
	if !ordinary(filename) {
		t.Fatal("real Servidor.exe package is missing or not a regular file")
	}
	pkg, err := readPackage(filename)
	if err != nil {
		t.Fatal(err)
	}
	defer pkg.Close()

	names, hashes, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		t.Fatal(err)
	}
	if len(fingerprint) != 64 || len(names) < 15 {
		t.Fatalf("incomplete SIGLUS LIVE package manifest: files=%d fingerprint=%q", len(names), fingerprint)
	}
	for _, name := range []string{
		siglusPackageWorker,
		siglusPackageCLI,
		siglusPackageLiveProbe,
		siglusPackageLiveHook,
		siglusPackageLiveLicense,
		"models/opus_ja_es/model.bin",
		"models/opus_en_es/model.bin",
	} {
		if pkg.files[name] == nil || !siglusLiveValidSHA(hashes[name]) {
			t.Fatalf("real package is missing a verified SIGLUS asset: %s", name)
		}
	}
	t.Log("IA_SIGLUS_REAL_PACKAGE_OPUS_WORKER_CLI_AND_X86_LIVE_ASSETS_PASS")
}
