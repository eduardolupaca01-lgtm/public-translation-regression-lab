package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

var siglusLiveWarmBudget = 30 * time.Minute
var siglusLiveProfileProbeBudget = 60 * time.Second

// These exact UI labels were confirmed in the user's Rewrite+ screenshots.
// Seed them before scene scanning so every visible map control and choice is
// available even when a scene profile is not yet confirmed.
func siglusLiveFallbackUIRecords() [][]string {
	records := [][]string{{"index", "kind", "original", "replacement"}}
	texts := []string{
		"Use something she likes",
		"Use something she dislikes",
		"Invert movement direction",
		"Enable/disable scroll inertia",
		"Enable/disable scroll inertia.",
		"Controls",
		"Move map",
		"Location",
		"Events",
		"SCALE",
		"Scale",
		"Change map display size",
		"FLICK",
		"Flick",
		"Toggle scroll inertia when dragging the map",
		"ARROW",
		"Arrow",
		"Toggle the onscreen movement arrows on and off",
		"KEY",
		"Key",
		"Invert the directional buttons' movement direction",
		"AUTOSKIP",
		"Autoskip",
		"Automatically advance to the next important destination in the story",
		"HELP",
		"Help",
		"Enables skipping while the message skip feature is turned on",
		"Dragging the map on the phone screen will move it around.",
		"Click on the icon in the destination.",
		"(more detailed instructions can be found by pressing the HELP button on the phone's screen)",
		"Dragging the map on the phone screen will move it around.\nClick on the icon in the destination.\n(more detailed instructions can be found by pressing the HELP button on the phone's screen)",
		"Drag the map on the screen, click the onscreen arrows, or use the directional buttons to move the map around",
		"Icons might appear whenever you pass over certain areas; clicking on the icon will trigger an event",
		"Dragging the map on the phone screen will move it around.",
		"Click on the icon in the destination.",
		"(more detailed instructions can be found by pressing the HELP button on the phone's screen)",
		"Click on the icons to choose your destination",
		"Back",
		"Log",
		"Voice",
		"V.Spd",
		"Auto",
		"Skip",
		"A.Skip",
		"Close",
		"Q.Save",
		"Q.Load",
		"Save",
		"Load",
		"Title",
		"Quit",
		"Memories",
		"Config",
		"I thought my pockets were full of happiness,",
		"but it turned out they were empty.",
		"I thought my pockets were full of happiness, but it turned out they were empty.",
		"I thought my pockets were full of happiness,\nbut it turned out they were empty.",
		"That only made sense; I made no effort",
		"to fill them with anything.",
		"That only made sense; I made no effort to fill them with anything.",
		"That only made sense; I made no effort\nto fill them with anything.",
	}
	seen := make(map[string]struct{}, len(texts))
	for index, text := range texts {
		if _, exists := seen[text]; exists {
			continue
		}
		seen[text] = struct{}{}
		escaped := siglusCSVEscape(text)
		records = append(records, []string{strconv.Itoa(index + 1), "3", escaped, escaped})
	}
	return records
}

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

// siglusWarmLiveCache prepares the per-game translation memory for an already
// installed LIVE sidecar. It extracts and reads original Scene*.pck files into
// a disposable cache workspace; it never applies, repacks or publishes a PCK
// or replaces the EXE.

func siglusWarmLiveCache(engineEXE string, pkg *packageReader, progress func(string)) (
	cacheRoot string, translated, rejected int, timedOut bool, err error,
) {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return "", 0, 0, false, err
	}
	worker, cli, _, _, cacheRoot, err := siglusVerifyLiveInstallation(engineEXE, pkg)
	if err != nil {
		return "", 0, 0, false, err
	}
	if err = os.MkdirAll(cacheRoot, 0700); err != nil ||
		vxaceCloneCheckAncestors(cacheRoot) != nil {
		return cacheRoot, 0, 0, false, errors.New("IA_SIGLUS_LIVE_PREWARM_WORK_FAIL")
	}

	ctx, cancel := context.WithTimeout(context.Background(), siglusLiveWarmBudget)
	defer cancel()
	work, err := os.MkdirTemp(cacheRoot, ".siglus-live-prewarm-")
	if err != nil {
		return cacheRoot, 0, 0, false, errors.New("IA_SIGLUS_LIVE_PREWARM_WORK_FAIL")
	}
	defer os.RemoveAll(work)

	// Seed the screenshot-confirmed controls and choices immediately. They are
	// cached before touching a PCK, so even an unsupported scene profile cannot
	// leave these known options waiting for a future OPUS request.
	fallbackDir := filepath.Join(work, "ui-fallback")
	if err = os.Mkdir(fallbackDir, 0700); err != nil {
		return cacheRoot, 0, 0, false,
			errors.New("IA_SIGLUS_LIVE_PREWARM_WORK_FAIL")
	}
	fallbackCSV := filepath.Join(fallbackDir, "live-ui-options.dat.csv")
	if err = siglusWriteCSV(fallbackCSV, siglusLiveFallbackUIRecords()); err != nil {
		return cacheRoot, 0, 0, false, err
	}
	if progress != nil {
		progress("Preparación SIGLUS: guardando primero todas las opciones, controles y etiquetas conocidas.")
	}
	n, bad, fallbackErr := siglusTranslateMaps(ctx, worker, cacheRoot, fallbackDir, progress)
	translated += n
	rejected += bad
	if ctx.Err() != nil {
		return cacheRoot, translated, rejected, true, nil
	}
	if fallbackErr != nil {
		return cacheRoot, translated, rejected, false, fallbackErr
	}

	partial := false
	for index, scene := range detection.ScenePCKs {
		if ctx.Err() != nil {
			partial = true
			break
		}
		name := filepath.Base(scene)
		extractParent := filepath.Join(work, fmt.Sprintf("extract-%02d", index+1))
		if err = os.Mkdir(extractParent, 0700); err != nil {
			return cacheRoot, translated, rejected, false,
				errors.New("IA_SIGLUS_LIVE_PREWARM_EXTRACT_FAIL")
		}
		if progress != nil {
			progress(fmt.Sprintf("Preparación SIGLUS: extrayendo %s sin modificar el paquete original.", name))
		}
		// PCK extraction does not require a compiler profile. Extract first;
		// profile detection is only needed by the subsequent text-map export.
		if _, err = siglusRunTool(ctx, cli, work, "-x", scene, extractParent,
			"--angou", detection.EngineEXE); err != nil {
			if ctx.Err() != nil {
				partial = true
				break
			}
			if progress != nil {
				progress("Preparación SIGLUS parcial: no se pudo extraer " + name + "; se conserva la memoria ya guardada.")
			}
			partial = true
			continue
		}
		extracted, extractErr := siglusFindExtractDir(extractParent)
		if extractErr != nil {
			if progress != nil {
				progress("Preparación SIGLUS parcial: no se encontró la extracción de " + name + ".")
			}
			partial = true
			continue
		}
		datCount, countErr := siglusCountDatFiles(extracted)
		if countErr != nil || datCount == 0 {
			if progress != nil {
				progress("Preparación SIGLUS parcial: " + name + " no contiene escenas DAT exportables.")
			}
			partial = true
			continue
		}
		sampleDat, sampleErr := siglusFindFirstSceneDat(extracted)
		if sampleErr != nil {
			if progress != nil {
				progress("Preparación SIGLUS parcial: no se encontró una escena DAT de prueba en " + name + ".")
			}
			partial = true
			continue
		}

		if progress != nil {
			progress("Preparación SIGLUS: comprobando perfiles mediante exportación DAT ligera de " + filepath.Base(sampleDat) + " (máximo 60 segundos).")
		}
		profileCtx, profileCancel := context.WithTimeout(ctx, siglusLiveProfileProbeBudget)
		type profileResult struct {
			profile int
			err     error
		}
		result := make(chan profileResult, 1)
		go func() {
			profile, profileErr := siglusProbeTextMapProfile(
				profileCtx, cli, work, sampleDat, detection.EngineEXE,
			)
			result <- profileResult{profile: profile, err: profileErr}
		}()
		ticker := time.NewTicker(15 * time.Second)
		var profile int
		var profileErr error
		waiting := true
		for waiting {
			select {
			case completed := <-result:
				profile, profileErr = completed.profile, completed.err
				waiting = false
			case <-ticker.C:
				if progress != nil {
					progress("Preparación SIGLUS: exportación de texto DAT en curso; las opciones conocidas ya están guardadas.")
				}
			case <-profileCtx.Done():
				profileErr = profileCtx.Err()
				waiting = false
			}
		}
		ticker.Stop()
		profileCancel()
		if profileErr != nil {
			if progress != nil {
				progress("Preparación SIGLUS parcial: no se pudo validar el perfil de texto de " +
					name + "; las opciones conocidas permanecen en memoria.")
			}
			partial = true
			continue
		}

		if progress != nil {
			progress(fmt.Sprintf("Preparación SIGLUS: exportando todas las opciones y diálogos de %s con perfil %d.", name, profile))
		}
		if _, mapErr := siglusRunTool(ctx, cli, work,
			"--const-profile", strconv.Itoa(profile), "-m", extracted,
			"--angou", detection.EngineEXE); mapErr != nil {
			if ctx.Err() != nil {
				partial = true
				break
			}
			if progress != nil {
				progress("Preparación SIGLUS parcial: algunos DAT de " + name + " no pudieron exportarse; se traducirán los mapas disponibles.")
			}
			partial = true
		}
	}

	if ctx.Err() != nil {
		return cacheRoot, translated, rejected, true, nil
	}
	// Translate all extracted maps together. siglusTranslateMaps prioritizes
	// every kind-3 option/UI label across all scenes before dialogue and names.
	n, bad, translateErr := siglusTranslateMaps(ctx, worker, cacheRoot, work, progress)
	translated += n
	rejected += bad
	if ctx.Err() != nil {
		return cacheRoot, translated, rejected, true, nil
	}
	if translateErr != nil {
		return cacheRoot, translated, rejected, false, translateErr
	}
	if partial {
		if progress != nil {
			progress("Preparación SIGLUS parcial: algunas escenas no pudieron exportarse; las opciones disponibles y la memoria local se conservaron.")
		}
		return cacheRoot, translated, rejected, true, nil
	}
	return cacheRoot, translated, rejected, false, nil
}
