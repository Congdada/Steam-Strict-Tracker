//go:build windows

package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

// Minimal Win32 notification-area supervisor for the app-mode preview.
type notifyData struct {
	Size                uint32
	Hwnd                uintptr
	ID, Flags, Callback uint32
	Icon                uintptr
	Tip                 [128]uint16
	State, StateMask    uint32
	Info                [256]uint16
	Timeout             uint32
	InfoTitle           [64]uint16
	InfoFlags           uint32
	GUID                [16]byte
	BalloonIcon         uintptr
}
type wndClass struct {
	Size, Style                        uint32
	Proc                               uintptr
	ClsExtra, WndExtra                 int32
	Instance, Icon, Cursor, Background uintptr
	Menu, Name                         *uint16
	SmallIcon                          uintptr
}
type point struct{ X, Y int32 }
type message struct {
	Hwnd           uintptr
	Msg            uint32
	WParam, LParam uintptr
	Time           uint32
	Pt             point
	Private        uint32
}

var shell32 = syscall.NewLazyDLL("shell32.dll")
var notify = shell32.NewProc("Shell_NotifyIconW")

func fillUTF(dst []uint16, s string) {
	u, _ := syscall.UTF16FromString(s)
	if len(u) > len(dst) {
		u = u[:len(dst)]
		u[len(u)-1] = 0
	}
	copy(dst, u)
}
func trayFallback(base, app, home, session string, done <-chan error, log *os.File, forceBrowser bool) (error, bool) {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	edge := edgePath()
	openApp := func() {
		if edge != "" && !forceBrowser {
			c := hidden(edge, edgeAppArgs(base, home)...)
			if e := c.Start(); e == nil {
				go c.Wait()
				return
			} else {
				logLine(log, "Edge app start: "+e.Error())
			}
		}
		if !forceBrowser {
			box("无法打开隔离应用窗口。后台服务已启动；可从托盘手动选择备用浏览器。 / App window unavailable. Choose Open browser from the tray.", 0x40)
			return
		}
		if e := openBrowser(home); e != nil {
			box("无法打开界面："+e.Error(), 0x10)
		}
	}
	quit := false
	var hwnd uintptr
	const callback = 0x8001
	var nd notifyData
	def := user32.NewProc("DefWindowProcW")
	destroy := user32.NewProc("DestroyWindow")
	createMenu := user32.NewProc("CreatePopupMenu")
	appendMenu := user32.NewProc("AppendMenuW")
	trackMenu := user32.NewProc("TrackPopupMenu")
	destroyMenu := user32.NewProc("DestroyMenu")
	foreground := user32.NewProc("SetForegroundWindow")
	cursorPos := user32.NewProc("GetCursorPos")
	post := user32.NewProc("PostMessageW")
	proc := syscall.NewCallback(func(w uintptr, msg uint32, wp, lp uintptr) uintptr {
		switch msg {
		case callback:
			switch uint32(lp) {
			case 0x203:
				openApp()
			case 0x205, 0x7b:
				m, _, _ := createMenu.Call()
				if m != 0 {
					for _, a := range []struct {
						id    uintptr
						label string
					}{{1, "显示应用窗口 / Open app"}, {2, "备用浏览器 / Open browser"}, {3, "退出 / Quit"}} {
						appendMenu.Call(m, 0, a.id, uintptr(unsafe.Pointer(utf(a.label))))
					}
					var p point
					cursorPos.Call(uintptr(unsafe.Pointer(&p)))
					foreground.Call(w)
					choice, _, _ := trackMenu.Call(m, 0x102, uintptr(p.X), uintptr(p.Y), 0, w, 0)
					destroyMenu.Call(m)
					post.Call(w, 0, 0, 0)
					switch choice {
					case 1:
						openApp()
					case 2:
						_ = openBrowser(home)
					case 3:
						quit = true
					}
				}
			}
			return 0
		case 0x10:
			quit = true
			return 0
		}
		r, _, _ := def.Call(w, uintptr(msg), wp, lp)
		return r
	})
	instance, _, _ := kernel32.NewProc("GetModuleHandleW").Call(0)
	name := utf("SST18TrayWindow")
	icon, _, _ := user32.NewProc("LoadImageW").Call(0, uintptr(unsafe.Pointer(utf(filepath.Join(app, "sst.ico")))), 1, 32, 32, 0x10)
	if icon == 0 {
		icon, _, _ = user32.NewProc("LoadIconW").Call(0, 32512)
	}
	wc := wndClass{Proc: proc, Instance: instance, Name: name, Icon: icon}
	wc.Size = uint32(unsafe.Sizeof(wc))
	atom, _, e := user32.NewProc("RegisterClassExW").Call(uintptr(unsafe.Pointer(&wc)))
	if atom == 0 {
		return fmt.Errorf("tray class registration failed: %v", e), false
	}
	defer user32.NewProc("UnregisterClassW").Call(uintptr(unsafe.Pointer(name)), instance)
	hwnd, _, e = user32.NewProc("CreateWindowExW").Call(0, uintptr(unsafe.Pointer(name)), uintptr(unsafe.Pointer(utf(title))), 0, 0, 0, 0, 0, 0, 0, instance, 0)
	if hwnd == 0 {
		return fmt.Errorf("tray window failed: %v", e), false
	}
	defer destroy.Call(hwnd)
	nd.Size = uint32(unsafe.Sizeof(nd))
	nd.Hwnd = hwnd
	nd.ID = 1
	nd.Flags = 7
	nd.Callback = callback
	nd.Icon = icon
	fillUTF(nd.Tip[:], "Steam Strict Tracker "+version)
	ok, _, e := notify.Call(0, uintptr(unsafe.Pointer(&nd)))
	if ok == 0 {
		return fmt.Errorf("无法创建系统托盘，未启动后台服务界面：%v", e), false
	}
	defer notify.Call(2, uintptr(unsafe.Pointer(&nd)))
	openApp()
	peek := user32.NewProc("PeekMessageW")
	translate := user32.NewProc("TranslateMessage")
	dispatch := user32.NewProc("DispatchMessageW")
	eventsSeen := 0
	next := time.Now()
	var msg message
	for !quit {
		select {
		case e := <-done:
			return fmt.Errorf("本地服务停止：%v", e), true
		default:
		}
		for {
			v, _, _ := peek.Call(uintptr(unsafe.Pointer(&msg)), 0, 0, 0, 1)
			if v == 0 {
				break
			}
			translate.Call(uintptr(unsafe.Pointer(&msg)))
			dispatch.Call(uintptr(unsafe.Pointer(&msg)))
		}
		if time.Now().After(next) {
			next = time.Now().Add(2 * time.Second)
			if b, e := os.ReadFile(filepath.Join(session, "events.jsonl")); e == nil {
				lines := strings.Split(string(b), "\n")
				for eventsSeen < len(lines)-1 {
					line := lines[eventsSeen]
					eventsSeen++
					var a struct {
						Outcome  string `json:"outcome"`
						Mode     string `json:"mode"`
						Done     int    `json:"done"`
						Total    int    `json:"total"`
						NewItems int    `json:"new_items"`
						NewApps  int    `json:"new_apps"`
					}
					if json.Unmarshal([]byte(line), &a) != nil {
						continue
					}
					tip := "扫描结束 / Scan finished"
					if a.Outcome == "failed" {
						tip = "扫描失败 / Scan failed"
					} else if a.Outcome == "stopped" {
						tip = "扫描已停止 / Scan stopped"
					}
					body := fmt.Sprintf("%d / %d", a.Done, a.Total)
					if a.NewItems > 0 {
						body += fmt.Sprintf("\n新增未解锁成就 / New missing: %d (%d games)", a.NewItems, a.NewApps)
					}
					nd.Flags = 0x10
					fillUTF(nd.InfoTitle[:], tip)
					fillUTF(nd.Info[:], body)
					nd.InfoFlags = 1
					nd.Timeout = 5000
					notify.Call(1, uintptr(unsafe.Pointer(&nd)))
					nd.Flags = 7
				}
			}
		}
		time.Sleep(40 * time.Millisecond)
	}
	return nil, false
}
