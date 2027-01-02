"""Windows resources for the setup window, generated without extra build tools.

The manifest turns on current Windows controls and sharp text on scaled displays.
It requests no elevation. The icon is the Workspace mark.
"""

import shutil
import struct
import zlib
from pathlib import Path

MANIFEST = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<dependency><dependentAssembly><assemblyIdentity type="win32"
 name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
 processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
</dependentAssembly></dependency>
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
<requestedExecutionLevel level="asInvoker" uiAccess="false"/>
</requestedPrivileges></security></trustInfo>
<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
<supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
<dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware>
<dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness>
</windowsSettings></application></assembly>
"""
# Top layer first, in the 34 by 36 view box used by the Workspace.
LAYERS = (
    (0x7FFADD, ((1, 8), (17, 0), (33, 8), (17, 17))),
    (0x47D9B7, ((1, 12), (17, 20), (33, 12), (33, 18), (17, 26), (1, 18))),
    (0x33A995, ((1, 21), (17, 29), (33, 21), (33, 27), (17, 35), (1, 27))),
)
TILE = 0x132D42
SIZES = (16, 24, 32, 48, 64)


def _color(x, y):
    """Color at a point of the unit tile, or None outside its rounded corners."""
    corner = 0.22
    dx, dy = max(corner - x, x - 1 + corner, 0), max(corner - y, y - 1 + corner, 0)
    if dx * dx + dy * dy > corner * corner:
        return None
    px, py = (x - 0.5) * 50 + 17, (y - 0.5) * 50 + 17.5
    for color, points in LAYERS:
        inside = False
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1], strict=True):
            if (ay > py) != (by > py) and px < (bx - ax) * (py - ay) / (by - ay) + ax:
                inside = not inside
        if inside:
            return color
    return TILE


def icon(size, samples=4):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            hits = [
                color
                for j in range(samples)
                for i in range(samples)
                if (
                    color := _color(
                        (x + (i + 0.5) / samples) / size,
                        (y + (j + 0.5) / samples) / size,
                    )
                )
                is not None
            ]
            for shift in (16, 8, 0):
                total = sum(c >> shift & 255 for c in hits)
                rows.append(total // len(hits) if hits else 0)
            rows.append(255 * len(hits) // samples**2)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def resource_object():
    """A COFF object with one .rsrc section: icons, icon group and manifest."""
    images = [icon(size) for size in SIZES]
    group = struct.pack("<HHH", 0, 1, len(SIZES)) + b"".join(
        struct.pack("<BBBBHHIH", size, size, 0, 0, 1, 32, len(data), i)
        for i, (size, data) in enumerate(zip(SIZES, images, strict=True), 1)
    )
    # Resource type: {name: data}. Both levels must be sorted.
    tree = {3: dict(enumerate(images, 1)), 14: {1: group}, 24: {1: MANIFEST}}
    leaves = [
        (kind, name, data) for kind, v in tree.items() for name, data in v.items()
    ]

    def directory(count):
        return struct.pack("<IIHHHH", 0, 0, 0, 0, 0, count)

    names_at = 16 + 8 * len(tree)
    languages_at = names_at + sum(16 + 8 * len(v) for v in tree.values())
    entries_at = languages_at + 24 * len(leaves)
    data_at = entries_at + 16 * len(leaves)
    types, names, languages, entries, blob = directory(len(tree)), b"", b"", b"", b""
    relocations, leaf = b"", 0
    for kind, values in tree.items():
        types += struct.pack("<II", kind, 0x80000000 | names_at + len(names))
        names += directory(len(values))
        for name, data in values.items():
            names += struct.pack("<II", name, 0x80000000 | languages_at + 24 * leaf)
            languages += directory(1)
            languages += struct.pack("<II", 1033, entries_at + 16 * leaf)
            relocations += struct.pack("<IIH", entries_at + 16 * leaf, 0, 3)
            entries += struct.pack("<IIII", data_at + len(blob), len(data), 0, 0)
            blob += data + bytes(-len(data) % 8)
            leaf += 1
    section = types + names + languages + entries + blob
    raw = 20 + 40
    symbols = raw + len(section) + len(relocations)
    return (
        struct.pack("<HHIIIHH", 0x8664, 1, 0, symbols, 1, 0, 0)
        + struct.pack(
            "<8sIIIIIIHHI",
            *(b".rsrc", 0, 0, len(section), raw, raw + len(section)),
            *(0, len(leaves), 0, 0x40000040),
        )
        + section
        + relocations
        + struct.pack("<8sIhHBB", b".rsrc", 0, 1, 0, 3, 0)
        + struct.pack("<I", 4)
    )


def sources(folder):
    """Lay out the Go package beside its embedded runtimes."""
    for name in ("bootstrap.py", "wizard.go", "ui.go", "native.go"):
        shutil.copyfile(Path("installer") / name, folder / name)
    (folder / "go.mod").write_text("module dipsetup\n\ngo 1.24\n", encoding="ascii")
    (folder / "resources_windows_amd64.syso").write_bytes(resource_object())
