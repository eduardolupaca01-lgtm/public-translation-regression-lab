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

func TestSiglusLiveFallbackUIRecordsSeedScreenshotStrings(t *testing.T) {
	records := siglusLiveFallbackUIRecords()
	want := []string{
		"Use something she likes",
		"Use something she dislikes",
		"Invert movement direction",
		"I thought my pockets were full of happiness,",
		"but it turned out they were empty.",
		"I thought my pockets were full of happiness, but it turned out they were empty.",
		"I thought my pockets were full of happiness,\\nbut it turned out they were empty.",
		"That only made sense; I made no effort",
		"to fill them with anything.",
		"That only made sense; I made no effort to fill them with anything.",
		"That only made sense; I made no effort\\nto fill them with anything.",
	}
	if len(records) != len(want)+1 {
		t.Fatalf("expected header plus %d fallback UI rows, got %d rows", len(want), len(records))
	}
	for index, expected := range want {
		row := records[index+1]
		if len(row) != 4 || row[1] != "3" {
			t.Fatalf("fallback UI row %d must be a four-column type-3 row: %#v", index, row)
		}
		original, eligible, tooLong := siglusMapRecordText(row)
		if !eligible || tooLong || original != expected {
			t.Fatalf("fallback UI row %d was not eligible: %q %v %v", index, original, eligible, tooLong)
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
