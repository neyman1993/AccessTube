from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any


def get_app_dir() -> Path:
    """Return the portable application root directory."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_DIR = get_app_dir()
BIN_DIR = APP_DIR / (
    "x86"
    if (not getattr(sys, "frozen", False) and sys.maxsize <= 2**32 and (APP_DIR / "x86").is_dir())
    else "bin"
)
BIN_DEPS_DIR = BIN_DIR / "deps"
DATA_DIR = APP_DIR / "data"
YTDLP_EXT_DIR = BIN_DIR / "ytdlp_ext"
LOCALES_DIR = Path(__file__).resolve().parent / "locales"
USER_LOCALES_DIR = APP_DIR / "locales"
DATA_LOCALES_DIR = DATA_DIR / "locales"
DOCS_DIR = APP_DIR / "docs" if (APP_DIR / "docs").is_dir() else (Path(__file__).resolve().parent / "docs")
DEFAULT_DOWNLOADS_DIR = APP_DIR / "downloads"


def resolve_download_folder(configured: str | None) -> Path:
    """Resolve download folder cleanly, keeping default 'downloads' portable across moves."""
    raw = (configured or "").strip()
    if not raw or raw.lower() == "downloads":
        return APP_DIR / "downloads"
    p = Path(raw)
    if not p.is_absolute():
        return APP_DIR / p
    # If config carried an old build folder's ...\YouTubeClient\downloads path that no longer matches APP_DIR
    parts_low = [part.lower() for part in p.parts]
    if parts_low[-2:] == ["youtubeclient", "downloads"] and p.parent.resolve() != APP_DIR.resolve():
        return APP_DIR / "downloads"
    return p


def resolve_cookies_file(configured: str | None) -> str:
    """Resolve cookies.txt cleanly across portable folder moves."""
    raw = (configured or "").strip()
    if raw:
        p = Path(raw)
        if not p.is_absolute():
            p = APP_DIR / p
        if p.is_file():
            return str(p)
    fallback = DATA_DIR / "cookies.txt"
    if fallback.is_file():
        return str(fallback)
    return ""


def ensure_portable_dirs() -> None:
    """Create required portable directories if missing."""
    for d in (BIN_DIR, DATA_DIR, YTDLP_EXT_DIR, USER_LOCALES_DIR, DEFAULT_DOWNLOADS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _parse_pe_layout(data: bytes) -> tuple[bool, int, Any] | None:
    """Return (is_64bit, data_directory_offset, rva_to_off_fn) for a valid PE file."""
    import struct

    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if e_lfanew + 24 > len(data) or data[e_lfanew : e_lfanew + 4] != b"PE\x00\x00":
        return None
    _, num_sections, _, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, e_lfanew + 4)
    opt_off = e_lfanew + 24
    if opt_off + opt_size > len(data):
        return None
    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic not in (0x10B, 0x20B):
        return None
    is_64 = magic == 0x20B
    dd_off = opt_off + (112 if is_64 else 96)
    sec_off = opt_off + opt_size
    if sec_off + num_sections * 40 > len(data):
        return None
    sections = [struct.unpack_from("<8sIIII", data, sec_off + i * 40)[1:5] for i in range(num_sections)]

    def _rva_to_off(rva: int) -> int | None:
        for vsize, va, rsize, rptr in sections:
            if va <= rva < va + max(vsize, rsize):
                return rptr + (rva - va)
        return None

    return is_64, dd_off, _rva_to_off


def get_pe_imported_dlls(dll_path: Path) -> list[str]:
    """Return static PE DLL import names for diagnostics on Windows DLL load failures."""
    import struct

    data = dll_path.read_bytes()
    parsed = _parse_pe_layout(data)
    if parsed is None:
        return []
    _is_64, dd_off, _rva_to_off = parsed
    imp_rva, _ = struct.unpack_from("<II", data, dd_off + 8)
    if not imp_rva:
        return []

    dlls: list[str] = []
    off = _rva_to_off(imp_rva)
    while off is not None and off + 20 <= len(data):
        ilt, ts, fc, name_rva, ft = struct.unpack_from("<IIIII", data, off)
        if not (ilt or ts or fc or name_rva or ft):
            break
        noff = _rva_to_off(name_rva)
        if noff is not None:
            end = data.find(b"\x00", noff)
            if end != -1:
                dlls.append(data[noff:end].decode("ascii", "replace"))
        off += 20
    return dlls


def get_pe_imported_symbols(dll_path: Path, target_dll: str) -> list[str]:
    """Return static PE imported function names from a specific DLL (e.g. vulkan-1.dll)."""
    import struct

    data = dll_path.read_bytes()
    parsed = _parse_pe_layout(data)
    if parsed is None:
        return []
    is_64, dd_off, _rva_to_off = parsed
    imp_rva, _ = struct.unpack_from("<II", data, dd_off + 8)
    if not imp_rva:
        return []

    target_low = target_dll.strip().lower()
    syms: list[str] = []
    off = _rva_to_off(imp_rva)
    step = 8 if is_64 else 4
    fmt = "<Q" if is_64 else "<I"
    ord_mask = (1 << 63) if is_64 else (1 << 31)
    while off is not None and off + 20 <= len(data):
        ilt, ts, fc, name_rva, ft = struct.unpack_from("<IIIII", data, off)
        if not (ilt or ts or fc or name_rva or ft):
            break
        noff = _rva_to_off(name_rva)
        if noff is not None:
            end = data.find(b"\x00", noff)
            dname = data[noff:end].decode("ascii", "replace").lower() if end != -1 else ""
            if dname == target_low:
                thunk_off = _rva_to_off(ilt or ft)
                while thunk_off is not None and thunk_off + step <= len(data):
                    val = struct.unpack_from(fmt, data, thunk_off)[0]
                    if val == 0:
                        break
                    if not (val & ord_mask):
                        hno = _rva_to_off(val & 0x7FFFFFFF)
                        if hno is not None and hno + 2 < len(data):
                            sym_end = data.find(b"\x00", hno + 2)
                            if sym_end != -1:
                                syms.append(data[hno + 2 : sym_end].decode("ascii", "replace"))
                    thunk_off += step
        off += 20
    return syms


def get_pe_exported_symbols(dll_path: Path, require_64bit: bool | None = None) -> set[str]:
    """Return exported function names of a PE DLL from disk without loading it into memory."""
    import struct

    data = dll_path.read_bytes()
    parsed = _parse_pe_layout(data)
    if parsed is None:
        return set()
    is_64, dd_off, _rva_to_off = parsed
    if require_64bit is not None and is_64 != require_64bit:
        return set()
    exp_rva, _ = struct.unpack_from("<II", data, dd_off)
    if not exp_rva:
        return set()
    exp_off = _rva_to_off(exp_rva)
    if exp_off is None or exp_off + 40 > len(data):
        return set()
    _ch, _ts, _maj, _min, _nm, _base, _nof, num_names, _aof, names_rva, _aono = struct.unpack_from(
        "<IIHHIIIIIII", data, exp_off
    )
    if not num_names or not names_rva:
        return set()
    names_off = _rva_to_off(names_rva)
    if names_off is None:
        return set()

    exports: set[str] = set()
    limit = min(num_names, 50000)
    for i in range(limit):
        entry_off = names_off + i * 4
        if entry_off + 4 > len(data):
            break
        n_rva = struct.unpack_from("<I", data, entry_off)[0]
        noff = _rva_to_off(n_rva)
        if noff is not None:
            end = data.find(b"\x00", noff)
            if end != -1:
                exports.add(data[noff:end].decode("ascii", "replace"))
    return exports


def _find_default_vulkan_dll() -> Path | None:
    """Locate the vulkan-1.dll Windows would normally resolve (bin/, app dir, System32, PATH)."""
    search_dirs: list[Path] = [BIN_DIR, APP_DIR]
    if sys.platform == "win32":
        win_root = Path(os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows")
        search_dirs.extend([win_root / "System32", win_root])
    for p in os.environ.get("PATH", "").split(os.pathsep):
        if p:
            search_dirs.append(Path(p))

    try:
        deps_resolved = BIN_DEPS_DIR.resolve()
    except OSError:
        deps_resolved = BIN_DEPS_DIR

    for d in search_dirs:
        cand = d / "vulkan-1.dll"
        if cand.is_file():
            try:
                if cand.resolve().parent == deps_resolved:
                    continue
            except OSError:
                pass
            return cand
    return None


def _ensure_vulkan_runtime_fallback() -> None:
    """Use native vulkan-1.dll if present and modern; otherwise pre-load bin/deps/vulkan-1.dll."""
    if sys.platform != "win32":
        return
    fallback_dll = BIN_DEPS_DIR / "vulkan-1.dll"
    if not fallback_dll.is_file():
        return
    import ctypes
    import struct

    libmpv = BIN_DIR / "libmpv-2.dll"
    required_syms: set[str] = set()
    if libmpv.is_file():
        try:
            required_syms = set(get_pe_imported_symbols(libmpv, "vulkan-1.dll"))
        except Exception:
            required_syms = set()
    if not required_syms:
        required_syms = {"vkGetPhysicalDeviceProperties2"}

    want_64 = struct.calcsize("P") == 8
    cand = _find_default_vulkan_dll()
    if cand is not None:
        try:
            cand_resolved = cand.resolve()
            fb_resolved = fallback_dll.resolve()
        except OSError:
            cand_resolved = cand
            fb_resolved = fallback_dll
        if cand_resolved != fb_resolved:
            try:
                exports = get_pe_exported_symbols(cand, require_64bit=want_64)
            except Exception:
                exports = set()
            if required_syms.issubset(exports):
                try:
                    ctypes.WinDLL(str(cand))
                    return
                except OSError:
                    pass

    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(BIN_DEPS_DIR))
        except OSError:
            pass
    dep_str = str(BIN_DEPS_DIR)
    cur_path = os.environ.get("PATH", "")
    if dep_str not in cur_path.split(os.pathsep):
        os.environ["PATH"] = f"{dep_str}{os.pathsep}{cur_path}" if cur_path else dep_str
    try:
        ctypes.WinDLL(str(fallback_dll))
    except OSError:
        pass


def diagnose_dll_dependencies(dll_path: Path | None = None) -> list[str]:
    """Probe static PE dependencies of libmpv-2.dll and return any unloadable DLL names."""
    if sys.platform != "win32":
        return []
    target = dll_path or (BIN_DIR / "libmpv-2.dll")
    if not target.is_file():
        return [str(target)]
    import ctypes

    missing: list[str] = []
    for imp in get_pe_imported_dlls(target):
        low = imp.lower()
        if low.startswith(("api-ms-", "ext-ms-")):
            continue
        try:
            ctypes.WinDLL(imp)
        except OSError:
            missing.append(imp)
    return missing


def setup_portable_environment() -> None:
    """Configure PATH, DLL directories, and external yt-dlp override before imports."""
    ensure_portable_dirs()

    # Migrate legacy APP_DIR/ytdlp_ext into BIN_DIR/ytdlp_ext cleanly
    legacy_ext = APP_DIR / "ytdlp_ext"
    if legacy_ext.is_dir() and legacy_ext.resolve() != YTDLP_EXT_DIR.resolve():
        import shutil

        for child in list(legacy_ext.iterdir()):
            dst = YTDLP_EXT_DIR / child.name
            try:
                if dst.exists():
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
                else:
                    shutil.move(str(child), str(dst))
            except OSError:
                pass
        try:
            legacy_ext.rmdir()
        except OSError:
            pass

    # Finalize any staged binary replacements (e.g. libmpv-2.dll.new downloaded during previous run)
    if BIN_DIR.is_dir():
        for staged in BIN_DIR.glob("*.new"):
            target = staged.with_name(staged.stem)
            try:
                staged.replace(target)
            except OSError:
                pass

    # Allow live-updated external packages (yt_dlp, yt_dlp_ejs) to take precedence over frozen/site-packages
    has_ext_pkg = any(
        (YTDLP_EXT_DIR / pkg / "__init__.py").exists()
        for pkg in ("yt_dlp", "yt_dlp_ejs")
    )
    if has_ext_pkg:
        ext_str = str(YTDLP_EXT_DIR)
        if ext_str in sys.path:
            sys.path.remove(ext_str)
        sys.path.insert(0, ext_str)

    # Ensure libmpv-2.dll, ffmpeg.exe, ffprobe.exe, qjs.exe are discoverable
    search_dirs = [str(BIN_DIR), str(APP_DIR)]
    current_path = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join(search_dirs + ([current_path] if current_path else []))

    if hasattr(os, "add_dll_directory"):
        for d in search_dirs:
            if os.path.isdir(d):
                try:
                    os.add_dll_directory(d)
                except OSError:
                    pass

    _ensure_vulkan_runtime_fallback()

    # Ensure TLS CA bundle points to a valid existing cacert.pem (for requests & curl_cffi)
    try:
        import certifi
        import shutil

        ca_path = Path(certifi.where())
        if not ca_path.is_file():
            alt = APP_DIR / "_internal" / "certifi" / "cacert.pem"
            if alt.is_file():
                ca_path = alt
        backup_ca = DATA_DIR / "cacert.pem"
        if ca_path.is_file():
            if not backup_ca.is_file() or backup_ca.stat().st_size != ca_path.stat().st_size:
                try:
                    shutil.copy2(ca_path, backup_ca)
                except OSError:
                    pass
        elif backup_ca.is_file():
            ca_path = backup_ca
        if ca_path.is_file():
            ca_str = str(ca_path)
            os.environ["SSL_CERT_FILE"] = ca_str
            os.environ["REQUESTS_CA_BUNDLE"] = ca_str
            os.environ["CURL_CA_BUNDLE"] = ca_str
    except Exception:
        pass


def find_binary(name: str) -> str | None:
    """Locate a bundled binary inside bin/ or app root, falling back to PATH."""
    for base in (BIN_DIR, APP_DIR):
        candidate = base / name
        if candidate.is_file():
            return str(candidate)
    import shutil

    return shutil.which(name)
