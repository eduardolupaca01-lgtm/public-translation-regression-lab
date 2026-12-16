//go:build windows

package main

import (
	"encoding/csv"
	"errors"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
)

func siglusConfigureCommand(command *exec.Cmd) {
	command.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: 0x08000000, // CREATE_NO_WINDOW
	}
}

// tasklist reports process image names rather than paths. A same-name process
// is treated as a conflict so install/restore never races a running game.
func siglusEnsureGameClosed(engineEXE string) error {
	name := filepath.Base(engineEXE)
	output, err := exec.Command(
		"tasklist", "/FI", "IMAGENAME eq "+name, "/FO", "CSV", "/NH",
	).Output()
	if err != nil {
		return errors.New("IA_SIGLUS_PROCESO_NO_VERIFICABLE")
	}
	for _, line := range strings.Split(string(output), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(strings.ToUpper(line), "INFO:") {
			continue
		}
		record, parseErr := csv.NewReader(strings.NewReader(line)).Read()
		if parseErr == nil && len(record) > 0 && strings.EqualFold(record[0], name) {
			return errors.New("IA_SIGLUS_JUEGO_EN_EJECUCION")
		}
	}
	return nil
}
