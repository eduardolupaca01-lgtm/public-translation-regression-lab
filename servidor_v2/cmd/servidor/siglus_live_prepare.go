package main

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

func siglusFindFirstSceneDat(root string) (string, error) {
	selected := ""
	var selectedSize int64 = -1
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return errors.New("IA_SIGLUS_DAT_ENUMERACION_FALLO")
		}
		if entry.IsDir() || !strings.EqualFold(filepath.Ext(entry.Name()), ".dat") {
			return nil
		}
		base := strings.ToLower(entry.Name())
		if base == "gameexe.dat" || base == "暗号.dat" || base == "key.dat" {
			return nil
		}
		info, statErr := os.Lstat(path)
		if statErr != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_SIGLUS_DAT_ARCHIVO_INVALIDO")
		}
		if selected == "" || info.Size() < selectedSize {
			selected = path
			selectedSize = info.Size()
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	if selected == "" {
		return "", errors.New("IA_SIGLUS_ESCENA_DAT_NO_ENCONTRADA")
	}
	return selected, nil
}

// Probe only the text-map export needed by the translator. The old full
// round-trip test compiled and payload-compared the entire PCK for every
// profile, which is unnecessary for reading strings and can be very slow.
func siglusProbeTextMapProfile(ctx context.Context, cli, workDir, sampleDat, engineEXE string) (int, error) {
	profiles := []int{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}
	csvPath := sampleDat + ".csv"
	for _, profile := range profiles {
		if ctx.Err() != nil {
			return -1, ctx.Err()
		}
		if info, statErr := os.Lstat(csvPath); statErr == nil {
			if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
				return -1, errors.New("IA_SIGLUS_MAPA_CSV_INVALIDO")
			}
			if removeErr := os.Remove(csvPath); removeErr != nil {
				return -1, errors.New("IA_SIGLUS_MAPA_CSV_LIMPIEZA_FALLO")
			}
		} else if !os.IsNotExist(statErr) {
			return -1, errors.New("IA_SIGLUS_MAPA_CSV_NO_INSPECCIONABLE")
		}
		_, probeErr := siglusRunTool(ctx, cli, workDir,
			"--const-profile", strconv.Itoa(profile), "-m", sampleDat,
			"--angou", engineEXE)
		if probeErr != nil {
			_ = os.Remove(csvPath)
			continue
		}
		records, readErr := siglusReadCSV(csvPath)
		if readErr == nil && len(records) > 0 {
			return profile, nil
		}
		_ = os.Remove(csvPath)
	}
	if ctx.Err() != nil {
		return -1, ctx.Err()
	}
	return -1, errors.New("IA_SIGLUS_TEXTMAP_PROFILE_NOT_FOUND")
}
