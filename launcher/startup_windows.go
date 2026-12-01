//go:build windows

package main

import (
	"runtime"
	"sync"
	"syscall"
	"time"
	"unsafe"
)

// A non-modal status window, not a confirmation prompt. UI runs on its own OS thread.
type startupProgress struct {
	updates    chan string
	stop, done chan struct{}
	once       sync.Once
}

func newStartupProgress() *startupProgress {
	p := &startupProgress{updates: make(chan string, 8), stop: make(chan struct{}), done: make(chan struct{})}
	go p.loop()
	return p
}
func (p *startupProgress) Update(s string) {
	select {
	case p.updates <- s:
	default:
	}
}
func (p *startupProgress) Close() { p.once.Do(func() { close(p.stop); <-p.done }) }
func (p *startupProgress) loop() {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	defer close(p.done)
	create := user32.NewProc("CreateWindowExW")
	destroy := user32.NewProc("DestroyWindow")
	setText := user32.NewProc("SetWindowTextW")
	peek := user32.NewProc("PeekMessageW")
	translate := user32.NewProc("TranslateMessage")
	dispatch := user32.NewProc("DispatchMessageW")
	metrics := user32.NewProc("GetSystemMetrics")
	send := user32.NewProc("SendMessageW")
	module, _, _ := kernel32.NewProc("GetModuleHandleW").Call(0)
	w, _, _ := metrics.Call(0)
	h, _, _ := metrics.Call(1)
	x, y := int(w)/2-270, int(h)/2-70
	if x < 0 {
		x = 0
	}
	if y < 0 {
		y = 0
	}
	hwnd, _, _ := create.Call(0, uintptr(unsafe.Pointer(utf("STATIC"))), uintptr(unsafe.Pointer(utf(title))), 0x10C00000, uintptr(x), uintptr(y), 540, 150, 0, 0, module, 0)
	if hwnd == 0 {
		return
	}
	defer destroy.Call(hwnd)
	child, _, _ := create.Call(0, uintptr(unsafe.Pointer(utf("STATIC"))), uintptr(unsafe.Pointer(utf("正在启动… / Starting…"))), 0x50000001, 12, 35, 500, 70, hwnd, 0, module, 0)
	if child != 0 {
		font, _, _ := syscall.NewLazyDLL("gdi32.dll").NewProc("GetStockObject").Call(17)
		if font != 0 {
			send.Call(child, 0x30, font, 1)
		}
	}
	var msg [64]byte
	ticker := time.NewTicker(30 * time.Millisecond)
	defer ticker.Stop()
	for {
		select {
		case <-p.stop:
			return
		case s := <-p.updates:
			if child != 0 {
				setText.Call(child, uintptr(unsafe.Pointer(utf(s))))
			}
		case <-ticker.C:
		}
		for {
			r, _, _ := peek.Call(uintptr(unsafe.Pointer(&msg[0])), 0, 0, 0, 1)
			if r == 0 {
				break
			}
			translate.Call(uintptr(unsafe.Pointer(&msg[0])))
			dispatch.Call(uintptr(unsafe.Pointer(&msg[0])))
		}
	}
}
