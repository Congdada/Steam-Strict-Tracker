package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestLaunchArgs(t *testing.T) {
	app := `C:\Users\测试 User\AppData\Local\SteamStrictTracker\app\1.6.1`
	a := launchArgs(app)
	if len(a) != 4 || a[3] != filepath.Join(app, "tracker.py") || strings.ContainsAny(a[2], "\t\r\n") {
		t.Fatalf("invalid args: %q", a)
	}
	if strings.Contains(a[2], app) {
		t.Fatal("path embedded in Python code")
	}
}
func TestLaunchIsolatedPython(t *testing.T) {
	py, e := exec.LookPath("python3")
	if e != nil {
		t.Skip("python3 unavailable")
	}
	app := filepath.Join(t.TempDir(), "Steam 测试 space")
	if e = os.Mkdir(app, 0755); e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(filepath.Join(app, "helper.py"), []byte("VALUE='launch ok'\n"), 0644); e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(filepath.Join(app, "tracker.py"), []byte("import helper\nassert __name__ == '__main__'\nprint(helper.VALUE)\n"), 0644); e != nil {
		t.Fatal(e)
	}
	b, e := exec.Command(py, launchArgs(app)...).CombinedOutput()
	if e != nil || strings.TrimSpace(string(b)) != "launch ok" {
		t.Fatalf("%s %v", b, e)
	}
}

func TestRuntimeReady(t *testing.T) {
	root := t.TempDir()
	if runtimeReady(root) {
		t.Fatal("empty runtime should not be ready")
	}
	if e := os.WriteFile(filepath.Join(root, "runtime.sha256"), []byte(runtimeHash), 0644); e != nil {
		t.Fatal(e)
	}
	if runtimeReady(root) {
		t.Fatal("missing exe should not be ready")
	}
	if e := os.WriteFile(filepath.Join(root, "python.exe"), []byte("test"), 0644); e != nil {
		t.Fatal(e)
	}
	if !runtimeReady(root) {
		t.Fatal("runtime marker and exe should be ready")
	}
	if e := os.WriteFile(filepath.Join(root, "runtime.sha256"), []byte("bad"), 0644); e != nil {
		t.Fatal(e)
	}
	if runtimeReady(root) {
		t.Fatal("wrong marker should not be ready")
	}
}
