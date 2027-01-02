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
var korean bool

func tr(en, ko string) string {
	if korean {
		return ko
	}
	return en
}

func validTarget(loc, db uintptr) bool { return loc < 3 && db < 2 }

var user = syscall.NewLazyDLL("user32.dll")
var kernel = syscall.NewLazyDLL("kernel32.dll")
var win, button, browse, check, status, start, test uintptr
var fields [6]uintptr
var places [3]uintptr
var engines [2]uintptr
var selectedPlace, selectedEngine uintptr = unset, 0
var busy, tested bool
var stop chan struct{}

const done = 0x8001
const unset = ^uintptr(0)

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
func child(class, label string, flags, id uintptr) uintptr {
	a, b := ptr(class), ptr(label)
	handle := call("CreateWindowExW", 0, uintptr(unsafe.Pointer(a)), uintptr(unsafe.Pointer(b)), 0x50000000|flags, 0, 0, 0, 0, win, id, 0, 0)
	runtime.KeepAlive(a)
	runtime.KeepAlive(b)
	if handle == 0 {
		panic("Window creation failed")
	}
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
		say(bad, tr("Enter the local public CA file path manually.", "공개 CA 파일의 로컬 경로를 직접 입력하세요."))
		return
	}
	var path [4097]uint16
	filter := utf16.Encode([]rune("Public CA certificates (*.pem, *.crt, *.cer)\x00*.pem;*.crt;*.cer\x00All files\x00*.*\x00\x00"))
	dialog := openFileName{
		size: uint32(unsafe.Sizeof(openFileName{})), owner: win,
		filter: &filter[0], index: 1, file: &path[0], maxFile: uint32(len(path)),
		title: ptr(tr("Select a local public PEM certificate", "공개 PEM 인증서 선택")),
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
	a, b := ptr(text), ptr(tr("Confirm private workspace", "비공개 Workspace 확인"))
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

// Index of the checked option, or unset.
func chosen(options []uintptr) uintptr {
	for i, h := range options {
		if call("SendMessageW", h, 0xf0, 0, 0) == 1 {
			return uintptr(i)
		}
	}
	return unset
}
func option(id uintptr) bool { return id >= 20 && id <= 24 }
func available(id, selected uintptr, passed bool) bool {
	if selected >= 3 && !option(id) {
		return false
	}
	switch id {
	case 104:
		return selected == 0 || selected == 2
	case 6, 100:
		return passed
	}
	return true
}

func enable(value uintptr) {
	handles := append([]uintptr{button, check, test, start, browse}, fields[:]...)
	handles = append(append(handles, places[:]...), engines[:]...)
	for _, h := range handles {
		on := value
		if !available(call("GetDlgCtrlID", h), selectedPlace, tested) {
			on = 0
		}
		call("EnableWindow", h, on)
	}
	repaint()
}
func requestStop() {
	if stop != nil {
		close(stop)
		stop = nil
		call("EnableWindow", start, 0)
		say(info, tr("Stopping monitoring…", "모니터링 중지 중…"))
	}
}

// Token entry follows the local probe and must not invalidate it.
func targetChanged(id, notification uintptr) bool {
	return (notification == 0x300 && id >= 1 && id <= 5) ||
		(notification == 0 && option(id))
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
		if available(id, selectedPlace, tested) {
			chooseCA()
		}
		return
	}
	mode := map[uintptr]string{100: "connect", 101: "run", 102: "test", 103: "listen"}[id]
	if mode == "" {
		return
	}
	if mode == "connect" && !tested {
		say(bad, tr("Test connection first. Enter the installation token after the test passes.", "연결 테스트를 통과한 뒤 설치 토큰을 입력하세요."))
		return
	}
	loc, dbIndex := selectedPlace, selectedEngine
	if !validTarget(loc, dbIndex) {
		return
	}
	target := []string{"Windows", "WSL", "Docker"}[loc]
	db := []string{"postgresql", "mysql"}[dbIndex]
	name := read(fields[0])
	if mode == "listen" {
		name = read(fields[1])
	}
	if mode != "listen" && !regexp.MustCompile("^[a-z0-9][a-z0-9_-]{0,31}$").MatchString(name) {
		say(bad, tr("Choose a short lowercase local profile name.", "프로필은 영문 소문자와 숫자로 시작하고 32자 이내로 입력하세요."))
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
				say(bad, tr("Complete the required fields.", "필수 항목을 입력하세요."))
				call("SetFocus", h)
				return
			}
			values = append(values, v)
		}
	}
	if mode == "connect" && !confirm(tr("Install "+name+" and send one heartbeat and sample from "+target+" ("+db+", localhost:"+values[4]+") to https://"+host+"? Synthetic databases only.", name+" 설치 후 "+target+" ("+db+", localhost:"+values[4]+")에서 https://"+host+" 주소로 상태와 첫 샘플을 한 번 전송할까요? 합성 DB 전용입니다.")) {
		return
	}
	if mode == "run" && !confirm(tr("Start saved profile "+name+" (ignores form fields) at https://"+host+" every 15 seconds? Keep this window open. Select Stop monitoring to finish.", "입력값 대신 저장된 "+name+" 프로필로 https://"+host+" 주소에 15초마다 전송할까요? 창을 열어 두고 종료 시 모니터링 중지를 누르세요.")) {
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
		set(start, tr("Stop monitoring", "모니터링 중지"))
		call("EnableWindow", start, 1)
		say(good, tr("Keep this window open. Check the dashboard for fresh samples.", "창을 열어 두세요. 대시보드에서 최근 샘플을 확인하세요."))
	} else if mode == "listen" {
		say(info, tr("Checking the local IPv4 listener table…", "로컬 IPv4 포트를 확인하고 있어요."))
	} else {
		say(info, tr("Preparing the Agent and checking the database over TLS…", "Agent를 준비하고 TLS 연결을 확인하고 있어요."))
	}
	cancel := stop
	go func() { result := dispatch(values, cancel); call("PostMessageW", win, done, uintptr(result), id) }()
}

// Status tone and text for a finished action and its exit code.
func outcome(action, code uintptr) (int, string) {
	if code == 0 && action != 103 {
		return good, map[uintptr]string{100: tr("Sample submitted. Select Check first sample in the browser. Monitoring is off.", "첫 샘플을 전송했어요. 브라우저에서 Check first sample을 누르세요. 모니터링은 꺼져 있어요."), 101: tr("Monitoring stopped. Profile saved. Restart manually or revoke access in the Workspace.", "중지됐어요. 같은 프로필로 다시 시작하거나 Workspace에서 토큰을 폐기하세요."), 102: tr("Test passed. Register an alias in your Workspace, then paste the token here.", "테스트 통과. Workspace에 별칭을 등록한 뒤 설치 토큰을 붙여 넣으세요.")}[action]
	}
	if action == 103 {
		hint := map[uintptr]string{11: tr("Loopback listener found. Verify the database and use Test connection.", "로컬 포트를 찾았어요. DB 확인을 위해 연결 테스트를 진행하세요."), 12: tr("No exact 127.0.0.1 listener seen. Verify port and binding. IPv6 and wildcard binds are excluded.", "127.0.0.1 전용 포트가 없어요. IPv6와 전체 주소 바인딩은 제외됩니다."), 3: tr("Enter a valid local port.", "올바른 로컬 포트를 입력하세요.")}[code]
		if hint == "" {
			hint = tr("Listener check unavailable. Verify location and port manually.", "포트를 확인할 수 없어요. 위치와 포트를 직접 확인하세요.")
		}
		if code == 11 {
			return good, hint
		}
		return bad, hint
	}
	reason := map[uintptr]string{14: tr("Use a readable public PEM CA file for this location. Never supply a private key.", "읽을 수 있는 공개 PEM CA 파일을 선택하세요. 개인 키는 사용할 수 없어요."), 9: tr("Remove inherited PostgreSQL and database credential environment variables before starting.", "PostgreSQL 및 DB 인증 환경 변수를 제거한 뒤 다시 실행하세요."), 10: tr("Check the local application data directory, path and permissions.", "로컬 앱 데이터 폴더 경로와 권한을 확인하세요."), 3: tr("Check the fields, CA path and profile permissions.", "입력값과 CA 경로, 프로필 권한을 확인하세요."), 4: tr("Profile exists or does not match this target. Verify location and use a fresh name for setup.", "위치와 프로필을 확인하세요. 신규 설치는 새 이름을 사용하세요."), 5: tr("Check the port, observer password and TLS certificate for localhost.", "포트와 관측 계정 암호, CA 및 인증서의 localhost 이름을 확인하세요."), 6: tr("Profile saved. Check browser receipt and network. Retry with Start monitoring.", "프로필을 저장했어요. 네트워크와 수신 상태를 확인한 뒤 모니터링 시작으로 재시도하세요."), 7: tr("Observer permissions rejected. Review grants. Do not use an admin login.", "관측 권한을 확인하세요. 관리자 계정은 사용할 수 없어요."), 15: tr("The observer is a superuser. Use a dedicated observer.", "관측 계정이 관리자(superuser)예요. 전용 관측 계정을 사용하세요."), 16: tr("The observer can create roles or databases, replicate or bypass row security. Remove those attributes.", "관측 계정에 역할·DB 생성, 복제 또는 RLS 우회 권한이 있어요. 해당 속성을 제거하세요."), 17: tr("The observer can create schemas in this database. Revoke CREATE on the database.", "관측 계정이 이 DB에 스키마를 만들 수 있어요. DB의 CREATE 권한을 회수하세요."), 18: tr("The observer can create objects in a schema. Check your applications, then revoke CREATE on schema public from PUBLIC.", "관측 계정이 스키마에 테이블을 만들 수 있어요. 앱 영향을 확인한 뒤 public 스키마의 PUBLIC CREATE 권한을 회수하세요."), 19: tr("The observer holds its own TEMP grant. Revoke it. The PUBLIC default is accepted.", "관측 계정에 TEMP 권한이 따로 부여됐어요. 회수하세요. PUBLIC 기본 권한은 괜찮아요."), 20: tr("The observer belongs to another role. Revoke that membership.", "관측 계정이 다른 역할에 속해 있어요. 그 멤버십을 회수하세요."), 8: tr("Unsupported version or missing statistics. Check the setup guide.", "DB 버전과 통계 설정을 확인하세요.")}[code]
	if reason == "" {
		reason = tr("Check local runtime, available disk and OS permissions. WSL requires Ubuntu 24.04.", "실행 환경과 디스크, 권한을 확인하세요. WSL은 Ubuntu 24.04가 필요해요.")
	}
	return bad, reason
}

func retest() {
	tested = false
	set(fields[5], "")
	enable(1)
}

// Apply a location or engine only when the selection really changed.
func choose() {
	loc, db := chosen(places[:]), chosen(engines[:])
	if loc == selectedPlace && db == selectedEngine {
		return
	}
	selectedPlace, selectedEngine = loc, db
	if !validTarget(loc, db) {
		retest()
		return
	}
	port := "5432"
	if loc == 2 {
		port = ""
	} else if db == 1 {
		port = "3306"
	}
	set(fields[1], port)
	for _, h := range fields[2:] {
		set(h, "")
	}
	retest()
	say(info, []string{tr("Windows localhost. Enter a Windows CA file path.", "Windows 로컬 포트와 Windows CA 파일을 선택하세요."), tr("Ubuntu 24.04 WSL2 localhost. Enter an absolute Linux CA path.", "Ubuntu 24.04 내부 포트와 Linux CA 절대 경로를 입력하세요."), tr("Docker Desktop. Enter the port published on 127.0.0.1 and a Windows CA path.", "127.0.0.1에만 공개한 포트와 Windows CA 파일을 선택하세요.")}[loc])
}

func proc(hwnd, msg, w, l uintptr) uintptr {
	if result, handled := present(hwnd, msg, w, l); handled {
		return result
	}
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
		id, notification := w&0xffff, w>>16
		if option(id) {
			if notification == 0 && !busy {
				choose()
			}
			return 0
		}
		if id >= 1 && id <= 6 && (notification == 0x100 || notification == 0x200) {
			repaint() // Focus outline.
		}
		if !busy && tested && targetChanged(id, notification) {
			retest()
			say(info, tr("Settings changed. Test connection again before installing.", "설정이 변경됐어요. 연결 테스트를 다시 진행하세요."))
		}
		if notification == 0 {
			begin(id)
		}
		return 0
	case done:
		if l == 102 {
			tested = w == 0
		}
		stop = nil
		set(start, tr("Start monitoring", "모니터링 시작"))
		busy = false
		enable(1)
		if l == 102 && tested {
			call("SetFocus", fields[5])
		}
		say(outcome(l, w))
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

func register() uintptr {
	instance, _, _ := kernel.NewProc("GetModuleHandleW").Call(0)
	wc := windowClass{callback: syscall.NewCallback(proc), instance: instance, cursor: call("LoadCursorW", 0, 32512), name: ptr("DIPSetup")}
	atom := call("RegisterClassW", uintptr(unsafe.Pointer(&wc)))
	runtime.KeepAlive(wc)
	if atom == 0 {
		return 0
	}
	return instance
}

func main() {
	runtime.LockOSThread()
	lang, _, _ := kernel.NewProc("GetUserDefaultUILanguage").Call()
	korean = lang&0x3ff == 0x12
	instance := register()
	if instance == 0 || !open(instance) {
		return
	}
	enable(1)
	call("ShowWindow", win, 5)
	call("SetFocus", places[0])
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
