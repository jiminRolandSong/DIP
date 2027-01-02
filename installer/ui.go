// Presentation for the setup window: palette, layout, custom painting and DPI.
// Controls stay standard Win32 controls so keyboard and screen reader support remain.
package main

import (
	"math"
	"runtime"
	"strings"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

type rect struct{ left, top, right, bottom int32 }
type box struct{ x, y, w, h int }

// Colors use 0xRRGGBB.
type palette struct {
	page, text, sub, field, off, border, accent, hover, onAccent, head, onHead, headSub, tint uint32
}

var brand = palette{
	page: 0xf4f7f9, text: 0x192d42, sub: 0x52677a, field: 0xffffff, off: 0xe9eef2,
	border: 0xb9c7d2, accent: 0x087465, hover: 0x065c50, onAccent: 0xffffff,
	head: 0x132d42, onHead: 0xffffff, headSub: 0xb4c6d4, tint: 0xe2f5f0,
}
var colors = brand

const (
	info = iota
	good
	bad
)

var tone = info

const width, height = 600, 594

var statusPanel = box{28, 512, 544, 66}
var boxes = [6]box{
	{28, 224, 264, 32}, {308, 224, 166, 32}, {28, 284, 264, 32},
	{28, 344, 446, 32}, {308, 284, 264, 32}, {28, 462, 386, 34},
}

type item struct {
	handle uintptr
	area   box
	font   int
}

var items []item
var fonts [5]uintptr
var fontSizes = [5][2]int{{14, 400}, {12, 400}, {12, 600}, {18, 600}, {13, 600}}

const (
	body = iota
	small
	label
	heading
	strong
)

var scale = 96
var gdi = syscall.NewLazyDLL("gdi32.dll")
var plus = syscall.NewLazyDLL("gdiplus.dll")
var dwm = syscall.NewLazyDLL("dwmapi.dll")
var brushes = map[uint32]uintptr{}
var headings = map[uintptr]uint32{}

func px(v int) int { return v * scale / 96 }
func draw(name string, args ...uintptr) uintptr {
	r, _, _ := gdi.NewProc(name).Call(args...)
	return r
}
func gp(name string, args ...uintptr) { plus.NewProc(name).Call(args...) }
func bgr(c uint32) uintptr            { return uintptr(c>>16&0xff | c&0xff00 | c&0xff<<16) }
func argb(c uint32) uintptr           { return uintptr(0xff000000 | c) }
func brush(c uint32) uintptr {
	if brushes[c] == 0 {
		brushes[c] = draw("CreateSolidBrush", bgr(c))
	}
	return brushes[c]
}

// Honor Windows high contrast instead of imposing brand colors.
func usePalette() {
	colors = brand
	hc := struct {
		size, flags uint32
		scheme      *uint16
	}{size: 16}
	if call("SystemParametersInfoW", 0x42, 16, uintptr(unsafe.Pointer(&hc)), 0) == 0 || hc.flags&1 == 0 {
		return
	}
	sys := func(i uintptr) uint32 {
		c := uint32(call("GetSysColor", i))
		return c>>16&0xff | c&0xff00 | c&0xff<<16
	}
	page, text, mark, onMark := sys(5), sys(8), sys(13), sys(14)
	colors = palette{page, text, text, page, page, text, mark, mark, onMark, page, text, text, page}
}

func startGraphics() {
	input := struct {
		version        uint32
		callback       uintptr
		thread, codecs uint32
	}{version: 1}
	var token uintptr
	gp("GdiplusStartup", uintptr(unsafe.Pointer(&token)), uintptr(unsafe.Pointer(&input)), 0)
}

func place(class, text string, flags uintptr, area box, id uintptr, font int) uintptr {
	h := child(class, text, flags, id)
	items = append(items, item{h, area, font})
	return h
}

// Apply a monitor scale, reduced only when the whole window would not fit.
func rescale(dpi int, monitor uintptr) (int, int) {
	mi := struct {
		size       uint32
		full, work rect
		flags      uint32
	}{size: 40}
	frame := rect{}
	call("AdjustWindowRectExForDpi", uintptr(unsafe.Pointer(&frame)), 0x00ca0000, 0, 0, uintptr(dpi))
	scale = dpi
	if call("GetMonitorInfoW", monitor, uintptr(unsafe.Pointer(&mi))) != 0 {
		room := int(mi.work.bottom-mi.work.top) - int(frame.bottom-frame.top)
		scale = max(72, min(dpi, room*96/height))
	}
	family := "Segoe UI"
	if korean {
		family = "Malgun Gothic"
	}
	old := fonts
	for i, f := range fontSizes {
		name := ptr(family)
		fonts[i] = draw("CreateFontW", uintptr(-px(f[0])), 0, 0, 0, uintptr(f[1]), 0, 0, 0, 1, 0, 0, 5, 0, uintptr(unsafe.Pointer(name)))
		runtime.KeepAlive(name)
	}
	for _, it := range items {
		call("SendMessageW", it.handle, 0x30, fonts[it.font], 0)
		a := it.area
		call("SetWindowPos", it.handle, 0, uintptr(px(a.x)), uintptr(px(a.y)), uintptr(px(a.w)), uintptr(px(a.h)), 0x14)
	}
	for _, f := range old {
		if f != 0 {
			draw("DeleteObject", f)
		}
	}
	return px(width) + int(frame.right-frame.left), px(height) + int(frame.bottom-frame.top)
}

func repaint() { call("RedrawWindow", win, 0, 0, 0x81) }

func say(kind int, text string) {
	tone = kind
	set(status, wrap(text))
	repaint()
}

// Break status text between words. Windows would split Korean words anywhere.
func wrap(text string) string {
	dc := call("GetDC", win)
	defer call("ReleaseDC", win, dc)
	old := draw("SelectObject", dc, fonts[small])
	defer draw("SelectObject", dc, old)
	var lines []string
	line := ""
	for _, word := range strings.Fields(text) {
		next := strings.TrimPrefix(line+" "+word, " ")
		units := utf16.Encode([]rune(next))
		var size struct{ w, h int32 }
		draw("GetTextExtentPoint32W", dc, uintptr(unsafe.Pointer(&units[0])), uintptr(len(units)), uintptr(unsafe.Pointer(&size)))
		if line != "" && int(size.w) > px(statusWidth-4) {
			lines = append(lines, line)
			next = word
		}
		line = next
	}
	return strings.Join(append(lines, line), "\n")
}

func toneColors() (uint32, uint32) {
	if colors != brand {
		return colors.page, colors.text
	}
	switch tone {
	case good:
		return 0xdcf5ec, 0x065c50
	case bad:
		return 0xfff1dd, 0x963515
	}
	return 0xe5edf3, 0x2b4a63
}

// Antialiased shape with optional outline. Integer rectangles are in pixels.
func rounded(dc uintptr, x, y, w, h, radius int, fill, line uint32, thickness int) {
	var g, path, b, pen uintptr
	gp("GdipCreateFromHDC", dc, uintptr(unsafe.Pointer(&g)))
	gp("GdipSetSmoothingMode", g, 4)
	gp("GdipSetPixelOffsetMode", g, 4)
	gp("GdipCreatePath", 0, uintptr(unsafe.Pointer(&path)))
	inset := thickness / 2
	x, y, w, h = x+inset, y+inset, w-2*inset, h-2*inset
	d := uintptr(min(2*radius, h))
	arc := func(ax, ay int, start float32) {
		gp("GdipAddPathArcI", path, uintptr(ax), uintptr(ay), d, d, uintptr(math.Float32bits(start)), uintptr(math.Float32bits(90)))
	}
	e := int(d)
	arc(x, y, 180)
	arc(x+w-e, y, 270)
	arc(x+w-e, y+h-e, 0)
	arc(x, y+h-e, 90)
	gp("GdipClosePathFigure", path)
	gp("GdipCreateSolidFill", argb(fill), uintptr(unsafe.Pointer(&b)))
	gp("GdipFillPath", g, b, path)
	gp("GdipDeleteBrush", b)
	if thickness > 0 {
		gp("GdipCreatePen1", argb(line), uintptr(math.Float32bits(float32(thickness))), 2, uintptr(unsafe.Pointer(&pen)))
		gp("GdipDrawPath", g, pen, path)
		gp("GdipDeletePen", pen)
	}
	gp("GdipDeletePath", path)
	gp("GdipDeleteGraphics", g)
}

func words(dc uintptr, text string, r rect, font int, color uint32, flags uintptr) {
	old := draw("SelectObject", dc, fonts[font])
	draw("SetBkMode", dc, 1)
	draw("SetTextColor", dc, bgr(color))
	p := ptr(text)
	call("DrawTextW", dc, uintptr(unsafe.Pointer(p)), ^uintptr(0), uintptr(unsafe.Pointer(&r)), flags|0x800)
	runtime.KeepAlive(p)
	draw("SelectObject", dc, old)
}

func area(b box) rect {
	return rect{int32(px(b.x)), int32(px(b.y)), int32(px(b.x + b.w)), int32(px(b.y + b.h))}
}

// The same mark as the Workspace, drawn from its 34 by 36 view box.
func logo(dc uintptr) {
	var g uintptr
	gp("GdipCreateFromHDC", dc, uintptr(unsafe.Pointer(&g)))
	gp("GdipSetSmoothingMode", g, 4)
	for _, shape := range []struct {
		color  uint32
		points []float32
	}{
		{0x33a995, []float32{1, 21, 17, 29, 33, 21, 33, 27, 17, 35, 1, 27}},
		{0x47d9b7, []float32{1, 12, 17, 20, 33, 12, 33, 18, 17, 26, 1, 18}},
		{0x7ffadd, []float32{1, 8, 17, 0, 33, 8, 17, 17}},
	} {
		unit := float32(scale) / 96
		for i := range shape.points {
			shape.points[i] = (shape.points[i] + []float32{28, 18}[i%2]) * unit
		}
		var b uintptr
		gp("GdipCreateSolidFill", argb(shape.color), uintptr(unsafe.Pointer(&b)))
		gp("GdipFillPolygon", g, b, uintptr(unsafe.Pointer(&shape.points[0])), uintptr(len(shape.points)/2), 0)
		gp("GdipDeleteBrush", b)
	}
	gp("GdipDeleteGraphics", g)
}

func paint(dc uintptr) {
	whole := rect{0, 0, int32(px(width)) + 2, int32(px(height)) + 2}
	call("FillRect", dc, uintptr(unsafe.Pointer(&whole)), brush(colors.page))
	top := area(box{0, 0, width + 2, 72})
	call("FillRect", dc, uintptr(unsafe.Pointer(&top)), brush(colors.head))
	logo(dc)
	focus := call("GetFocus")
	for i, b := range boxes {
		fill, line, thick := colors.field, colors.border, max(1, px(1))
		if call("IsWindowEnabled", fields[i]) == 0 {
			fill = colors.off
			line = colors.off
			if colors != brand {
				line = colors.border
			}
		} else if focus == fields[i] {
			line, thick = colors.accent, px(2)
		}
		rounded(dc, px(b.x), px(b.y), px(b.w), px(b.h), px(7), fill, line, thick)
	}
	rule := area(box{28, 434, 544, 1})
	rule.bottom = rule.top + int32(max(1, px(1)))
	call("FillRect", dc, uintptr(unsafe.Pointer(&rule)), brush(colors.border))
	fill, ink := toneColors()
	s := statusPanel
	rounded(dc, px(s.x), px(s.y), px(s.w), px(s.h), px(9), fill, colors.border, 0)
	rounded(dc, px(s.x+14), px(s.y+17), px(8), px(8), px(4), ink, ink, 0)
}

func onPaint(hwnd uintptr) {
	var ps struct {
		dc    uintptr
		erase int32
		area  rect
		rest  [44]byte
	}
	dc := call("BeginPaint", hwnd, uintptr(unsafe.Pointer(&ps)))
	w, h := uintptr(px(width)+2), uintptr(px(height)+2)
	memory := draw("CreateCompatibleDC", dc)
	bitmap := draw("CreateCompatibleBitmap", dc, w, h)
	old := draw("SelectObject", memory, bitmap)
	paint(memory)
	draw("BitBlt", dc, 0, 0, w, h, memory, 0, 0, 0xcc0020)
	draw("SelectObject", memory, old)
	draw("DeleteObject", bitmap)
	draw("DeleteDC", memory)
	call("EndPaint", hwnd, uintptr(unsafe.Pointer(&ps)))
}

// NMCUSTOMDRAW on x64. The header and the stage are each padded to 8 bytes.
type customDraw struct {
	from, id uintptr
	code     uint32
	_        uint32
	stage    uint32
	_        uint32
	dc       uintptr
	area     rect
	spec     uintptr
	state    uint32
	param    uintptr
}

func primary(id uintptr) bool {
	return id == 102 && !tested || id == 100 && tested || id == 101 && stop != nil
}

func paintButton(d *customDraw) {
	state := call("SendMessageW", d.from, 0xf2, 0, 0)
	checked, pressed, focused, hot := state&3 == 1, state&4 != 0, state&8 != 0, state&0x200 != 0
	enabled := call("IsWindowEnabled", d.from) != 0
	back := colors.page
	if d.id == 101 {
		back, _ = toneColors()
	}
	fill, line, ink, thick := colors.field, colors.border, colors.text, max(1, px(1))
	switch {
	case !enabled && !checked:
		fill, line, ink = colors.off, colors.off, 0x7d8e9c
		if colors != brand {
			line, ink = colors.border, uint32(call("GetSysColor", 17))
			ink = ink>>16&0xff | ink&0xff00 | ink&0xff<<16
		}
	case checked:
		fill, line, thick = colors.tint, colors.accent, px(2)
	case primary(d.id):
		fill, line, ink = colors.accent, colors.accent, colors.onAccent
		if hot || pressed {
			fill, line = colors.hover, colors.hover
		}
	case hot || pressed:
		fill, line = colors.tint, colors.accent
		if colors != brand {
			thick = px(2)
		}
	}
	if focused && enabled {
		line, thick = colors.text, px(2)
	}
	r := d.area
	call("FillRect", d.dc, uintptr(unsafe.Pointer(&r)), brush(back))
	rounded(d.dc, int(r.left), int(r.top), int(r.right-r.left), int(r.bottom-r.top), px(7), fill, line, thick)
	text := read(d.from)
	if d.id >= 20 && d.id <= 22 {
		r.left += int32(px(14))
		first, second := r, r
		first.top += int32(px(8))
		second.top += int32(px(27))
		words(d.dc, text, first, strong, ink, 0x20)
		if enabled || checked {
			ink = colors.sub
		}
		words(d.dc, subtitle(d.id), second, small, ink, 0x20)
		return
	}
	words(d.dc, text, r, strong, ink, 0x25)
}

func subtitle(id uintptr) string {
	return []string{tr("Runs on this PC", "이 PC에 직접 설치"), tr("Inside Ubuntu 24.04", "Ubuntu 24.04 안에서 실행"), tr("Published on 127.0.0.1", "127.0.0.1로 공개한 포트")}[id-20]
}

// Colors for labels, edits and the status text.
func controlColor(dc, handle uintptr) uintptr {
	back, ink := colors.page, colors.sub
	if c, ok := headings[handle]; ok {
		back, ink = colors.head, c
	} else if handle == status {
		back, ink = toneColors()
	} else {
		for _, f := range fields {
			if f == handle {
				back, ink = colors.field, colors.text
				if call("IsWindowEnabled", handle) == 0 {
					back = colors.off
				}
			}
		}
	}
	draw("SetTextColor", dc, bgr(ink))
	draw("SetBkColor", dc, bgr(back))
	return brush(back)
}

// Returns handled=false for messages that belong to the setup logic.
func present(hwnd, msg, w, l uintptr) (uintptr, bool) {
	switch msg {
	case 0xf:
		onPaint(hwnd)
		return 0, true
	case 0x14: // The buffered paint covers the whole client area.
		return 1, true
	case 0x133, 0x135, 0x138:
		return controlColor(w, l), true
	case 0x4e:
		d := (*customDraw)(unsafe.Pointer(l))
		if d.code == 0xfffffff4 {
			if d.stage == 1 {
				paintButton(d)
				return 4, true
			}
			return 0, true
		}
	case 0x201: // The padding around an edit belongs to that edit.
		x, y := int(int16(l)), int(int16(l>>16))
		for i, b := range boxes {
			if x >= px(b.x) && x < px(b.x+b.w) && y >= px(b.y) && y < px(b.y+b.h) && call("IsWindowEnabled", fields[i]) != 0 {
				call("SetFocus", fields[i])
			}
		}
	case 0x1a, 0x15:
		usePalette()
		repaint()
	case 0x2e0:
		r := (*rect)(unsafe.Pointer(l))
		nw, nh := rescale(int(w&0xffff), call("MonitorFromRect", l, 2))
		call("SetWindowPos", hwnd, 0, uintptr(r.left), uintptr(r.top), uintptr(nw), uintptr(nh), 0x14)
		repaint()
		return 0, true
	}
	return 0, false
}

func cue(h uintptr, text string) {
	p := ptr(text)
	call("SendMessageW", h, 0x1501, 1, uintptr(unsafe.Pointer(p)))
	runtime.KeepAlive(p)
}

func edit(i int, text string, flags uintptr) {
	b := boxes[i]
	fields[i] = place("EDIT", text, 0x10080|flags, box{b.x + 11, b.y + (b.h-20)/2, b.w - 22, 20}, uintptr(i+1), body)
}

func caption(text string, x, y, w int) {
	place("STATIC", text, 0x80, box{x, y, w, 18}, 0, label)
}

func open(instance uintptr) bool {
	usePalette()
	startGraphics()
	items, headings = nil, map[uintptr]uint32{}
	selectedPlace, selectedEngine = unset, 0
	class, title := ptr("DIPSetup"), ptr(tr("DIP  •  Private cloud setup", "DIP  •  비공개 클라우드 설정"))
	win = call("CreateWindowExW", 0, uintptr(unsafe.Pointer(class)), uintptr(unsafe.Pointer(title)), 0x02ca0000, 0x80000000, 0, width, height, 0, 0, instance, 0)
	runtime.KeepAlive(class)
	runtime.KeepAlive(title)
	if win == 0 {
		return false
	}
	for i, metric := range []uintptr{49, 11} {
		size := call("GetSystemMetrics", metric)
		call("SendMessageW", win, 0x80, uintptr(i), call("LoadImageW", instance, 1, 1, size, size, 0))
	}
	if colors == brand { // Ignored before Windows 11.
		for attribute, color := range map[uintptr]uint32{35: colors.head, 36: colors.onHead} {
			c := uint32(bgr(color))
			dwm.NewProc("DwmSetWindowAttribute").Call(win, attribute, uintptr(unsafe.Pointer(&c)), 4)
		}
	}

	headings[place("STATIC", tr("Connect your database", "데이터베이스 연결"), 0x80, box{74, 13, 370, 26}, 0, heading)] = colors.onHead
	headings[place("STATIC", tr("Check your invitation address: https://", "초대 주소 확인: https://")+host, 0x4080, box{74, 41, 498, 18}, 0, small)] = colors.headSub
	headings[place("STATIC", tr("PRIVATE BETA", "비공개 베타"), 0x82, box{452, 18, 120, 18}, 0, label)] = colors.headSub

	caption(tr("Where the database runs", "DB가 실행 중인 곳"), 28, 84, 544)
	for i, name := range []string{"Windows", "WSL2 · Ubuntu", "Docker Desktop"} {
		flags := uintptr(card)
		if i == 0 {
			flags |= 0x30000
		}
		places[i] = place("BUTTON", name, flags, box{28 + 184*i, 102, 176, 48}, uintptr(20+i), strong)
	}
	caption(tr("Database type", "DB 종류"), 28, 154, 544)
	for i, name := range []string{"PostgreSQL 16 / 17 / 18", "MySQL 8.4"} {
		flags := uintptr(card)
		if i == 0 {
			flags |= 0x30000
		}
		engines[i] = place("BUTTON", name, flags, box{28 + 276*i, 173, 268, 28}, uintptr(23+i), strong)
	}
	for _, h := range append(places[:], engines[:]...) {
		// Receiving focus must never choose a location.
		call("SendMessageW", h, 0xf8, 1, 0)
	}
	call("SendMessageW", engines[0], 0xf1, 1, 0)

	caption(tr("Local profile", "로컬 프로필"), 28, 205, 264)
	edit(0, "lab1", 0x20000)
	caption(tr("Local TCP port", "로컬 TCP 포트"), 308, 205, 264)
	edit(1, "5432", 0)
	check = place("BUTTON", tr("Check port", "포트 확인"), 0x10000, box{482, 224, 90, 32}, 103, strong)
	caption(tr("Database name", "데이터베이스 이름"), 28, 265, 264)
	edit(2, "", 0)
	caption(tr("Observer password", "관측 계정 암호"), 308, 265, 264)
	edit(4, "", 0x20)
	caption(tr("Public CA file", "공개 CA 파일"), 28, 325, 264)
	edit(3, "", 0)
	browse = place("BUTTON", tr("Browse…", "찾아보기…"), 0x10000, box{482, 344, 90, 32}, 104, strong)
	place("STATIC", tr("Localhost only · Dedicated observer · Verified TLS\nPassword stays on this PC. Synthetic databases only.", "로컬 전용 · 전용 관측 계정 · TLS 인증서 검증\nDB 암호는 이 PC에만 저장됩니다. 합성 시험 DB만 사용하세요."), 0x80, box{28, 387, 386, 36}, 0, small)
	test = place("BUTTON", tr("Test connection", "1. 연결 테스트"), 0x10000, box{422, 387, 150, 36}, 102, strong)
	caption(tr("Installation token", "설치 토큰"), 28, 443, 386)
	edit(5, "", 0x20)
	cue(fields[5], tr("Opens after the connection test passes", "연결 테스트를 통과하면 입력할 수 있어요"))
	button = place("BUTTON", tr("Install and connect", "2. 설치 및 연결"), 0x10001, box{422, 462, 150, 34}, 100, strong)
	s := statusPanel
	status = place("STATIC", "", 0x80, box{s.x + 34, s.y + 13, statusWidth, s.h - 14}, 0, small)
	start = place("BUTTON", tr("Start monitoring", "모니터링 시작"), 0x10000, box{s.x + s.w - 144, s.y + 15, 132, 36}, 101, strong)
	tone = info
	first := tr("Select Windows, WSL2 or Docker Desktop first. Test the connection before entering a token.", "먼저 Windows, WSL2 또는 Docker Desktop을 선택하세요. 연결 테스트 후 토큰 입력이 열립니다.")

	w, h := rescale(int(call("GetDpiForWindow", win)), call("MonitorFromWindow", win, 2))
	call("SetWindowPos", win, 0, 0, 0, uintptr(w), uintptr(h), 0x16)
	say(info, first)
	return true
}

// BS_AUTORADIOBUTTON | BS_PUSHLIKE
const card = 0x1009

const statusWidth = 358
