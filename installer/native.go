// Extract the signed-in user's embedded runtime to a fresh local directory.
// Use absolute executables and an isolated Python import path. Never use PATH
// to find Python, invoke a shell or persist input in the extracted application.
package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

//go:embed windows.zip
var windows []byte

func unpack(dir string, payload []byte) error {
	archive, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, entry := range archive.File {
		rel := filepath.FromSlash(entry.Name)
		if !filepath.IsLocal(rel) || !entry.Mode().IsRegular() {
			return errors.New("invalid archive path")
		}
		path := filepath.Join(dir, rel)
		if err = os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			return err
		}
		in, err := entry.Open()
		if err != nil {
			return err
		}
		out, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			in.Close()
			return err
		}
		_, err = io.Copy(out, in)
		in.Close()
		closed := out.Close()
		if err != nil {
			return err
		}
		if closed != nil {
			return closed
		}
	}
	return nil
}

func native(data []byte, cancel <-chan struct{}) int {
	base := os.Getenv("LOCALAPPDATA")
	if !filepath.IsAbs(base) || strings.HasPrefix(base, "\\") {
		return 1
	}
	dir, err := os.MkdirTemp(base, "DIP-runtime-")
	if err != nil {
		return 1
	}
	defer os.RemoveAll(dir)
	if unpack(dir, windows) != nil {
		return 1
	}
	cmd := exec.Command(filepath.Join(dir, "python.exe"), "-IB", filepath.Join(dir, "desktop.py"))
	cmd.Dir = dir
	cmd.Stdin = bytes.NewReader(data)
	return execute(cmd, cancel)
}
