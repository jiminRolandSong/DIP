"""User-bound protection for the native Agent, loaded only on Windows x64."""

import ctypes as c
import os
from ctypes import wintypes as w
from pathlib import Path

# An explicit protected DACL for this directory, files and child directories.
# OW is the Windows owner-rights SID. SYSTEM can perform local recovery.
ACL = "D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)"


class Attributes(c.Structure):
    _fields_ = [("length", w.DWORD), ("descriptor", w.LPVOID), ("inherit", w.BOOL)]


class Blob(c.Structure):
    _fields_ = [("size", w.DWORD), ("pointer", w.LPVOID)]


def protect(data: bytes, *, decrypt=False) -> bytes:
    """DPAPI uses the current sign-in identity, with no UI or machine-wide flag."""
    api = c.WinDLL("crypt32")
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    src = c.create_string_buffer(data)
    value = Blob(len(data), c.addressof(src))
    result = Blob()
    if not fn(c.byref(value), None, None, None, None, 1, c.byref(result)):
        raise ValueError("Cannot open private profile")
    try:
        return c.string_at(result.pointer, result.size)
    finally:
        c.memset(result.pointer, 0, result.size)
        c.WinDLL("kernel32").LocalFree(w.LPVOID(result.pointer))


def local_path(path: Path):
    # Block UNC, device paths, alternate streams and network drives.
    if (
        not path.is_absolute()
        or len(path.drive) != 2
        or ":" in str(path)[2:]
        or c.WinDLL("kernel32").GetDriveTypeW(path.anchor) != 3
        or path.resolve() != path
    ):
        raise ValueError("Expected a local fixed disk")


def check_directory(path: Path):
    local_path(path)
    if not path.is_dir() or path.is_junction() or path.is_symlink():
        raise ValueError("Expected a private directory")
    api = c.WinDLL("advapi32")
    descriptor = w.LPVOID()
    text = w.LPWSTR()
    if api.GetNamedSecurityInfoW(
        str(path), 1, 4, None, None, None, None, c.byref(descriptor)
    ):
        raise ValueError("Unable to read directory ACL")
    try:
        if (
            not api.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                descriptor, 1, 4, c.byref(text), None
            )
            or text.value != ACL
        ):
            raise ValueError("Unexpected directory ACL")
    finally:
        free = c.WinDLL("kernel32").LocalFree
        free(text)
        free(descriptor)


def private(path: Path, *, fresh=False):
    local_path(path)
    if fresh or not os.path.lexists(path):
        descriptor = w.LPVOID()
        if not c.WinDLL(
            "advapi32"
        ).ConvertStringSecurityDescriptorToSecurityDescriptorW(
            ACL, 1, c.byref(descriptor), None
        ):
            raise ValueError("Invalid ACL")
        try:
            attrs = Attributes(c.sizeof(Attributes), descriptor, False)
            if not c.WinDLL("kernel32").CreateDirectoryW(str(path), c.byref(attrs)):
                raise ValueError("Cannot create private directory")
        finally:
            c.WinDLL("kernel32").LocalFree(descriptor)
    check_directory(path)
