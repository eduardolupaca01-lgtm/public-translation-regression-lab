package main

import (
	"archive/zip"
	"testing"
)

func TestValidateUnityPackageAllowsLegacyPackages(t *testing.T) {
	if err := validateUnityPackage(map[string]*zip.File{}, packageManifest{Files: map[string]string{}}); err != nil {
		t.Fatalf("legacy packages without Unity assets must remain readable: %v", err)
	}
}

func TestValidateUnityPackageRequiresAllThreeAssets(t *testing.T) {
	files := map[string]*zip.File{
		"unity/UnityR1Runtime.exe": &zip.File{},
		"unity/mono/UnityR1.Mono.dll": &zip.File{},
	}
	manifest := packageManifest{Files: map[string]string{
		"unity/UnityR1Runtime.exe": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		"unity/mono/UnityR1.Mono.dll": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
	}}
	if err := validateUnityPackage(files, manifest); err == nil {
		t.Fatal("partial Unity package must be rejected")
	}
}

func TestValidateUnityPackageRequiresManifestHashes(t *testing.T) {
	files := map[string]*zip.File{
		"unity/UnityR1Runtime.exe": &zip.File{},
		"unity/mono/UnityR1.Mono.dll": &zip.File{},
		"unity/il2cpp/UnityR1.IL2CPP.dll": &zip.File{},
	}
	manifest := packageManifest{Files: map[string]string{
		"unity/UnityR1Runtime.exe": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		"unity/mono/UnityR1.Mono.dll": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
		"unity/il2cpp/UnityR1.IL2CPP.dll": "short",
	}}
	if err := validateUnityPackage(files, manifest); err == nil {
		t.Fatal("Unity assets without complete SHA-256 manifest entries must be rejected")
	}
}

func TestValidateUnityPackageAcceptsCompleteR1Assets(t *testing.T) {
	files := map[string]*zip.File{
		"unity/UnityR1Runtime.exe":       &zip.File{},
		"unity/mono/UnityR1.Mono.dll":    &zip.File{},
		"unity/il2cpp/UnityR1.IL2CPP.dll": &zip.File{},
	}
	manifest := packageManifest{Files: map[string]string{
		"unity/UnityR1Runtime.exe":        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		"unity/mono/UnityR1.Mono.dll":     "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
		"unity/il2cpp/UnityR1.IL2CPP.dll": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
	}}
	if err := validateUnityPackage(files, manifest); err != nil {
		t.Fatalf("complete Unity R1 package must be accepted: %v", err)
	}
}
