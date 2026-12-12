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

var siglusLiveWarmBudget = 25 * time.Second

// siglusWarmLiveCache installs the owned LIVE sidecar beside the original
// game and prepares only its per-game user-cache translation memory. It
// extracts and reads original Scene*.pck files into a disposable cache
// workspace; it never applies, repacks or publishes a PCK or replaces the EXE.
func siglusWarmLiveCache(engineEXE string, pkg *packageReader, progress func(string)) (
	cacheRoot string, translated, rejected int, timedOut bool, err error,
) {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return "", 0, 0, false, err
	}
	if err = siglusInstallLive(engineEXE, pkg); err != nil {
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
	return cacheRoot, translated, rejected, false, nil
}
