package main

import (
	"strings"
	"testing"
)

func TestSiglusMapRecordIncludesTypeThreeChoiceAndInterfaceText(t *testing.T) {
	for _, text := range []string{
		"Use something she likes",
		"Use something she dislikes",
		"Forest",
		"NEW OBJECTIVE",
		"Localiza la fuente de la voz.",
	} {
		row := []string{"42", "3", siglusCSVEscape(text), siglusCSVEscape(text)}
		original, eligible, tooLong := siglusMapRecordText(row)
		if !eligible || tooLong || original != text {
			t.Fatalf("type-3 text %q was not accepted: original=%q eligible=%v tooLong=%v",
				text, original, eligible, tooLong)
		}
	}
}

func TestSiglusMapRecordStillAcceptsDialogueAndSpeakerKinds(t *testing.T) {
	for _, kind := range []string{"1", "2"} {
		row := []string{"7", kind, "こんにちは", "こんにちは"}
		original, eligible, tooLong := siglusMapRecordText(row)
		if !eligible || tooLong || original != "こんにちは" {
			t.Fatalf("kind %s should remain eligible: %q %v %v", kind, original, eligible, tooLong)
		}
	}
}

func TestSiglusMapRecordDoesNotOverwriteTranslatedOrUnknownRows(t *testing.T) {
	cases := [][]string{
		{"1", "3", "Use something she likes", "Usa algo que le guste"},
		{"2", "4", "Internal command", "Internal command"},
		{"3"},
	}
	for _, row := range cases {
		if _, eligible, tooLong := siglusMapRecordText(row); eligible || tooLong {
			t.Fatalf("ineligible row was accepted: %#v", row)
		}
	}
}

func TestSiglusMapRecordRejectsOversizedTypeThreeText(t *testing.T) {
	long := strings.Repeat("A", 100001)
	row := []string{"99", "3", long, long}
	if _, eligible, tooLong := siglusMapRecordText(row); eligible || !tooLong {
		t.Fatalf("oversized type-3 text must be rejected safely: eligible=%v tooLong=%v", eligible, tooLong)
	}
}
