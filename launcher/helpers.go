package main

import (
	_ "embed"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strings"
)

func validLocalURL(s string) bool {
	u, e := url.Parse(s)
	return e == nil && u.Scheme == "http" && u.Hostname() == "127.0.0.1" && u.Port() != "" && u.User == nil && u.Path == "/" && u.Fragment == ""
}
func replaceEnv(env []string, values map[string]string) []string {
	out := []string{}
	for _, v := range env {
		k, _, _ := strings.Cut(v, "=")
		skip := false
		for x := range values {
			if strings.EqualFold(k, x) {
				skip = true
				break
			}
		}
		if !skip {
			out = append(out, v)
		}
	}
	for k, v := range values {
		out = append(out, k+"="+v)
	}
	return out
}
func copyFile(src, dst string) error {
	st, e := os.Lstat(src)
	if e != nil {
		return e
	}
	if !st.Mode().IsRegular() {
		return fmt.Errorf("refusing non-regular file %s", src)
	}
	if e = os.MkdirAll(filepath.Dir(dst), 0700); e != nil {
		return e
	}
	f, e := os.Open(src)
	if e != nil {
		return e
	}
	defer f.Close()
	tmp, e := os.CreateTemp(filepath.Dir(dst), "sst-copy-")
	if e != nil {
		return e
	}
	defer os.Remove(tmp.Name())
	_, e = io.Copy(tmp, f)
	ce := tmp.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return os.Rename(tmp.Name(), dst)
}
func copyTree(src, dst string) error {
	return filepath.WalkDir(src, func(path string, d os.DirEntry, e error) error {
		if e != nil {
			return e
		}
		rel, e := filepath.Rel(src, path)
		if e != nil {
			return e
		}
		target := filepath.Join(dst, rel)
		if d.IsDir() {
			return os.MkdirAll(target, 0700)
		}
		if d.Type()&os.ModeSymlink != 0 {
			return fmt.Errorf("refusing link %s", path)
		}
		return copyFile(path, target)
	})
}
func importHistory(src, dst string) (int, error) {
	entries, e := os.ReadDir(src)
	if e != nil {
		return 0, e
	}
	n := 0
	for _, f := range entries {
		name := f.Name()
		if f.IsDir() || (!strings.HasSuffix(name, ".json") && name != "last_profile.txt") {
			continue
		}
		target := filepath.Join(dst, name)
		if _, e = os.Stat(target); e == nil {
			continue
		} else if !os.IsNotExist(e) {
			return n, e
		}
		if e = copyFile(filepath.Join(src, name), target); e != nil {
			return n, e
		}
		n++
	}
	return n, nil
}

//go:embed VERSION
var versionFile string
var version = strings.TrimSpace(versionFile)

// Isolate the app window from the ordinary browser profile. Edge may ignore
// some switches on managed or future builds; do not modify global policies.
func edgeAppArgs(base, home string) []string {
	return []string{"--app=" + home, "--user-data-dir=" + filepath.Join(base, "cache", "edge-guest-profile"), "--guest", "--disable-sync", "--no-first-run", "--no-default-browser-check", "--disable-background-mode"}
}
