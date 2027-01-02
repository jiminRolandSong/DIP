package main

import (
	"os"
	"path/filepath"
	"testing"
	"unsafe"
)

func TestNativeRuntime(t *testing.T) {
	home, err := os.MkdirTemp(os.Getenv("LOCALAPPDATA"), "DIP-test-")
	if err != nil {
		t.Fatal(err)
	}
	defer os.RemoveAll(home)
	t.Setenv("LOCALAPPDATA", home)
	for _, location := range []string{"Windows", "Docker"} {
		if status := dispatch([]string{"listen", location, "postgresql", "5432"}, nil); status != 11 && status != 12 {
			t.Fatalf("port check returned %d", status)
		}
		// Unknown profile must reach the bundled Agent, without opening a DB.
		if status := dispatch([]string{"run", location, "postgresql", "absent"}, nil); status != 4 {
			t.Fatalf("%s runtime returned %d", location, status)
		}
	}
	files, err := os.ReadDir(home)
	if err != nil || len(files) != 1 || files[0].Name() != ".dip-desktop" {
		t.Fatal("unexpected runtime residue")
	}
	if _, err = os.Stat(filepath.Join(home, ".dip-desktop", "agent-absent")); !os.IsNotExist(err) {
		t.Fatal("unexpected profile")
	}
}

func TestProbeInvalidation(t *testing.T) {
	for id := uintptr(1); id <= 6; id++ {
		if targetChanged(id, 0x300) != (id != 6) {
			t.Fatalf("unexpected edit handling for %d", id)
		}
	}
	if !targetChanged(20, 1) || !targetChanged(21, 1) || targetChanged(103, 0) {
		t.Fatal("only selection changes should invalidate the probe here")
	}
}

func TestSetupControls(t *testing.T) {
	if unsafe.Sizeof(openFileName{}) != 152 || unsafe.Offsetof(openFileName{}.flags) != 96 {
		t.Fatal("unexpected Windows x64 file dialog layout")
	}
	for _, location := range []uintptr{0, 1, 2} {
		for _, passed := range []bool{false, true} {
			if available(104, location, passed) != (location != 1) {
				t.Fatal("Windows file picker must stay disabled for WSL")
			}
			if available(6, location, passed) != passed || available(100, location, passed) != passed {
				t.Fatal("token and connect must follow the local probe")
			}
			if !available(101, location, passed) || !available(102, location, passed) {
				t.Fatal("resume and test must remain available")
			}
		}
	}
}

func TestExplicitTargetAndLocale(t *testing.T) {
	unset := ^uintptr(0)
	if validTarget(unset, 0) || validTarget(0, unset) || !validTarget(2, 1) {
		t.Fatal("invalid selection guard")
	}
	for _, id := range []uintptr{6, 100, 101, 102, 103, 104} {
		if available(id, unset, true) {
			t.Fatal("no implicit location")
		}
	}
	old := korean
	defer func() { korean = old }()
	korean = true
	if tr("Test", "테스트") != "테스트" {
		t.Fatal("Korean")
	}
	korean = false
	if tr("Test", "테스트") != "Test" {
		t.Fatal("English")
	}
}
