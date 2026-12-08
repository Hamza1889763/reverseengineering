import struct
import zipfile

import pytest

from app.services.detect import UnsupportedFile, detect
from app.services.storage import safe_join


def make_pe(path, machine=0x8664, dotnet=False, pe32plus=True):
    e_lfanew = 0x80
    opt_size = 240 if pe32plus else 224
    data = bytearray(e_lfanew + 24 + opt_size)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, e_lfanew)
    data[e_lfanew:e_lfanew + 4] = b"PE\x00\x00"
    struct.pack_into("<HHIIIHH", data, e_lfanew + 4, machine, 3, 0, 0, 0, opt_size, 0x0102)
    opt = e_lfanew + 24
    struct.pack_into("<H", data, opt, 0x20B if pe32plus else 0x10B)
    struct.pack_into("<H", data, opt + 68, 3)
    dd = opt + (112 if pe32plus else 96)
    struct.pack_into("<I", data, dd - 4, 16)
    if dotnet:
        struct.pack_into("<II", data, dd + 14 * 8, 0x2008, 0x48)
    path.write_bytes(bytes(data))


def test_native_x64(tmp_path):
    p = tmp_path / "a.exe"
    make_pe(p)
    d = detect(p)
    assert (d.file_format, d.app_type, d.architecture) == ("pe", "native_pe", "x86_64")
    assert d.facts["subsystem"] == "Windows console"


def test_dotnet_x86(tmp_path):
    p = tmp_path / "a.exe"
    make_pe(p, machine=0x14C, dotnet=True, pe32plus=False)
    d = detect(p)
    assert d.app_type == "dotnet_pe" and d.architecture == "x86" and d.facts["pe_type"] == "PE32"


def test_apk(tmp_path):
    p = tmp_path / "a.apk"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("AndroidManifest.xml", b"\x03\x00")
        z.writestr("classes.dex", b"dex\n035\x00")
        z.writestr("lib/arm64-v8a/libfoo.so", b"\x7fELF")
        z.writestr("lib/x86_64/libfoo.so", b"\x7fELF")
    d = detect(p)
    assert d.app_type == "android_apk"
    assert d.facts["native_abis"] == ["arm64-v8a", "x86_64"]
    assert d.facts["dex_files"] == ["classes.dex"]


def test_zip_not_apk(tmp_path):
    p = tmp_path / "a.apk"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("readme.txt", "hi")
    with pytest.raises(UnsupportedFile):
        detect(p)


def test_garbage(tmp_path):
    p = tmp_path / "a.exe"
    p.write_bytes(b"hello world")
    with pytest.raises(UnsupportedFile):
        detect(p)


def test_safe_join_blocks_traversal(tmp_path):
    assert safe_join(tmp_path, "a/b.txt") == (tmp_path / "a" / "b.txt").resolve()
    for bad in ("../x", "/etc/passwd", "a/../../x"):
        with pytest.raises(ValueError):
            safe_join(tmp_path, bad)
