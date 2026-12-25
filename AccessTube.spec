# -*- mode: python ; coding: utf-8 -*-
import shutil
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = Path(SPECPATH).resolve()
IS_X86 = sys.maxsize <= 2**32

# Automatically pick 32-bit binaries from x86/ on 32-bit Python, or 64-bit bin/ from project root on 64-bit Python.
BIN_SOURCE_DIR = (ROOT / "x86") if IS_X86 else (ROOT / "bin")
if IS_X86 and (BIN_SOURCE_DIR / "bin").is_dir():
    BIN_SOURCE_DIR = BIN_SOURCE_DIR / "bin"

VER_FILE = ROOT / "_pyi_version_info.txt"

datas = [
    (str(ROOT / "app" / "locales"), "app/locales"),
    (str(ROOT / "app" / "docs"), "app/docs"),
]
binaries = []
hiddenimports = ["mpv", "win32com.client", "pythoncom", "pywintypes"]
datas += collect_data_files("certifi")
for pkg in ("accessible_output2", "yt_dlp", "yt_dlp_ejs", "googleapiclient", "edge_tts", "py7zr"):
    tmp_ret = collect_all(pkg)
    datas += tmp_ret[0]
    binaries += tmp_ret[1]
    hiddenimports += tmp_ret[2]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AccessTube",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=str(VER_FILE) if VER_FILE.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="AccessTube",
)

# Copy portable runtime folders right next to AccessTube.exe
dist_app = Path(DISTPATH) / "AccessTube"
if dist_app.is_dir():
    dst_bin = dist_app / "bin"
    if BIN_SOURCE_DIR.is_dir():
        if dst_bin.exists():
            shutil.rmtree(dst_bin)
        shutil.copytree(
            BIN_SOURCE_DIR,
            dst_bin,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for folder_name, src_dir in (
        ("docs", ROOT / "app" / "docs"),
        ("locales", ROOT / "app" / "locales"),
    ):
        dst_dir = dist_app / folder_name
        if dst_dir.exists():
            shutil.rmtree(dst_dir)
        shutil.copytree(src_dir, dst_dir)
    for sub in ("data", "downloads", "bin/ytdlp_ext"):
        (dist_app / sub).mkdir(parents=True, exist_ok=True)
