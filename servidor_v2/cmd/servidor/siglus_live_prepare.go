package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"time"
)

var siglusLiveWarmBudget = 10 * time.Minute

// These two type-3 choice labels were supplied from the user's in-game
// screenshot. Seed them even if a particular game build stores them outside
// the extracted Scene*.pck text maps; the render hook can then replace them
// on their first visible draw without waiting for OPUS.
func siglusLiveFallbackChoiceRecords() [][]string {
	records := [][]string{{"index", "kind", "original", "replacement"}}
	for index, text := range []string{
		"Use something she likes",
		"Use something she dislikes",
	} {
		escaped := siglusCSVEscape(text)
		records = append(records, []string{strconv.Itoa(index + 1), "3", escaped, escaped})
	}
	return records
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

	selectedProfile := -1
	for _, scene := range detection.ScenePCKs {
		if ctx.Err() != nil {
			return cacheRoot, translated, rejected, true, nil
		}
		if progress != nil {
			progress("Preparación SIGLUS: verificando el perfil de " + filepath.Base(scene) + ".")
		}
		profile, profileErr := siglusDetectProfile(ctx, cli, work, scene)
		if profileErr != nil {
			if ctx.Err() != nil {
				return cacheRoot, translated, rejected, true, nil
			}
			// Never guess a profile or silently skip a Scene*.pck. The live
			// adapter can still translate on demand without modifying the PCK.
			return cacheRoot, translated, rejected, false, profileErr
		}
		if selectedProfile == -1 {
			selectedProfile = profile
		} else if selectedProfile != profile {
			return cacheRoot, translated, rejected, false,
				errors.New("IA_SIGLUS_PERFILES_DE_ESCENA_INCOMPATIBLES")
		}
	}
	if selectedProfile == -1 {
		if ctx.Err() != nil {
			return cacheRoot, translated, rejected, true, nil
		}
		return cacheRoot, translated, rejected, false,
			errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
	}

	profileArg := strconv.Itoa(selectedProfile)
	for index, scene := range detection.ScenePCKs {
		if ctx.Err() != nil {
			return cacheRoot, translated, rejected, true, nil
		}
		name := filepath.Base(scene)
		extractParent := filepath.Join(work, fmt.Sprintf("extract-%02d", index+1))
		if err = os.Mkdir(extractParent, 0700); err != nil {
			return cacheRoot, translated, rejected, false,
				errors.New("IA_SIGLUS_LIVE_PREWARM_EXTRACT_FAIL")
		}
		if progress != nil {
			progress(fmt.Sprintf("Preparación SIGLUS: leyendo %s sin modificarlo.", name))
		}
		if _, err = siglusRunTool(ctx, cli, work, "-x", scene, extractParent,
			"--angou", detection.EngineEXE); err != nil {
			if ctx.Err() != nil {
				return cacheRoot, translated, rejected, true, nil
			}
			return cacheRoot, translated, rejected, false, err
		}
		extracted, extractErr := siglusFindExtractDir(extractParent)
		if extractErr != nil {
			return cacheRoot, translated, rejected, false, extractErr
		}
		datCount, countErr := siglusCountDatFiles(extracted)
		if countErr != nil || datCount == 0 {
			return cacheRoot, translated, rejected, false,
				errors.New("IA_SIGLUS_ESCENAS_DAT_NO_ENCONTRADAS")
		}
		if _, err = siglusRunTool(ctx, cli, work, "--const-profile", profileArg,
			"-m", extracted, "--angou", detection.EngineEXE); err != nil {
			if ctx.Err() != nil {
				return cacheRoot, translated, rejected, true, nil
			}
			return cacheRoot, translated, rejected, false, err
		}
		n, bad, translateErr := siglusTranslateMaps(ctx, worker, cacheRoot, extracted, progress)
		translated += n
		rejected += bad
		if ctx.Err() != nil {
			// Completed OPUS batches have already been committed to SQLite.
			// The native worker will snapshot those rows on game startup.
			return cacheRoot, translated, rejected, true, nil
		}
		if translateErr != nil {
			return cacheRoot, translated, rejected, false, translateErr
		}
	}

	// Explicitly seed the two screenshot-confirmed selection labels. They are
	// translated through the same worker, quality checks and persistent cache
	// as extracted type-3 choices; this is a temporary CSV, never a game file.
	if ctx.Err() != nil {
		return cacheRoot, translated, rejected, true, nil
	}
	fallbackDir := filepath.Join(work, "ui-fallback")
	if err = os.Mkdir(fallbackDir, 0700); err != nil {
		return cacheRoot, translated, rejected, false,
			errors.New("IA_SIGLUS_LIVE_PREWARM_WORK_FAIL")
	}
	fallbackCSV := filepath.Join(fallbackDir, "live-ui-options.dat.csv")
	if err = siglusWriteCSV(fallbackCSV, siglusLiveFallbackChoiceRecords()); err != nil {
		return cacheRoot, translated, rejected, false, err
	}
	if progress != nil {
		progress("Preparación SIGLUS: asegurando las dos opciones de selección detectadas.")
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
	return cacheRoot, translated, rejected, false, nil
}
