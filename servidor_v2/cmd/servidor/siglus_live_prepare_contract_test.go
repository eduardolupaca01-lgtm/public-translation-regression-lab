package main

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

type packageReader struct{}
type siglusDetection struct {
	Root      string
	EngineEXE string
	ScenePCKs []string
}

var (
	fixtureCacheRoot string
	fixtureWorkRoot  string
	fixtureToolArgs  [][]string
	fixtureWarm      func(context.Context) (int, int, error)
)

func siglusDetectEngine(engine string) (siglusDetection, error) {
	return siglusDetection{
		Root: fixtureWorkRoot, EngineEXE: engine,
		ScenePCKs: []string{filepath.Join(fixtureWorkRoot, "Scene.pck")},
	}, nil
}

func siglusEnsureRuntime(*packageReader) (string, string, error) {
	return "worker.exe", "siglus-ssu.exe", nil
}

func siglusCacheRoot(siglusDetection) (string, error) {
	if err := os.MkdirAll(fixtureCacheRoot, 0700); err != nil {
		return "", err
	}
	return fixtureCacheRoot, nil
}

func siglusDetectProfile(context.Context, string, string, string) (int, error) {
	return 3, nil
}

func siglusRunTool(_ context.Context, _ string, _ string, args ...string) (string, error) {
	fixtureToolArgs = append(fixtureToolArgs, append([]string(nil), args...))
	if len(args) >= 3 && args[0] == "-x" {
		extract := filepath.Join(args[2], "scene-extract")
		if err := os.MkdirAll(extract, 0700); err != nil {
			return "", err
		}
		if err := os.WriteFile(filepath.Join(extract, "Scene.dat"), []byte("fixture"), 0600); err != nil {
			return "", err
		}
	}
	return "", nil
}

func siglusFindExtractDir(parent string) (string, error) {
	return filepath.Join(parent, "scene-extract"), nil
}

func siglusCountDatFiles(string) (int, error) { return 1, nil }

func siglusTranslateMaps(ctx context.Context, _, _, _ string, _ func(string)) (int, int, error) {
	if fixtureWarm != nil {
		return fixtureWarm(ctx)
	}
	return 2, 1, nil
}

func setupSiglusWarmFixture(t *testing.T) {
	t.Helper()
	fixtureWorkRoot = t.TempDir()
	fixtureCacheRoot = filepath.Join(t.TempDir(), "cache")
	fixtureToolArgs = nil
	fixtureWarm = nil
	if err := os.WriteFile(filepath.Join(fixtureWorkRoot, "Scene.pck"), []byte("read-only fixture"), 0600); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		fixtureToolArgs = nil
		fixtureWarm = nil
		siglusLiveWarmBudget = 25 * time.Second
	})
}

func TestSiglusLiveWarmCacheUsesReadOnlyExtractionAndSharedMemory(t *testing.T) {
	setupSiglusWarmFixture(t)
	cache, translated, rejected, timedOut, err := siglusWarmLiveCache(
		filepath.Join(fixtureWorkRoot, "SiglusEngine.exe"), &packageReader{}, nil,
	)
	if err != nil {
		t.Fatal(err)
	}
	if cache != fixtureCacheRoot || translated != 2 || rejected != 1 || timedOut {
		t.Fatalf("unexpected prewarm result: cache=%q translated=%d rejected=%d timedOut=%v",
			cache, translated, rejected, timedOut)
	}
	if len(fixtureToolArgs) != 2 || fixtureToolArgs[0][0] != "-x" ||
		fixtureToolArgs[1][0] != "--const-profile" {
		t.Fatalf("unexpected extraction/export commands: %#v", fixtureToolArgs)
	}
	for _, args := range fixtureToolArgs {
		joined := strings.Join(args, " ")
		if strings.Contains(joined, "--apply") || strings.Contains(joined, "--dat-repack") ||
            strings.Contains(joined, " -c ") || strings.HasPrefix(joined, "-c ") {
			t.Fatalf("prewarm attempted to mutate or repack the game: %#v", args)
		}
	}
	if _, err := os.Stat(filepath.Join(fixtureWorkRoot, "Scene.pck")); err != nil {
		t.Fatalf("original Scene.pck disappeared: %v", err)
	}
}

func TestSiglusLiveWarmCacheReturnsPartialMemoryAt25SecondGate(t *testing.T) {
	setupSiglusWarmFixture(t)
	siglusLiveWarmBudget = 500 * time.Millisecond
	fixtureWarm = func(ctx context.Context) (int, int, error) {
		<-ctx.Done()
		return 1, 0, ctx.Err()
	}
	cache, translated, rejected, timedOut, err := siglusWarmLiveCache(
		filepath.Join(fixtureWorkRoot, "SiglusEngine.exe"), &packageReader{}, nil,
	)
	if err != nil {
		t.Fatal(err)
	}
	if cache != fixtureCacheRoot || translated != 1 || rejected != 0 || !timedOut {
		t.Fatalf("partial warm cache not preserved: cache=%q translated=%d rejected=%d timedOut=%v",
			cache, translated, rejected, timedOut)
	}
}
