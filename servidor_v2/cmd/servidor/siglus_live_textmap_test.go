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
	if len(records) < 50 {
		t.Fatalf("expected complete screenshot UI fallback, got %d rows", len(records)-1)
	}
	if len(records[0]) != 4 || records[0][0] != "index" {
		t.Fatal("invalid fallback map header")
	}
	found := map[string]bool{}
	for _, row := range records[1:] {
		if len(row) != 4 || row[1] != "3" {
			t.Fatalf("fallback UI row must be a four-column type-3 row: %#v", row)
		}
		original, ok := siglusCSVUnescape(row[2])
		if !ok || original == "" || row[2] != row[3] {
			t.Fatalf("invalid original UI fallback: %#v", row)
		}
		if found[original] {
			t.Fatalf("duplicate fallback UI row %q", original)
		}
		found[original] = true
	}
	want := []string{
		"Use something she likes",
		"Use something she dislikes",
		"Invert movement direction",
		"Controls",
		"Move map",
		"Location",
		"Events",
		"Enable/disable scroll inertia",
		"Toggle the onscreen movement arrows on and off",
		"Invert the directional buttons' movement direction",
		"AUTOSKIP",
		"HELP",
		"Dragging the map on the phone screen will move it around.",
		"Click on the icon in the destination.",
		"(more detailed instructions can be found by pressing the HELP button on the phone's screen)",
		"Dragging the map on the phone screen will move it around.\nClick on the icon in the destination.\n(more detailed instructions can be found by pressing the HELP button on the phone's screen)",
		"Click on the icons to choose your destination",
		"I thought my pockets were full of happiness,",
		"That only made sense; I made no effort",
	}
	for _, expected := range want {
		if !found[expected] {
			t.Fatalf("missing screenshot UI fallback %q", expected)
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
