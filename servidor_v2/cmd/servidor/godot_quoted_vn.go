package main

import (
	"strings"
	"unicode/utf8"
)

func godotQuotedVNClosedLine(line string) bool {
	line = strings.TrimSpace(line)
	if len(line) < 2 || line[len(line)-1] != '"' {
		return false
	}
	backslashes := 0
	for i := len(line) - 2; i >= 0 && line[i] == '\\'; i-- {
		backslashes++
	}
	return backslashes%2 == 0
}

func godotQuotedVNCandidate(raw string) bool {
	if !utf8.ValidString(raw) || strings.ContainsRune(raw, 0) {
		return false
	}
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r\n", "\n"), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") || strings.HasPrefix(line, "@") {
			continue
		}
		return strings.HasPrefix(line, "\"")
	}
	return false
}

// godotQuotedVN reads only complete, quoted visual-novel records. A speaker
// prefix is separated from its dialogue; comments and known @ directives are
// ignored. Any foreign code or incomplete quote rejects the whole resource.
func godotQuotedVN(raw string) (values []string, names []string, ok bool) {
	if !utf8.ValidString(raw) || strings.ContainsRune(raw, 0) ||
		!strings.HasSuffix(raw, "\n") {
		return nil, nil, false
	}
	normalized := strings.ReplaceAll(raw, "\r\n", "\n")
	if strings.ContainsRune(normalized, '\r') {
		return nil, nil, false
	}

	lines := strings.Split(strings.TrimSuffix(normalized, "\n"), "\n")
	var record strings.Builder
	inRecord := false
	values = make([]string, 0, len(lines))
	names = make([]string, 0, len(lines)/2)

	finish := func() bool {
		quoted := record.String()
		if len(quoted) < 2 || quoted[0] != '"' || quoted[len(quoted)-1] != '"' {
			return false
		}
		body := quoted[1 : len(quoted)-1]
		body = strings.ReplaceAll(body, "\\\"", "\"")
		body = strings.ReplaceAll(body, "\\\\", "\\")
		parts := strings.Split(body, "\n")
		if len(parts) == 0 {
			return false
		}
		first := strings.TrimSpace(parts[0])
		colon := strings.IndexByte(first, ':')
		if colon <= 0 {
			return false
		}
		speaker := strings.TrimSpace(first[:colon])
		if speaker == "" || strings.ContainsAny(speaker, "\"\r\n") ||
			utf8.RuneCountInString(speaker) > 64 {
			return false
		}
		message := make([]string, 0, len(parts))
		if text := strings.TrimSpace(first[colon+1:]); text != "" {
			message = append(message, text)
		}
		for _, line := range parts[1:] {
			if line = strings.TrimSpace(line); line != "" {
				message = append(message, line)
			}
		}
		if len(message) == 0 {
			return false
		}
		names = append(names, speaker)
		values = append(values, speaker)
		values = append(values, message...)
		return true
	}

	for _, line := range lines {
		trimmed := strings.TrimSpace(line)
		if !inRecord {
			if trimmed == "" || strings.HasPrefix(trimmed, "#") || strings.HasPrefix(trimmed, "@") {
				continue
			}
			if !strings.HasPrefix(trimmed, "\"") {
				return nil, nil, false
			}
			record.Reset()
			record.WriteString(trimmed)
			inRecord = true
			if godotQuotedVNClosedLine(trimmed) {
				if !finish() {
					return nil, nil, false
				}
				inRecord = false
			}
			continue
		}

		record.WriteByte('\n')
		record.WriteString(trimmed)
		if godotQuotedVNClosedLine(trimmed) {
			if !finish() {
				return nil, nil, false
			}
			inRecord = false
		}
	}
	if inRecord || len(names) == 0 {
		return nil, nil, false
	}
	return values, names, true
}
