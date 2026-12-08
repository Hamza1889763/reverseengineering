"""Static file-format identification. Parses headers only; never executes anything."""
from __future__ import annotations

import hashlib
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO


class UnsupportedFile(ValueError):
    pass


@dataclass
class Detection:
    file_format: str  # apk | pe
    app_type: str  # android_apk | dotnet_pe | native_pe
    architecture: str | None
    facts: dict = field(default_factory=dict)


PE_MACHINES = {
    0x014C: "x86",
    0x8664: "x86_64",
    0x01C0: "ARM",
    0x01C4: "ARMv7 (Thumb-2)",
    0xAA64: "ARM64",
    0x0200: "IA-64",
}

APK_ABIS = ("armeabi", "armeabi-v7a", "arm64-v8a", "x86", "x86_64", "mips", "mips64", "riscv64")


def hash_stream(f: BinaryIO) -> dict[str, str]:
    md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
    for chunk in iter(lambda: f.read(1 << 20), b""):
        md5.update(chunk)
        sha1.update(chunk)
        sha256.update(chunk)
    return {"md5": md5.hexdigest(), "sha1": sha1.hexdigest(), "sha256": sha256.hexdigest()}


def detect(path: Path) -> Detection:
    with path.open("rb") as f:
        magic = f.read(4)
    if magic[:2] == b"MZ":
        return _detect_pe(path)
    if magic == b"PK\x03\x04":
        return _detect_apk(path)
    raise UnsupportedFile("File is neither a PE executable (MZ header) nor an APK (ZIP header).")


def _detect_apk(path: Path) -> Detection:
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise UnsupportedFile(f"Corrupt ZIP/APK: {e}") from e
    with zf:
        names = zf.namelist()
    nameset = set(names)
    if "AndroidManifest.xml" not in nameset:
        raise UnsupportedFile("ZIP file has no AndroidManifest.xml, so it is not an APK.")
    dex = sorted(n for n in names if n.startswith("classes") and n.endswith(".dex") and "/" not in n)
    abis = sorted({n.split("/")[1] for n in names if n.startswith("lib/") and n.count("/") >= 2
                   and n.split("/")[1] in APK_ABIS})
    native_libs = sorted(n for n in names if n.startswith("lib/") and n.endswith(".so"))
    arch = ", ".join(abis) if abis else "Dalvik bytecode only (architecture-independent)"
    facts = {
        "entry_count": len(names),
        "dex_files": dex,
        "native_abis": abis,
        "native_libraries": native_libs[:500],
        "signature_files": sorted(n for n in names if n.startswith("META-INF/") and
                                  n.rsplit(".", 1)[-1] in ("RSA", "DSA", "EC", "SF")),
        "has_resources_arsc": "resources.arsc" in nameset,
        "has_kotlin_metadata": any(n.startswith("kotlin/") or n.endswith(".kotlin_module") for n in names),
        "has_flutter": any("libflutter.so" in n for n in names),
        "has_react_native": any("libreactnativejni.so" in n or n.endswith("index.android.bundle")
                                for n in names),
        "has_unity": any("libunity.so" in n for n in names),
        "has_xamarin": any(n.startswith("assemblies/") and n.endswith(".dll") for n in names),
    }
    return Detection("apk", "android_apk", arch, facts)


def _detect_pe(path: Path) -> Detection:
    data = path.open("rb").read(4096)
    if len(data) < 0x40:
        raise UnsupportedFile("Truncated MZ header.")
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    with path.open("rb") as f:
        f.seek(e_lfanew)
        hdr = f.read(24 + 240)
    if hdr[:4] != b"PE\x00\x00":
        raise UnsupportedFile("MZ file without a PE signature (DOS executable?) is not supported.")
    machine, n_sections, timestamp, _, _, opt_size, characteristics = struct.unpack_from("<HHIIIHH", hdr, 4)
    opt = hdr[24:24 + opt_size]
    magic = struct.unpack_from("<H", opt, 0)[0] if len(opt) >= 2 else 0
    pe_kind = {0x10B: "PE32", 0x20B: "PE32+"}.get(magic, "unknown")
    # data directories: offset 96 (PE32) / 112 (PE32+); entry 14 = CLR runtime header
    dd_off = 96 if magic == 0x10B else 112
    clr_rva = 0
    subsystem = None
    if len(opt) >= dd_off:
        subsystem = struct.unpack_from("<H", opt, 68)[0]
        num_dirs = struct.unpack_from("<I", opt, dd_off - 4)[0]
        if num_dirs > 14 and len(opt) >= dd_off + 15 * 8:
            clr_rva = struct.unpack_from("<I", opt, dd_off + 14 * 8)[0]
    is_dotnet = clr_rva != 0
    arch = PE_MACHINES.get(machine, f"unknown (0x{machine:04x})")
    import_rva = 0
    if len(opt) >= dd_off + 16:
        import_rva = struct.unpack_from("<I", opt, dd_off + 8)[0]
    sections, imports, import_error = [], {}, None
    try:
        sections = _read_sections(path, e_lfanew + 24 + opt_size, n_sections)
        if import_rva:
            imports = _read_imports(path, sections, import_rva, magic == 0x20B)
    except (struct.error, ValueError, OSError) as e:
        import_error = f"Could not fully parse import table: {e}"
    facts = {
        "pe_type": pe_kind,
        "machine": f"0x{machine:04x}",
        "timestamp": timestamp,
        "is_dll": bool(characteristics & 0x2000),
        "subsystem": {2: "Windows GUI", 3: "Windows console", 1: "native"}.get(subsystem, subsystem),
        "is_dotnet": is_dotnet,
        "sections": [{"name": s["name"], "virtual_size": s["vsize"], "raw_size": s["rsize"]} for s in sections],
        "imports": imports,
    }
    if import_error:
        facts["import_parse_error"] = import_error
    return Detection("pe", "dotnet_pe" if is_dotnet else "native_pe", arch, facts)


def _read_sections(path: Path, offset: int, count: int) -> list[dict]:
    with path.open("rb") as f:
        f.seek(offset)
        raw = f.read(40 * min(count, 96))
    out = []
    for i in range(len(raw) // 40):
        name, vsize, va, rsize, rptr = struct.unpack_from("<8sIIII", raw, i * 40)
        out.append({"name": name.rstrip(b"\x00").decode("latin-1"), "vsize": vsize, "va": va,
                    "rsize": rsize, "rptr": rptr})
    return out


def _rva_to_offset(sections: list[dict], rva: int) -> int:
    for s in sections:
        if s["va"] <= rva < s["va"] + max(s["vsize"], s["rsize"]):
            return s["rptr"] + (rva - s["va"])
    raise ValueError(f"RVA 0x{rva:x} is outside all sections")


def _read_imports(path: Path, sections: list[dict], import_rva: int, pe32plus: bool,
                  max_dlls: int = 300, max_funcs: int = 3000) -> dict[str, list[str]]:
    """Import directory -> {dll: [function names or #ordinals]}. Bounded to resist malformed files."""
    size = path.stat().st_size
    thunk_size, ord_flag = (8, 1 << 63) if pe32plus else (4, 1 << 31)
    imports: dict[str, list[str]] = {}
    total = 0

    def cstr(f, off: int, limit: int = 256) -> str:
        if not 0 <= off < size:
            raise ValueError("string offset out of range")
        f.seek(off)
        return f.read(limit).split(b"\x00", 1)[0].decode("latin-1")

    with path.open("rb") as f:
        desc_off = _rva_to_offset(sections, import_rva)
        for i in range(max_dlls):
            f.seek(desc_off + i * 20)
            d = f.read(20)
            if len(d) < 20:
                break
            oft, _, _, name_rva, ft = struct.unpack("<IIIII", d)
            if not (oft or name_rva or ft):
                break
            dll = cstr(f, _rva_to_offset(sections, name_rva))
            funcs: list[str] = []
            thunk = _rva_to_offset(sections, oft or ft)
            while total < max_funcs:
                f.seek(thunk)
                t = f.read(thunk_size)
                if len(t) < thunk_size:
                    break
                val = int.from_bytes(t, "little")
                if val == 0:
                    break
                if val & ord_flag:
                    funcs.append(f"#{val & 0xFFFF}")
                else:
                    funcs.append(cstr(f, _rva_to_offset(sections, val & 0x7FFFFFFF) + 2))
                thunk += thunk_size
                total += 1
            imports[dll] = funcs
    return imports
