package main

import (
	"image"
	"image/color"
	"image/png"
	"os"
	"path/filepath"
	"runtime"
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
	if !targetChanged(20, 0) || !targetChanged(24, 0) || targetChanged(103, 0) {
		t.Fatal("only selection changes should invalidate the probe here")
	}
}

func TestSetupControls(t *testing.T) {
	var d customDraw
	if unsafe.Offsetof(d.stage) != 24 || unsafe.Offsetof(d.dc) != 32 || unsafe.Offsetof(d.state) != 64 {
		t.Fatal("unexpected Windows x64 custom draw layout")
	}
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

// Create the real window in both languages at common scales. Nothing is launched.
func TestWindowLayout(t *testing.T) {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	oldLanguage, oldHost := korean, host
	defer func() { korean, host = oldLanguage, oldHost }()
	host = "workspace.example.org"
	instance := register()
	if instance == 0 {
		t.Fatal("window class")
	}
	for _, korean = range []bool{true, false} {
		if !open(instance) {
			t.Fatal("window")
		}
		enable(1)
		call("SetFocus", places[0])
		if chosen(places[:]) != unset || selectedPlace != unset || call("IsWindowEnabled", test) != 0 {
			t.Fatal("focus chose a location")
		}
		call("SendMessageW", places[2], 0xf5, 0, 0)
		if selectedPlace != 2 || read(fields[1]) != "" || call("IsWindowEnabled", test) == 0 || call("IsWindowEnabled", fields[5]) != 0 {
			t.Fatal("Docker selection")
		}
		set(fields[2], "demo")
		call("SendMessageW", places[2], 0xf5, 0, 0)
		if read(fields[2]) != "demo" {
			t.Fatal("selecting the same location cleared the form")
		}
		tested = true
		call("SendMessageW", engines[1], 0xf5, 0, 0)
		call("SendMessageW", places[0], 0xf5, 0, 0)
		if tested || selectedEngine != 1 || read(fields[1]) != "3306" || read(fields[2]) != "" {
			t.Fatal("target change kept the previous probe")
		}
		for i, a := range items {
			for _, b := range items[i+1:] {
				if a.area.x < b.area.x+b.area.w && b.area.x < a.area.x+a.area.w && a.area.y < b.area.y+b.area.h && b.area.y < a.area.y+a.area.h {
					t.Fatalf("overlap: %q and %q", read(a.handle), read(b.handle))
				}
			}
		}
		for _, dpi := range []int{96, 144, 192} {
			rescale(dpi, 0)
			dc := call("GetDC", win)
			fits := func(text string, font, w, h int) {
				old := draw("SelectObject", dc, fonts[font])
				r := rect{right: int32(px(w))}
				p := ptr(text)
				call("DrawTextW", dc, uintptr(unsafe.Pointer(p)), ^uintptr(0), uintptr(unsafe.Pointer(&r)), 0xc10)
				draw("SelectObject", dc, old)
				if int(r.right) > px(w) || int(r.bottom) > px(h) {
					t.Errorf("%d dpi: %q needs %dx%d in %dx%d", dpi, text, r.right, r.bottom, px(w), px(h))
				}
			}
			for _, action := range []uintptr{100, 101, 102, 103} {
				for code := uintptr(0); code <= 21; code++ {
					_, text := outcome(action, code)
					if text == "" {
						t.Fatal("missing status text")
					}
					fits(wrap(text), small, statusWidth, statusPanel.h-14)
				}
			}
			fits(tr("Stop monitoring", "모니터링 중지"), strong, 120, 36)
			for _, it := range items {
				if it.handle != status {
					fits(read(it.handle), it.font, it.area.w, it.area.h)
				}
			}
			call("ReleaseDC", win, dc)
		}
		shot, client := capture(t)
		// The choices must be painted as cards, not as the default radio buttons.
		inside := func(b box) color.RGBA {
			return shot.RGBAAt(int(client.left)+px(b.x+b.w-12), int(client.top)+px(b.y+b.h/2))
		}
		for i, want := range []uint32{colors.field, colors.tint} {
			got := inside(box{28 + 276*i, 173, 268, 28})
			if want != (uint32(got.R)<<16 | uint32(got.G)<<8 | uint32(got.B)) {
				t.Errorf("engine card %d painted %v, want %06x", i, got, want)
			}
		}
		if folder := os.Getenv("DIP_UI_IMAGES"); folder != "" {
			save(t, filepath.Join(folder, tr("setup-en.png", "setup-ko.png")), shot)
		}
		call("DestroyWindow", win)
	}
}

// Image of the synthetic window and where its client area starts in it.
func capture(t *testing.T) (*image.RGBA, struct{ left, top int32 }) {
	w, h := rescale(96, 0)
	call("SetWindowPos", win, 0, 0, 0, uintptr(w), uintptr(h), 0x14)
	call("ShowWindow", win, 5)
	call("UpdateWindow", win)
	call("RedrawWindow", win, 0, 0, 0x181)
	screen := call("GetDC", 0)
	dc := draw("CreateCompatibleDC", screen)
	bitmap := draw("CreateCompatibleBitmap", screen, uintptr(w), uintptr(h))
	draw("SelectObject", dc, bitmap)
	call("PrintWindow", win, dc, 2)
	out := image.NewRGBA(image.Rect(0, 0, w, h))
	header := struct {
		size          uint32
		width, height int32
		planes, bits  uint16
		rest          [6]uint32
	}{size: 40, width: int32(w), height: int32(-h), planes: 1, bits: 32}
	draw("GetDIBits", dc, bitmap, 0, uintptr(h), uintptr(unsafe.Pointer(&out.Pix[0])), uintptr(unsafe.Pointer(&header)), 0)
	for i := 0; i < len(out.Pix); i += 4 {
		out.Pix[i], out.Pix[i+2], out.Pix[i+3] = out.Pix[i+2], out.Pix[i], 255
	}
	var client struct{ left, top int32 }
	var frame rect
	call("ClientToScreen", win, uintptr(unsafe.Pointer(&client)))
	call("GetWindowRect", win, uintptr(unsafe.Pointer(&frame)))
	client.left -= frame.left
	client.top -= frame.top
	return out, client
}

func save(t *testing.T, path string, out *image.RGBA) {
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	if err = png.Encode(file, out); err != nil {
		t.Fatal(err)
	}
}
