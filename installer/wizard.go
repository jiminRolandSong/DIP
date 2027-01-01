// Windows x64 setup for local Windows, Docker Desktop and Ubuntu WSL2.
// No command interpreter, user-provided arguments, logs or temporary Windows files.
package main

import (
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"os/exec"
	"regexp"
	"runtime"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

//go:embed agent.zip
var bundle []byte

//go:embed bootstrap.py
var bootstrap []byte

var host string
var user = syscall.NewLazyDLL("user32.dll")
var kernel = syscall.NewLazyDLL("kernel32.dll")
var win, button, browse, check, status, start, test, engine, location uintptr
var fields [6]uintptr
var busy, tested bool
var stop chan struct{}

const done = 0x8001

func call(name string, args ...uintptr) uintptr {
	result, _, _ := user.NewProc(name).Call(args...)
	return result
}
func ptr(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }
func set(h uintptr, s string) {
	p := ptr(s)
	call("SetWindowTextW", h, uintptr(unsafe.Pointer(p)))
	runtime.KeepAlive(p)
}
func read(h uintptr) string {
	buf := make([]uint16, 4098)
	n := call("GetWindowTextW", h, uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	if n > 4096 {
		return ""
	}
	return syscall.UTF16ToString(buf)
}
func child(class, label string, flags, x, y, w, h, id uintptr) uintptr {
	a, b := ptr(class), ptr(label)
	handle := call("CreateWindowExW", 0, uintptr(unsafe.Pointer(a)), uintptr(unsafe.Pointer(b)), 0x50000000|flags, x, y, w, h, win, id, 0, 0)
	runtime.KeepAlive(a)
	runtime.KeepAlive(b)
	if handle == 0 {
		panic("Window creation failed")
	}
	font, _, _ := syscall.NewLazyDLL("gdi32.dll").NewProc("GetStockObject").Call(17)
	call("SendMessageW", handle, 0x30, font, 1)
	return handle
}
func systemFile(name string) string {
	var dir [261]uint16
	n, _, _ := kernel.NewProc("GetSystemDirectoryW").Call(uintptr(unsafe.Pointer(&dir[0])), uintptr(len(dir)))
	if n == 0 || n >= uintptr(len(dir)) {
		return ""
	}
	return syscall.UTF16ToString(dir[:]) + "\\" + name
}

// OPENFILENAMEW for the Windows x64 common file picker.
type openFileName struct {
	size                           uint32
	owner, instance                uintptr
	filter, custom                 *uint16
	maxCustom, index               uint32
	file                           *uint16
	maxFile                        uint32
	fileTitle                      *uint16
	maxTitle                       uint32
	initial, title                 *uint16
	flags                          uint32
	offset, extension              uint16
	defaultExt                     *uint16
	data, hook, template, reserved uintptr
	reservedFlags, flagsEx         uint32
}

func chooseCA() {
	dll := systemFile("comdlg32.dll")
	if dll == "" {
		set(status, "Enter the local public CA file path manually.")
		return
	}
	var path [4097]uint16
	filter := utf16.Encode([]rune("Public CA certificates (*.pem, *.crt, *.cer)\x00*.pem;*.crt;*.cer\x00All files\x00*.*\x00\x00"))
	dialog := openFileName{
		size: uint32(unsafe.Sizeof(openFileName{})), owner: win,
		filter: &filter[0], index: 1, file: &path[0], maxFile: uint32(len(path)),
		title: ptr("Select a local public PEM certificate"),
		// Explorer, existing file/path, hide read-only, no recent files,
		// no directory changes and no shortcut dereferencing.
		flags: 0x80000 | 0x1000 | 0x800 | 0x4 | 0x2000000 | 0x8 | 0x100000,
	}
	ok, _, _ := syscall.NewLazyDLL(dll).NewProc("GetOpenFileNameW").Call(uintptr(unsafe.Pointer(&dialog)))
	runtime.KeepAlive(dialog)
	if ok != 0 {
		set(fields[3], syscall.UTF16ToString(path[:]))
		call("SetFocus", fields[4])
	}
}

func confirm(text string) bool {
	a, b := ptr(text), ptr("Confirm private workspace")
	result := call("MessageBoxW", win, uintptr(unsafe.Pointer(a)), uintptr(unsafe.Pointer(b)), 0x124)
	runtime.KeepAlive(a)
	runtime.KeepAlive(b)
	return result == 6
}

func execute(cmd *exec.Cmd, cancel <-chan struct{}) int {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	// A pipe kept open by the wizard is the foreground lifetime of a monitor.
	input := cmd.Stdin
	cmd.Stdin = nil
	pipe, err := cmd.StdinPipe()
	if err != nil || cmd.Start() != nil {
		return 1
	}
	if _, err = io.Copy(pipe, input); err != nil {
		pipe.Close()
		cmd.Wait()
		return 1
	}
	if cancel == nil {
		pipe.Close()
	} else {
		finished := make(chan struct{})
		defer close(finished)
		go func() {
			select {
			case <-cancel:
				pipe.Close()
			case <-finished:
			}
		}()
	}
	if err = cmd.Wait(); err == nil {
		return 0
	}
	if cmd.ProcessState != nil {
		return cmd.ProcessState.ExitCode()
	}
	return 1
}

func dispatch(values []string, cancel <-chan struct{}) int {
	data, err := json.Marshal(values)
	if err != nil {
		return 3
	}
	data = append(data, 10)
	defer clear(data)
	if values[1] != "WSL" {
		return native(data, cancel)
	}
	code := "import base64;exec(base64.b64decode('" + base64.StdEncoding.EncodeToString(bootstrap) + "'))"
	cmd := exec.Command(systemFile("wsl.exe"), "--distribution", "Ubuntu", "--cd", "~", "--exec", "/usr/bin/python3", "-IB", "-c", code, fmt.Sprint(len(bundle)), fmt.Sprintf("%x", sha256.Sum256(bundle)), "desktop")
	cmd.Stdin = io.MultiReader(bytes.NewReader(bundle), bytes.NewReader(data))
	return execute(cmd, cancel)
}

func choice(x, y, width, id uintptr, options ...string) uintptr {
	h := child("COMBOBOX", "", 0x010003, x, y, width, 130, id)
	for _, name := range options {
		p := ptr(name)
		call("SendMessageW", h, 0x143, 0, uintptr(unsafe.Pointer(p)))
		runtime.KeepAlive(p)
	}
	call("SendMessageW", h, 0x14e, 0, 0)
	return h
}
func available(id, selected uintptr, passed bool) bool {
	switch id {
	case 104:
		return selected == 0 || selected == 2
	case 6, 100:
		return passed
	}
	return true
}

func enable(value uintptr) {
	selected := call("SendMessageW", location, 0x147, 0, 0)
	for _, h := range append(fields[:], engine, location, button, check, test, start, browse) {
		on := value
		if !available(call("GetDlgCtrlID", h), selected, tested) {
			on = 0
		}
		call("EnableWindow", h, on)
	}
}
func requestStop() {
	if stop != nil {
		close(stop)
		stop = nil
		call("EnableWindow", start, 0)
		set(status, "Stopping monitoring…")
	}
}

// Token entry follows the local probe and must not invalidate it.
func targetChanged(id, notification uintptr) bool {
	return (notification == 0x300 && id >= 1 && id <= 5) ||
		(notification == 1 && (id == 20 || id == 21))
}

func begin(id uintptr) {
	if id == 101 && busy {
		requestStop()
		return
	}
	if busy {
		return
	}
	if id == 104 {
		if available(id, call("SendMessageW", location, 0x147, 0, 0), tested) {
			chooseCA()
		}
		return
	}
	mode := map[uintptr]string{100: "connect", 101: "run", 102: "test", 103: "listen"}[id]
	if mode == "" {
		return
	}
	if mode == "connect" && !tested {
		set(status, "Test connection first. Enter the installation token after the test passes.")
		return
	}
	target := []string{"Windows", "WSL", "Docker"}[call("SendMessageW", location, 0x147, 0, 0)]
	db := []string{"postgresql", "mysql"}[call("SendMessageW", engine, 0x147, 0, 0)]
	name := read(fields[0])
	if mode == "listen" {
		name = read(fields[1])
	}
	if mode != "listen" && !regexp.MustCompile("^[a-z0-9][a-z0-9_-]{0,31}$").MatchString(name) {
		set(status, "Choose a short lowercase local profile name.")
		return
	}
	values := []string{mode, target, db, name}
	if mode != "run" && mode != "listen" {
		for i, h := range fields[1:] {
			if mode == "test" && i == 4 {
				values = append(values, "")
				break
			}
			v := read(h)
			if v == "" {
				set(status, "Complete the required fields.")
				call("SetFocus", h)
				return
			}
			values = append(values, v)
		}
	}
	if mode == "connect" && !confirm("Install "+name+" and send one heartbeat and sample from "+target+" ("+db+", localhost:"+values[4]+") to https://"+host+"? Synthetic databases only.") {
		return
	}
	if mode == "run" && !confirm("Start saved profile "+name+" (ignores form fields) at https://"+host+" every 15 seconds? Keep this window open. Select Stop monitoring to finish.") {
		return
	}
	if mode != "listen" {
		tested = false
	}
	busy = true
	enable(0)
	if mode != "listen" {
		set(fields[5], "")
		if mode != "test" {
			set(fields[4], "")
		}
	}
	if mode == "run" {
		stop = make(chan struct{})
		set(start, "Stop monitoring")
		call("EnableWindow", start, 1)
		set(status, "Keep this window open. Check the dashboard for fresh samples.")
	} else if mode == "listen" {
		set(status, "Checking the local IPv4 listener table…")
	} else {
		set(status, "Preparing the Agent and checking the database over TLS…")
	}
	cancel := stop
	go func() { result := dispatch(values, cancel); call("PostMessageW", win, done, uintptr(result), id) }()
}

func proc(hwnd, msg, w, l uintptr) uintptr {
	switch msg {
	case 0x10: // WM_CLOSE
		requestStop()
		if !busy {
			call("DestroyWindow", hwnd)
		}
		return 0
	case 2:
		call("PostQuitMessage", 0)
		return 0
	case 0x111:
		if !busy && tested && targetChanged(w&0xffff, w>>16) {
			tested = false
			set(fields[5], "")
			enable(1)
			set(status, "Settings changed. Test connection again before installing.")
		}
		if w>>16 == 1 && !busy {
			if l == engine || l == location {
				if call("SendMessageW", location, 0x147, 0, 0) == 2 {
					set(fields[1], "")
				} else if call("SendMessageW", engine, 0x147, 0, 0) == 1 {
					set(fields[1], "3306")
				} else {
					set(fields[1], "5432")
				}
			}
			if l == location || l == engine {
				for _, h := range fields[2:] {
					set(h, "")
				}
				enable(1)
				set(status, []string{"Windows localhost. Enter a Windows CA file path.", "Ubuntu 24.04 WSL2 localhost. Enter an absolute Linux CA path.", "Docker Desktop. Enter the port published on 127.0.0.1 and a Windows CA path."}[call("SendMessageW", location, 0x147, 0, 0)])
			}
		} else if w>>16 == 0 {
			begin(w)
		}
		return 0
	case done:
		if l == 102 {
			tested = w == 0
		}
		stop = nil
		set(start, "Start monitoring")
		busy = false
		enable(1)
		if l == 102 && tested {
			call("SetFocus", fields[5])
		}
		if w == 0 && l != 103 {
			set(status, map[uintptr]string{100: "Sample submitted. Select Check first sample in the browser. Monitoring is off.", 101: "Monitoring stopped. Profile saved. Restart manually or revoke access in the Workspace.", 102: "Test passed. Register an alias in your Workspace, then paste the token here."}[l])
			return 0
		}
		if l == 103 {
			hint := map[uintptr]string{11: "Loopback listener found. Verify the database and use Test connection.", 12: "No exact 127.0.0.1 listener seen. Verify port and binding. IPv6 and wildcard binds are excluded.", 3: "Enter a valid local port."}[w]
			if hint == "" {
				hint = "Listener check unavailable. Verify location and port manually."
			}
			set(status, hint)
			return 0
		}
		reason := map[uintptr]string{14: "Use a readable public PEM CA file for this location. Never supply a private key.", 9: "Remove inherited PostgreSQL and database credential environment variables before starting.", 10: "Check the local application data directory, path and permissions.", 3: "Check the fields, CA path and profile permissions.", 4: "Profile exists or does not match this target. Verify location and use a fresh name for setup.", 5: "Check the port, observer password and TLS certificate for localhost.", 6: "Profile saved. Check browser receipt and network. Retry with Start monitoring.", 7: "Observer permissions rejected. Review grants. Do not use an admin login.", 8: "Unsupported version or missing statistics. Check the setup guide."}[w]
		if reason == "" {
			reason = "Check local runtime, available disk and OS permissions. WSL requires Ubuntu 24.04."
		}
		set(status, reason)
		return 0
	}
	return call("DefWindowProcW", hwnd, msg, w, l)
}

type windowClass struct {
	style                         uint32
	callback                      uintptr
	classExtra, windowExtra       int32
	instance, icon, cursor, brush uintptr
	menu, name                    *uint16
}
type message struct {
	window  uintptr
	id      uint32
	w, l    uintptr
	time    uint32
	x, y    int32
	private uint32
}

func main() {
	runtime.LockOSThread()
	instance, _, _ := kernel.NewProc("GetModuleHandleW").Call(0)
	wc := windowClass{callback: syscall.NewCallback(proc), instance: instance, cursor: call("LoadCursorW", 0, 32512), brush: 6, name: ptr("DIPSetup")}
	if call("RegisterClassW", uintptr(unsafe.Pointer(&wc))) == 0 {
		return
	}
	win = call("CreateWindowExW", 0, uintptr(unsafe.Pointer(wc.name)), uintptr(unsafe.Pointer(ptr("DIP  •  Private cloud setup"))), 0x00ca0000, 0x80000000, 0, 560, 607, 0, 0, instance, 0)
	runtime.KeepAlive(wc)
	if win == 0 {
		return
	}
	child("STATIC", "DIP    /    CONNECT DATABASE    ·    PRIVATE BETA", 0, 24, 20, 490, 20, 0)
	child("STATIC", "Check your invitation address: https://"+host, 0, 24, 46, 490, 46, 0)
	location = choice(24, 92, 228, 20, "Windows", "WSL2 · Ubuntu", "Docker Desktop")
	engine = choice(264, 92, 246, 21, "PostgreSQL 16 / 17 / 18", "MySQL 8.4")
	child("STATIC", "Localhost only   ·   Dedicated observer   ·   Verified TLS", 0, 24, 128, 486, 22, 0)
	for i, label := range []string{"Local profile", "Local TCP port", "Database name", "Public CA file", "Observer password", "Installation token"} {
		y := uintptr(157 + 39*i)
		child("STATIC", label, 0, 24, y+5, 156, 25, 0)
		flags := uintptr(0x810080)
		if i >= 4 {
			flags |= 0x20
		}
		width := uintptr(326)
		if i == 1 || i == 3 {
			width = 160
		}
		fields[i] = child("EDIT", []string{"lab1", "5432", "", "", "", ""}[i], flags, 184, y, width, 26, uintptr(i+1))
		if i == 1 {
			check = child("BUTTON", "Check port", 0x10000, 354, y, 156, 26, 103)
		}
		if i == 3 {
			browse = child("BUTTON", "Browse…", 0x10000, 354, y, 156, 26, 104)
		}
	}
	child("STATIC", "Database credentials stay on this PC. Only use a dedicated synthetic database.", 0, 24, 396, 502, 26, 0)
	test = child("BUTTON", "Test connection", 0x10000, 24, 429, 150, 39, 102)
	button = child("BUTTON", "Install and connect", 0x10001, 183, 429, 162, 39, 100)
	start = child("BUTTON", "Start monitoring", 0x10000, 354, 429, 156, 39, 101)
	status = child("STATIC", "Choose the public CA file and Test connection first. Token entry unlocks after a successful test.", 0, 24, 483, 490, 58, 0)
	enable(1)
	call("ShowWindow", win, 5)
	call("SetFocus", fields[0])
	var m message
	for {
		p := uintptr(unsafe.Pointer(&m))
		if int32(call("GetMessageW", p, 0, 0, 0)) <= 0 {
			break
		}
		if call("IsDialogMessageW", win, p) == 0 {
			call("TranslateMessage", p)
			call("DispatchMessageW", p)
		}
	}
}
