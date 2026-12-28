// Windows x64 setup for an existing Ubuntu WSL2 installation.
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
	"unsafe"
)

//go:embed agent.zip
var bundle []byte

//go:embed bootstrap.py
var bootstrap []byte

var host string
var user = syscall.NewLazyDLL("user32.dll")
var kernel = syscall.NewLazyDLL("kernel32.dll")
var win, button, status, start uintptr
var fields [6]uintptr
var busy bool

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
func wsl() string {
	var dir [261]uint16
	n, _, _ := kernel.NewProc("GetSystemDirectoryW").Call(uintptr(unsafe.Pointer(&dir[0])), uintptr(len(dir)))
	if n == 0 || n >= uintptr(len(dir)) {
		return ""
	}
	return syscall.UTF16ToString(dir[:]) + "\\wsl.exe"
}

// Keep the foreground console separate from the one-shot installer.
// Only a validated local profile name is passed on this command line.
func monitor(name string) {
	sum := sha256.Sum256(bundle)
	dir := fmt.Sprintf(".dip-agent-%x", sum[:8])
	cmd := exec.Command(wsl(), "--distribution", "Ubuntu", "--cd", "~", "--exec", dir+"/.venv/bin/python", "-IB", dir+"/setup_agent.py", "run", name)
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x10}
	result := uintptr(0)
	if err := cmd.Run(); err != nil {
		result = 1
	}
	call("PostMessageW", win, done+1, result, 0)
}

func confirm(text string) bool {
	a, b := ptr(text), ptr("Confirm private workspace")
	result := call("MessageBoxW", win, uintptr(unsafe.Pointer(a)), uintptr(unsafe.Pointer(b)), 0x124)
	runtime.KeepAlive(a)
	runtime.KeepAlive(b)
	return result == 6
}

func install(values []string) int {
	code := "import base64;exec(base64.b64decode('" + base64.StdEncoding.EncodeToString(bootstrap) + "'))"
	cmd := exec.Command(wsl(), "--distribution", "Ubuntu", "--cd", "~", "--exec", "/usr/bin/python3", "-IB", "-c", code, fmt.Sprint(len(bundle)), fmt.Sprintf("%x", sha256.Sum256(bundle)))
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	data, err := json.Marshal(values)
	if err != nil {
		return 3
	}
	defer clear(data)
	cmd.Stdin = io.MultiReader(bytes.NewReader(bundle), bytes.NewReader(data))
	if err = cmd.Run(); err == nil {
		return 0
	}
	if cmd.ProcessState != nil {
		return cmd.ProcessState.ExitCode()
	}
	return 1
}
func proc(hwnd, msg, w, l uintptr) uintptr {
	switch msg {
	case 0x10: // WM_CLOSE
		if !busy {
			call("DestroyWindow", hwnd)
		}
		return 0
	case 2:
		call("PostQuitMessage", 0)
		return 0
	case done + 1:
		call("EnableWindow", start, 1)
		if w == 0 {
			set(status, "Monitoring stopped.")
		} else {
			set(status, "Monitoring ended. Check the installed profile, TLS and observer permissions.")
		}
		return 0
	case 0x111:
		if w == 101 && !busy {
			name := read(fields[0])
			if !regexp.MustCompile("^[a-z0-9][a-z0-9_-]{0,31}$").MatchString(name) {
				set(status, "Enter the installed local profile name.")
				return 0
			}
			if confirm("Start ongoing 15-second collection for " + name + " at https://" + host + "? Stop with Ctrl+C in the new console.") {
				call("EnableWindow", start, 0)
				set(status, "Check the dashboard for fresh samples. Stop monitoring with Ctrl+C in the console.")
				go monitor(name)
			}
			return 0
		}
		if w != 100 || busy {
			return 0
		}
		values := make([]string, len(fields))
		for i, h := range fields {
			values[i] = read(h)
			if values[i] == "" {
				set(status, "Complete all fields before connecting.")
				call("SetFocus", h)
				return 0
			}
		}
		if !confirm("Install locally and send one heartbeat and sample, including health and session aggregates, to https://" + host + "? Use synthetic data only.") {
			return 0
		}
		busy = true
		for _, h := range fields {
			call("EnableWindow", h, 0)
		}
		set(fields[4], "")
		set(fields[5], "")
		call("EnableWindow", button, 0)
		call("EnableWindow", start, 0)
		set(status, "Installing in Ubuntu and checking permissions and TLS…")
		go func() { result := install(values); call("PostMessageW", hwnd, done, uintptr(result), 0) }()
		return 0
	case done:
		busy = false
		call("EnableWindow", start, 1)
		if w == 0 {
			set(status, "Sample submitted. Select Check first sample in the browser to verify receipt. Continuous monitoring is off.")
			return 0
		}
		for _, h := range fields {
			call("EnableWindow", h, 1)
		}
		call("EnableWindow", button, 1)
		reason := map[uintptr]string{3: "Check the database, port, profile, code and Ubuntu CA path.", 4: "Profile exists. Use a new profile name. Existing data is unchanged.", 5: "Install or check failed. Check observer permissions and TLS. Use a new profile if retained.", 6: "Delivery unconfirmed. Check your dashboard and token before retrying."}[w]
		if reason == "" {
			reason = "Check Ubuntu 24.04 WSL2, Python 3.12 and available disk space."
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
	win = call("CreateWindowExW", 0, uintptr(unsafe.Pointer(wc.name)), uintptr(unsafe.Pointer(ptr("DIP  •  Private cloud setup"))), 0x00ca0000, 0x80000000, 0, 560, 565, 0, 0, instance, 0)
	runtime.KeepAlive(wc)
	if win == 0 {
		return
	}
	child("STATIC", "DIP    /    CONNECT POSTGRESQL    ·    PRIVATE BETA", 0, 24, 20, 490, 20, 0)
	child("STATIC", "Check your invitation address: https://"+host, 0, 24, 46, 490, 46, 0)
	child("STATIC", "Ubuntu 24.04 WSL2  ·  localhost  ·  read-only observer  ·  PostgreSQL 16 or 18", 0, 24, 96, 504, 26, 0)
	for i, label := range []string{"Local profile", "PostgreSQL port", "Database name", "Public CA path in Ubuntu", "Observer password", "Installation token"} {
		y := uintptr(126 + 39*i)
		child("STATIC", label, 0, 24, y+5, 156, 25, 0)
		flags := uintptr(0x810080)
		if i >= 4 {
			flags |= 0x20
		}
		fields[i] = child("EDIT", []string{"lab1", "5432", "", "", "", ""}[i], flags, 184, y, 326, 26, uintptr(i+1))
	}
	child("STATIC", "Database credentials stay on this PC. Only use a dedicated synthetic database.", 0, 24, 363, 502, 26, 0)
	button = child("BUTTON", "Install and send first sample", 0x10001, 24, 395, 240, 39, 100)
	start = child("BUTTON", "Start installed profile", 0x10000, 275, 395, 235, 39, 101)
	status = child("STATIC", "Enter an absolute Linux path to the PostgreSQL CA certificate.", 0, 24, 451, 490, 58, 0)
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
