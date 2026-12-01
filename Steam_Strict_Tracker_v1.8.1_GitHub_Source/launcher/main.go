package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const runtimeURL = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
const runtimeHash = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"

func runtimeReady(root string) bool {
	b, e := os.ReadFile(filepath.Join(root, "runtime.sha256"))
	if e != nil || strings.TrimSpace(string(b)) != runtimeHash {
		return false
	}
	st, e := os.Stat(filepath.Join(root, "python.exe"))
	return e == nil && !st.IsDir() && st.Size() > 0
}

func installRuntime(root string) (string, error) {
	python := filepath.Join(root, "python.exe")
	if runtimeReady(root) {
		return python, nil
	}
	fmt.Println("Downloading private Python runtime from python.org (about 11 MB)...")
	client := &http.Client{Timeout: 3 * time.Minute, CheckRedirect: func(r *http.Request, via []*http.Request) error {
		if r.URL.Scheme != "https" || r.URL.Hostname() != "www.python.org" || len(via) > 5 {
			return fmt.Errorf("unexpected redirect")
		}
		return nil
	}}
	r, e := client.Get(runtimeURL)
	if e != nil {
		return "", e
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		return "", fmt.Errorf("HTTP %d", r.StatusCode)
	}
	b, e := io.ReadAll(io.LimitReader(r.Body, 32<<20))
	if e != nil {
		return "", e
	}
	h := sha256.Sum256(b)
	if hex.EncodeToString(h[:]) != runtimeHash {
		return "", fmt.Errorf("Python archive checksum mismatch; not installed")
	}
	z, e := zip.NewReader(bytes.NewReader(b), int64(len(b)))
	if e != nil {
		return "", e
	}
	tmp, e := os.MkdirTemp(filepath.Dir(root), "python-stage-")
	if e != nil {
		return "", e
	}
	defer os.RemoveAll(tmp)
	for _, f := range z.File {
		if filepath.Base(f.Name) != f.Name || strings.ContainsAny(f.Name, "/\\:") || f.FileInfo().IsDir() {
			return "", fmt.Errorf("unexpected archive path")
		}
		if f.UncompressedSize64 > 32<<20 {
			return "", fmt.Errorf("archive member too large")
		}
		rd, e := f.Open()
		if e != nil {
			return "", e
		}
		data, e := io.ReadAll(io.LimitReader(rd, 32<<20))
		rd.Close()
		if e != nil {
			return "", e
		}
		if e = os.WriteFile(filepath.Join(tmp, f.Name), data, 0644); e != nil {
			return "", e
		}
	}
	if _, e = os.Stat(filepath.Join(tmp, "python.exe")); e != nil {
		return "", e
	}
	if e = os.WriteFile(filepath.Join(tmp, "runtime.sha256"), []byte(runtimeHash), 0644); e != nil {
		return "", e
	}
	if e = os.RemoveAll(root); e != nil {
		return "", e
	}
	if e = os.Rename(tmp, root); e != nil {
		return "", e
	}
	return python, nil
}

// Pass the actual script path as its own argument; do not embed Windows paths in Python code.
func launchArgs(app string) []string {
	return []string{"-I", "-c", "import sys,runpy,pathlib; p=pathlib.Path(sys.argv[1]); sys.path.insert(0,str(p.parent)); runpy.run_path(str(p),run_name='__main__')", filepath.Join(app, "tracker.py")}
}
