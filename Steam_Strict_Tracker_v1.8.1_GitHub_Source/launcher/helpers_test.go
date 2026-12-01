package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestLocalURL(t *testing.T) {
	for _, s := range []string{"https://127.0.0.1:80/", "http://evil.com:80/", "http://user@127.0.0.1:80/", "http://127.0.0.1/", "http://127.0.0.1:80/evil"} {
		if validLocalURL(s) {
			t.Fatal(s)
		}
	}
	if !validLocalURL("http://127.0.0.1:42555/?lang=zh") {
		t.Fatal("valid ready rejected")
	}
}
func TestReplaceEnv(t *testing.T) {
	got := strings.Join(replaceEnv([]string{"PATH=x", "steam_tracker_data_dir=old"}, map[string]string{"STEAM_TRACKER_DATA_DIR": "new"}), ";")
	if strings.Contains(got, "old") || !strings.Contains(got, "STEAM_TRACKER_DATA_DIR=new") {
		t.Fatal(got)
	}
}
func TestImportHistory(t *testing.T) {
	src, dst := t.TempDir(), t.TempDir()
	for _, n := range []string{"76561198000000000.json", "76561198000000000.collections.json", "preferences.json", "last_profile.txt", "running.lock", "a.tmp"} {
		if e := os.WriteFile(filepath.Join(src, n), []byte("old"), 0600); e != nil {
			t.Fatal(e)
		}
	}
	os.WriteFile(filepath.Join(dst, "preferences.json"), []byte("new"), 0600)
	n, e := importHistory(src, dst)
	if e != nil || n != 3 {
		t.Fatalf("%d %v", n, e)
	}
	b, _ := os.ReadFile(filepath.Join(dst, "preferences.json"))
	if string(b) != "new" {
		t.Fatal("overwritten")
	}
	if _, e = os.Stat(filepath.Join(dst, "running.lock")); !os.IsNotExist(e) {
		t.Fatal("copied lock")
	}
}
func TestCopyTree(t *testing.T) {
	src, dst := t.TempDir(), t.TempDir()
	os.Mkdir(filepath.Join(src, "sub"), 0700)
	os.WriteFile(filepath.Join(src, "sub", "a"), []byte("value"), 0600)
	if e := copyTree(src, dst); e != nil {
		t.Fatal(e)
	}
	b, e := os.ReadFile(filepath.Join(dst, "sub", "a"))
	if e != nil || string(b) != "value" {
		t.Fatal(e)
	}
}

func TestEdgeGuestIsolation(t *testing.T) {
	base := filepath.Join(t.TempDir(), "SST")
	args := edgeAppArgs(base, "http://127.0.0.1:12345/?lang=zh")
	joined := strings.Join(args, "\n")
	for _, expected := range []string{"--guest", "--disable-sync", "--no-first-run", "--user-data-dir=" + filepath.Join(base, "cache", "edge-guest-profile"), "--app=http://127.0.0.1:12345/?lang=zh"} {
		if !strings.Contains(joined, expected) {
			t.Fatalf("Missing %s", expected)
		}
	}
	if strings.Contains(joined, "--disable-web-security") || strings.Contains(joined, "--no-sandbox") {
		t.Fatal("unsafe flags")
	}
	if version != "1.8.1" {
		t.Fatal(version)
	}
}
