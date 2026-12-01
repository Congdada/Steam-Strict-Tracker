//go:build windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const title = "Steam Strict Tracker"
const runtimeName = "python-3.13.17-x64"
const uninstallKey = `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\SteamStrictTracker`

var user32 = syscall.NewLazyDLL("user32.dll")
var kernel32 = syscall.NewLazyDLL("kernel32.dll")
var messageBox = user32.NewProc("MessageBoxW")
var createMutex = kernel32.NewProc("CreateMutexW")
var closeHandle = kernel32.NewProc("CloseHandle")

func utf(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }
func box(msg string, flags uintptr) uintptr {
	v, _, _ := messageBox.Call(0, uintptr(unsafe.Pointer(utf(msg))), uintptr(unsafe.Pointer(utf(title))), flags|0x10000)
	return v
}
func hidden(name string, args ...string) *exec.Cmd {
	c := exec.Command(name, args...)
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	return c
}
func logLine(log *os.File, msg string) {
	if log != nil {
		fmt.Fprintln(log, time.Now().Format(time.RFC3339), msg)
	}
}
func oldBase() string {
	if s := os.Getenv("LOCALAPPDATA"); s != "" {
		return filepath.Join(s, "SteamStrictTracker")
	}
	return ""
}
func same(a, b string) bool { return strings.EqualFold(filepath.Clean(a), filepath.Clean(b)) }
func globalGuard() (uintptr, error) {
	h, _, last := createMutex.Call(0, 0, uintptr(unsafe.Pointer(utf(`Local\SteamStrictTrackerDesktop`))))
	if h == 0 {
		return 0, fmt.Errorf("cannot create launcher lock")
	}
	if last == syscall.Errno(183) {
		closeHandle.Call(h)
		return 0, fmt.Errorf("另一个 Tracker 桌面版正在运行，请从托盘退出旧版本后重试。 / Another desktop instance is running; quit it first")
	}
	return h, nil
}

// Lock the same byte as Python msvcrt.locking. Never delete running.lock to bypass a lock.
func dataGuard(dir string) (*os.File, error) {
	if e := os.MkdirAll(dir, 0700); e != nil {
		return nil, e
	}
	f, e := os.OpenFile(filepath.Join(dir, "running.lock"), os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	var o syscall.Overlapped
	r, _, last := kernel32.NewProc("LockFileEx").Call(f.Fd(), 3, 0, 1, 0, uintptr(unsafe.Pointer(&o)))
	if r == 0 {
		f.Close()
		return nil, fmt.Errorf("数据库正被另一 Tracker 使用；请退出旧版（包括黑色窗口）后重试: %v", last)
	}
	return f, nil
}
func validReady(s string) bool { return validLocalURL(s) }
func openBrowser(home string) error {
	return hidden("rundll32.exe", "url.dll,FileProtocolHandler", home).Start()
}
func edgePath() string {
	for _, v := range []string{"ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"} {
		if p := os.Getenv(v); p != "" {
			f := filepath.Join(p, "Microsoft", "Edge", "Application", "msedge.exe")
			if st, e := os.Stat(f); e == nil && !st.IsDir() {
				return f
			}
		}
	}
	return ""
}
func nativeReady(app string) bool {
	for _, n := range []string{"DesktopHost.exe", "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"} {
		if st, e := os.Stat(filepath.Join(app, n)); e != nil || st.Size() == 0 || st.IsDir() {
			return false
		}
	}
	return true
}
func runtimeFor(base string, prepare bool, log *os.File) (string, error) {
	dir := filepath.Join(base, "runtime")
	if runtimeReady(dir) {
		return filepath.Join(dir, "python.exe"), nil
	}
	old := oldBase()
	if old != "" && runtimeReady(filepath.Join(old, runtimeName)) {
		logLine(log, "Copying existing private Python runtime into portable folder")
		if e := copyTree(filepath.Join(old, runtimeName), dir); e != nil {
			return "", e
		}
		return filepath.Join(dir, "python.exe"), nil
	}
	if !prepare {
		return "", fmt.Errorf("缺少本地 Python 运行库。请先双击 Prepare_Runtime.bat（一次性联网准备），或使用完整离线发行包。 / Missing local runtime; run Prepare_Runtime.bat once")
	}
	return installRuntime(dir)
}
func stopService(session string, cmd *exec.Cmd, done <-chan error, log *os.File) {
	_ = os.WriteFile(filepath.Join(session, "stop"), []byte("1"), 0600)
	select {
	case <-done:
	case <-time.After(65 * time.Second):
		_ = cmd.Process.Kill()
		<-done
		logLine(log, "Service shutdown timed out; retained last saved records")
	}
}
func serve(base, app, python string, log *os.File, forceBrowser, forceEdge bool) error {
	session, e := os.MkdirTemp(filepath.Join(base, "cache"), "session-")
	if e != nil {
		return e
	}
	defer os.RemoveAll(session)
	cmd := hidden(python, launchArgs(app)...)
	cmd.Dir = app
	cmd.Env = replaceEnv(os.Environ(), map[string]string{"SST_DESKTOP_SESSION": session, "STEAM_TRACKER_DATA_DIR": filepath.Join(base, "data"), "SST_WEBVIEW_DATA_DIR": filepath.Join(base, "cache", "webview2"), "SST_LAUNCHER_PID": fmt.Sprint(os.Getpid())})
	cmd.Stdout = log
	cmd.Stderr = log
	if e = cmd.Start(); e != nil {
		return e
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	home := ""
	deadline := time.Now().Add(90 * time.Second)
	for time.Now().Before(deadline) {
		select {
		case e := <-done:
			return fmt.Errorf("本地服务未启动（%v）。请查看 logs\\desktop-install.log 中的 Python 错误；若出现 already running，请彻底退出旧版。", e)
		default:
		}
		if b, e := os.ReadFile(filepath.Join(session, "ready.txt")); e == nil && validReady(strings.TrimSpace(string(b))) {
			home = strings.TrimSpace(string(b))
			break
		}
		time.Sleep(150 * time.Millisecond)
	}
	if home == "" {
		stopService(session, cmd, done, log)
		return fmt.Errorf("本地服务启动超时，请查看日志。")
	}
	logLine(log, "Local service ready")
	lang := "zh"
	if strings.Contains(home, "lang=en") {
		lang = "en"
	}
	if nativeReady(app) && !forceBrowser && !forceEdge {
		desktop := exec.Command(filepath.Join(app, "DesktopHost.exe"), home, session, lang)
		desktop.Dir = app
		desktop.Env = cmd.Env
		desktop.Stdout = log
		desktop.Stderr = log
		if e = desktop.Start(); e == nil {
			hostDone := make(chan error, 1)
			go func() { hostDone <- desktop.Wait() }()
			select {
			case e = <-hostDone:
				stopService(session, cmd, done, log)
				return e
			case e = <-done:
				_ = desktop.Process.Kill()
				<-hostDone
				return fmt.Errorf("local service stopped: %v", e)
			}
		}
		logLine(log, "Native host launch failed: "+e.Error())
	}
	// Preview: Edge app-mode is a separate window, not a native WebView2 host. No SDK downloads.
	logLine(log, "Using Edge application-window / browser fallback")
	err, serviceEnded := trayFallback(base, app, home, session, done, log, forceBrowser)
	if !serviceEnded {
		stopService(session, cmd, done, log)
	}
	return err
}
func shortcuts(base string, log *os.File) {
	target := filepath.Join(base, "SteamStrictTracker.exe")
	app := filepath.Join(base, "app", version)
	ps := hidden("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", `$ErrorActionPreference='Stop';$w=New-Object -ComObject WScript.Shell;$p=[Environment]::GetFolderPath('Programs');$s=$w.CreateShortcut((Join-Path $p 'Steam Strict Tracker.lnk'));$s.TargetPath=$env:SST_LAUNCHER;$s.WorkingDirectory=(Split-Path $env:SST_LAUNCHER);$s.IconLocation=$env:SST_ICON;$s.Save()`)
	ps.Env = replaceEnv(os.Environ(), map[string]string{"SST_LAUNCHER": target, "SST_ICON": filepath.Join(app, "sst.ico")})
	if b, e := ps.CombinedOutput(); e != nil {
		logLine(log, "Shortcut: "+string(b))
	}
	for k, v := range map[string]string{"DisplayName": title, "DisplayVersion": version, "Publisher": "Steam Strict Tracker Project", "InstallLocation": base, "DisplayIcon": filepath.Join(app, "sst.ico"), "UninstallString": `"` + target + `" --uninstall`} {
		if b, e := hidden("reg.exe", "add", uninstallKey, "/v", k, "/t", "REG_SZ", "/d", v, "/f").CombinedOutput(); e != nil {
			logLine(log, "Registry: "+string(b))
		}
	}
}
func install(base, dest string) error {
	if !filepath.IsAbs(dest) {
		return fmt.Errorf("请选择绝对安装路径")
	}
	dest = filepath.Clean(dest)
	if same(dest, filepath.VolumeName(dest)+`\`) {
		return fmt.Errorf("请使用专用子文件夹，而不是磁盘根目录")
	}
	if same(base, dest) {
		return fmt.Errorf("安装目标与便携目录相同；直接运行即可")
	}
	rel, e := filepath.Rel(base, dest)
	if e == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(os.PathSeparator)) {
		return fmt.Errorf("安装目录不能位于源目录内部")
	}
	if old := oldBase(); !same(dest, old) {
		if entries, err := os.ReadDir(dest); err == nil && len(entries) > 0 {
			if _, err = os.Stat(filepath.Join(dest, "installed-v18.marker")); err != nil {
				return fmt.Errorf("请选择空目录或已有 SST 1.8 系列安装目录")
			}
		}
	}
	if e = os.MkdirAll(dest, 0700); e != nil {
		return e
	}
	g, e := dataGuard(filepath.Join(dest, "data"))
	if e != nil {
		return e
	}
	defer g.Close()
	if e = copyTree(filepath.Join(base, "app", version), filepath.Join(dest, "app", version)); e != nil {
		return e
	}
	if runtimeReady(filepath.Join(base, "runtime")) {
		if e = copyTree(filepath.Join(base, "runtime"), filepath.Join(dest, "runtime")); e != nil {
			return e
		}
	}
	if e = copyFile(filepath.Join(base, "SteamStrictTracker.exe"), filepath.Join(dest, "SteamStrictTracker.exe")); e != nil {
		return e
	}
	if e = os.WriteFile(filepath.Join(dest, "installed-v18.marker"), []byte("SST "+version+" installed\n"), 0600); e != nil {
		return e
	}
	shortcuts(dest, nil)
	box("安装完成。现在可从开始菜单启动。\n"+dest, 0x40)
	return nil
}
func uninstall(base string) error {
	if _, e := os.Stat(filepath.Join(base, "installed-v18.marker")); e != nil {
		return fmt.Errorf("这是便携版；退出后删除整个专用目录即可。")
	}
	g, e := dataGuard(filepath.Join(base, "data"))
	if e != nil {
		return e
	}
	g.Close()
	ans := box("卸载 Steam Strict Tracker？\n是：保留历史数据库。\n否：同时删除历史数据库。\n取消：不卸载。", 0x23)
	if ans == 2 {
		return nil
	}
	if ans != 6 && ans != 7 {
		return nil
	}
	if ans == 7 && box("确定永久删除 SST 成就历史及账号设置？不影响 Steam 本身。", 0x24) != 6 {
		return nil
	}
	for _, n := range []string{"app", "runtime", "cache", "logs", runtimeName, "webview2"} {
		if e = os.RemoveAll(filepath.Join(base, n)); e != nil {
			return e
		}
	}
	if ans == 7 {
		if e = os.RemoveAll(filepath.Join(base, "data")); e != nil {
			return e
		}
	}
	_ = os.Remove(filepath.Join(base, "installed-v18.marker"))
	_ = hidden("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", `$p=[Environment]::GetFolderPath('Programs');Remove-Item -LiteralPath (Join-Path $p 'Steam Strict Tracker.lnk') -ErrorAction SilentlyContinue`).Run()
	_ = hidden("reg.exe", "delete", uninstallKey, "/f").Run()
	cleanup := hidden("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", `for($i=0;$i -lt 30;$i++){try{Remove-Item -LiteralPath $env:SST_REMOVE -ErrorAction Stop;break}catch{Start-Sleep -Seconds 1}}`)
	cleanup.Env = replaceEnv(os.Environ(), map[string]string{"SST_REMOVE": filepath.Join(base, "SteamStrictTracker.exe")})
	_ = cleanup.Start()
	box("卸载完成。便携包、旧版单独下载文件不在卸载范围内。\n"+base, 0x40)
	return nil
}
func run() error {
	self, e := os.Executable()
	if e != nil {
		return e
	}
	base := filepath.Dir(self)
	guard, e := globalGuard()
	if e != nil {
		return e
	}
	defer closeHandle.Call(guard)
	mode := ""
	if len(os.Args) > 1 {
		mode = os.Args[1]
	}
	if mode == "--install" || mode == "--install-custom" {
		dest := oldBase()
		if mode == "--install-custom" {
			dest = strings.TrimSpace(os.Getenv("SST_INSTALL_DEST"))
		}
		if len(os.Args) > 2 {
			dest = os.Args[2]
		}
		if dest == "" {
			return fmt.Errorf("missing installation directory")
		}
		return install(base, dest)
	}
	if mode == "--uninstall" {
		return uninstall(base)
	}
	for _, n := range []string{"data", "cache", "logs"} {
		if e = os.MkdirAll(filepath.Join(base, n), 0700); e != nil {
			return e
		}
	}
	log, e := os.OpenFile(filepath.Join(base, "logs", "desktop-install.log"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if e != nil {
		return e
	}
	defer log.Close()
	logLine(log, "Starting "+version)
	if mode == "--import-old-data" {
		old := oldBase()
		if old == "" || same(old, base) {
			return fmt.Errorf("没有独立旧版目录")
		}
		src := filepath.Join(old, "data")
		if st, e := os.Stat(src); e != nil || !st.IsDir() {
			return fmt.Errorf("没有找到旧版数据")
		}
		g, e := dataGuard(src)
		if e != nil {
			return e
		}
		defer g.Close()
		g2, e := dataGuard(filepath.Join(base, "data"))
		if e != nil {
			return e
		}
		defer g2.Close()
		n, e := importHistory(src, filepath.Join(base, "data"))
		if e != nil {
			return e
		}
		box(fmt.Sprintf("已复制 %d 个历史文件；已有文件未覆盖。", n), 0x40)
		return nil
	}
	app := filepath.Join(base, "app", version)
	if _, e = os.Stat(filepath.Join(app, "tracker.py")); e != nil {
		return fmt.Errorf("程序目录不完整，请完整解压 ZIP，而非单独复制 EXE")
	}
	if mode == "--prepare-runtime" {
		p := newStartupProgress()
		defer p.Close()
		p.Update("正在准备本地 Python（如缺少将联网下载并校验）…")
		_, e = runtimeFor(base, true, log)
		if e == nil {
			p.Close()
			box("运行库已准备好，可离线启动。", 0x40)
		}
		return e
	}
	// Detect old service before trying migration or starting another service; release probe so Python can lock.
	g, e := dataGuard(filepath.Join(base, "data"))
	if e != nil {
		return e
	}
	g.Close()
	python, e := runtimeFor(base, false, log)
	if e != nil {
		return e
	}
	return serve(base, app, python, log, mode == "--browser", mode == "--edge")
}
func main() {
	if e := run(); e != nil {
		box("启动/操作失败 / Operation failed:\n"+e.Error()+"\n\n日志：软件目录\\logs\\desktop-install.log", 0x10)
	}
}
