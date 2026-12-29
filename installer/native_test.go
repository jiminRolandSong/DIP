package main

import (
	"os"
	"path/filepath"
	"testing"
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
