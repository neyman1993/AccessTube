"""Build a self-contained portable Windows folder in dist/AccessTube."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_APP = ROOT / "dist" / "AccessTube"


def _write_version_file(target_path: Path) -> None:
    """Generate PyInstaller Win32 VS_VERSION_INFO file from app.version.APP_VERSION."""
    sys.path.insert(0, str(ROOT))
    from app.version import APP_VERSION

    nums = [int(p) for p in APP_VERSION.split(".") if p.isdigit()]
    while len(nums) < 4:
        nums.append(0)
    ver_tuple = tuple(nums[:4])
    ver_str = f"{ver_tuple[0]}.{ver_tuple[1]}.{ver_tuple[2]}.{ver_tuple[3]}"
    content = f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [
            StringStruct('CompanyName', 'Neyman Agayev'),
            StringStruct('FileDescription', 'AccessTube - Accessible Portable YouTube & Music Client'),
            StringStruct('FileVersion', '{ver_str}'),
            StringStruct('InternalName', 'AccessTube'),
            StringStruct('LegalCopyright', 'Neyman Agayev (neyman.agayev@gmail.com)'),
            StringStruct('OriginalFilename', 'AccessTube.exe'),
            StringStruct('ProductName', 'AccessTube'),
            StringStruct('ProductVersion', '{APP_VERSION}'),
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    target_path.write_text(content, encoding="utf-8")


def _pe_machine(path: Path) -> int:
    import struct

    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        return 0
    off = struct.unpack_from("<I", data, 0x3C)[0]
    if off + 6 > len(data) or data[off : off + 4] != b"PE\x00\x00":
        return 0
    return struct.unpack_from("<H", data, off + 4)[0]


def main() -> None:
    ver_file = ROOT / "_pyi_version_info.txt"
    _write_version_file(ver_file)
    is_x86 = sys.maxsize <= 2**32
    expected_machine = 0x014C if is_x86 else 0x8664
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        str(ROOT / "AccessTube.spec"),
    ]
    print(f"Running ({'x86' if is_x86 else 'x64'}):", " ".join(cmd))
    try:
        subprocess.run(cmd, cwd=str(ROOT), check=True)
    finally:
        ver_file.unlink(missing_ok=True)

    # Fallback copy in case spec ran without external folders, plus PE bitness verification
    src_bin = (ROOT / "x86") if is_x86 else (ROOT / "bin")
    if is_x86 and (src_bin / "bin").is_dir():
        src_bin = src_bin / "bin"
    if src_bin.is_dir() and not (DIST_APP / "bin" / "libmpv-2.dll").is_file():
        dst_bin = DIST_APP / "bin"
        if dst_bin.exists():
            shutil.rmtree(dst_bin)
        shutil.copytree(src_bin, dst_bin, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    for sub in ("data", "downloads", "bin/ytdlp_ext"):
        (DIST_APP / sub).mkdir(parents=True, exist_ok=True)

    exe_path = DIST_APP / "AccessTube.exe"
    if exe_path.is_file():
        m = _pe_machine(exe_path)
        if m != expected_machine:
            raise RuntimeError(f"AccessTube.exe PE machine mismatch: got 0x{m:04x}, expected 0x{expected_machine:04x}")
    for bin_file in (DIST_APP / "bin").rglob("*"):
        if bin_file.is_file() and bin_file.suffix.lower() in (".exe", ".dll"):
            m = _pe_machine(bin_file)
            if m and m != expected_machine:
                raise RuntimeError(
                    f"Binary PE machine mismatch for {bin_file.name}: got 0x{m:04x}, expected 0x{expected_machine:04x}"
                )

    print("Portable build ready at:", DIST_APP)


if __name__ == "__main__":
    main()
