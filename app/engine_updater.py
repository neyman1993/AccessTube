from __future__ import annotations

import gc
import importlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from app.paths import BIN_DIR, DATA_DIR, YTDLP_EXT_DIR, find_binary
from app.ytdlp_updater import (
    _parse_ver_tuple,
    check_for_updates as check_ytdlp_updates,
    fetch_github_release_fallback,
    install_update as install_ytdlp_update,
)

ENGINE_VERSIONS_FILE = DATA_DIR / "engine_versions.json"

HEADERS = {"User-Agent": "PortableYouTubeClient/1.3", "Accept": "application/vnd.github+json"}
YT_EJS_PYPI_URL = "https://pypi.org/pypi/yt-dlp-ejs/json"
QUICKJS_API_URL = "https://api.github.com/repos/quickjs-ng/quickjs/releases/latest"
FFMPEG_CODEX_API_URL = "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest"
FFMPEG_GYAN_VER_URL = "https://www.gyan.dev/ffmpeg/builds/release-version"
FFMPEG_GYAN_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FFMPEG_BTBN_API_URL = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest"
FFMPEG_WIN32_DEFISYM_API_URL = "https://api.github.com/repos/defisym/FFmpeg-Builds-Win32/releases/tags/latest"
FFMPEG_WIN32_YTDLP_API_URL = "https://api.github.com/repos/yt-dlp/FFmpeg-Builds/releases/tags/latest"
MPV_API_URL = "https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest"


@dataclass
class EngineComponentUpdate:
    key: str  # ytdlp | ytdlp_ejs | quickjs | ffmpeg | libmpv
    name: str
    current_version: str
    latest_version: str
    update_available: bool
    download_url: str
    asset_tag: str = ""
    needs_restart: bool = False


def load_engine_versions() -> dict[str, Any]:
    if ENGINE_VERSIONS_FILE.is_file():
        try:
            data = json.loads(ENGINE_VERSIONS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_engine_versions(data: dict[str, Any]) -> None:
    ENGINE_VERSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENGINE_VERSIONS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _record_engine_version(key: str, version: str) -> None:
    data = load_engine_versions()
    data[key] = version
    save_engine_versions(data)


def get_ytdlp_ejs_version() -> str:
    ext_ver = YTDLP_EXT_DIR / "yt_dlp_ejs" / "_version.py"
    if ext_ver.is_file():
        try:
            text = ext_ver.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"""(?:__version__|version)\s*=\s*['"]([^'"]+)['"]""", text)
            if m:
                return m.group(1).strip()
        except Exception:
            pass
    try:
        mod = importlib.import_module("yt_dlp_ejs")
        for attr in ("version", "__version__"):
            val = getattr(mod, attr, None)
            if isinstance(val, str) and val:
                return val
            ver_attr = getattr(val, "version", None)
            if isinstance(ver_attr, str) and ver_attr:
                return ver_attr
        vmod = importlib.import_module("yt_dlp_ejs._version")
        v = getattr(vmod, "version", "")
        if v:
            return str(v)
    except Exception:
        pass
    return str(load_engine_versions().get("ytdlp_ejs") or "0.0.0")


def get_quickjs_version() -> str:
    qjs = find_binary("qjs.exe")
    if qjs and os.path.isfile(qjs):
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run([qjs, "--version"], capture_output=True, text=True, timeout=5, creationflags=flags)
            line = (res.stdout or res.stderr or "").strip().splitlines()[0].strip()
            m = re.search(r"(\d+\.\d+(?:\.\d+)?)", line)
            if m:
                return m.group(1)
        except Exception:
            pass
    return str(load_engine_versions().get("quickjs") or "")


def get_ffmpeg_version() -> str:
    ff = find_binary("ffmpeg.exe")
    if ff and os.path.isfile(ff):
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run([ff, "-version"], capture_output=True, text=True, timeout=5, creationflags=flags)
            first = (res.stdout or res.stderr or "").splitlines()[0]
            m = re.search(r"ffmpeg version\s+([0-9]+(?:\.[0-9]+)*)", first, re.IGNORECASE)
            if m:
                return m.group(1)
            m2 = re.search(r"ffmpeg version\s+(N-\S+|git-\S+|\S+)", first, re.IGNORECASE)
            if m2:
                return m2.group(1)
        except Exception:
            pass
    return str(load_engine_versions().get("ffmpeg") or "")


def get_libmpv_version() -> str:
    saved = str(load_engine_versions().get("libmpv") or "")
    if saved:
        return saved
    dll = find_binary("libmpv-2.dll")
    if dll and os.path.isfile(dll):
        dt = datetime.fromtimestamp(Path(dll).stat().st_mtime, tz=timezone.utc)
        return dt.strftime("%Y.%m.%d")
    return ""


def check_ytdlp_ejs_update(timeout: int = 12) -> EngineComponentUpdate:
    cur = get_ytdlp_ejs_version()
    resp = requests.get(YT_EJS_PYPI_URL, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    latest = str(payload.get("info", {}).get("version") or "").strip()
    dl_url = ""
    for item in payload.get("urls") or []:
        if str(item.get("packagetype")) == "bdist_wheel":
            dl_url = str(item.get("url") or "")
            break
    avail = bool(latest and dl_url and _parse_ver_tuple(latest) > _parse_ver_tuple(cur))
    return EngineComponentUpdate("ytdlp_ejs", "yt-dlp-ejs", cur, latest or cur, avail, dl_url, latest)


def _get_engine_release(api_url: str, fallback_repo: str, tag: str | None = None, timeout: int = 12) -> dict:
    try:
        resp = requests.get(api_url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return fetch_github_release_fallback(fallback_repo, tag=tag, timeout=timeout)


def check_quickjs_update(timeout: int = 12) -> EngineComponentUpdate:
    cur = get_quickjs_version()
    rel = _get_engine_release(QUICKJS_API_URL, "quickjs-ng/quickjs", timeout=timeout)
    latest = str(rel.get("tag_name") or "").lstrip("vV").strip()
    target_name = "qjs-windows-x86_64.exe" if sys.maxsize > 2**32 else "qjs-windows-x86.exe"
    dl_url = ""
    for a in rel.get("assets") or []:
        if str(a.get("name") or "") == target_name:
            dl_url = str(a.get("browser_download_url") or "")
            break
    avail = bool(latest and dl_url and (not cur or _parse_ver_tuple(latest) > _parse_ver_tuple(cur)))
    return EngineComponentUpdate("quickjs", "QuickJS (qjs.exe)", cur or "missing", latest or cur, avail, dl_url, latest)


def check_ffmpeg_update(timeout: int = 12) -> EngineComponentUpdate:
    cur = get_ffmpeg_version()
    if sys.maxsize <= 2**32:
        try:
            rel_w32 = _get_engine_release(FFMPEG_WIN32_DEFISYM_API_URL, "defisym/FFmpeg-Builds-Win32", tag="latest", timeout=timeout)
            latest = ""
            dl_url = ""
            for a in rel_w32.get("assets") or []:
                name = str(a.get("name") or "")
                m_ver = re.match(r"^ffmpeg-n([0-9]+(?:\.[0-9]+)*)-latest-win32-gpl-[0-9.]+\.zip$", name, re.IGNORECASE)
                if m_ver:
                    cand_ver = m_ver.group(1)
                    if not latest or _parse_ver_tuple(cand_ver) > _parse_ver_tuple(latest):
                        latest = cand_ver
                        dl_url = str(a.get("browser_download_url") or "")
            if latest and dl_url:
                avail = bool(not cur or (cur[0].isdigit() and _parse_ver_tuple(latest) > _parse_ver_tuple(cur)))
                return EngineComponentUpdate("ffmpeg", "FFmpeg / FFprobe", cur or "missing", latest, avail, dl_url, latest)
        except Exception:
            pass
        rel_yt = _get_engine_release(FFMPEG_WIN32_YTDLP_API_URL, "yt-dlp/FFmpeg-Builds", tag="latest", timeout=timeout)
        dl_url = ""
        updated = str(rel_yt.get("published_at") or "")[:10]
        for a in rel_yt.get("assets") or []:
            if str(a.get("name") or "") == "ffmpeg-master-latest-win32-gpl.zip":
                dl_url = str(a.get("browser_download_url") or "")
                updated = str(a.get("updated_at") or updated)[:10]
                break
        avail = bool(dl_url and not cur)
        return EngineComponentUpdate("ffmpeg", "FFmpeg / FFprobe", cur or "missing", updated or cur, avail, dl_url, updated)

    # 1. Primary (x64): GyanD/codexffmpeg official GitHub Releases mirror (avoids gyan.dev HTTP 503/rate-limits)
    try:
        rel_codex = _get_engine_release(FFMPEG_CODEX_API_URL, "GyanD/codexffmpeg", timeout=timeout)
        latest = str(rel_codex.get("tag_name") or "").lstrip("vV").strip()
        dl_url = ""
        for a in rel_codex.get("assets") or []:
            name = str(a.get("name") or "")
            if re.match(r"^ffmpeg-.*-essentials_build\.zip$", name, re.IGNORECASE):
                dl_url = str(a.get("browser_download_url") or "")
                break
        if not dl_url:
            for a in rel_codex.get("assets") or []:
                name = str(a.get("name") or "")
                if name.lower().endswith(".zip") and "shared" not in name.lower():
                    dl_url = str(a.get("browser_download_url") or "")
                    break
        if latest and dl_url and re.match(r"^\d+(?:\.\d+)+$", latest):
            avail = bool(not cur or (cur[0].isdigit() and _parse_ver_tuple(latest) > _parse_ver_tuple(cur)))
            return EngineComponentUpdate("ffmpeg", "FFmpeg / FFprobe", cur or "missing", latest, avail, dl_url, latest)
    except Exception:
        pass

    # 2. Fallback: direct gyan.dev endpoint
    try:
        r = requests.get(FFMPEG_GYAN_VER_URL, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=timeout)
        r.raise_for_status()
        latest = r.text.strip()
        if latest and re.match(r"^\d+(?:\.\d+)+$", latest):
            # Only update release numbers when newer; master/N builds leave release unless versioned
            avail = bool(not cur or (cur[0].isdigit() and _parse_ver_tuple(latest) > _parse_ver_tuple(cur)))
            return EngineComponentUpdate("ffmpeg", "FFmpeg / FFprobe", cur or "missing", latest, avail, FFMPEG_GYAN_ZIP_URL, latest)
    except Exception:
        pass

    # 3. Fallback: BtbN/FFmpeg-Builds GitHub Releases
    rel = _get_engine_release(FFMPEG_BTBN_API_URL, "BtbN/FFmpeg-Builds", tag="latest", timeout=timeout)
    dl_url = ""
    updated = str(rel.get("published_at") or "")[:10]
    for a in rel.get("assets") or []:
        if str(a.get("name") or "") == "ffmpeg-master-latest-win64-gpl.zip":
            dl_url = str(a.get("browser_download_url") or "")
            updated = str(a.get("updated_at") or updated)[:10]
            break
    avail = bool(dl_url and not cur)
    return EngineComponentUpdate("ffmpeg", "FFmpeg / FFprobe", cur or "missing", updated or cur, avail, dl_url, updated)


def check_libmpv_update(timeout: int = 12) -> EngineComponentUpdate:
    saved = str(load_engine_versions().get("libmpv") or "")
    cur = get_libmpv_version()
    rel = _get_engine_release(MPV_API_URL, "shinchiro/mpv-winbuild-cmake", timeout=timeout)
    tag = str(rel.get("tag_name") or "").strip()
    mpv_pat = r"^mpv-dev-x86_64-[0-9].*\.7z$" if sys.maxsize > 2**32 else r"^mpv-dev-i686-[0-9].*\.7z$"
    dl_url = ""
    for a in rel.get("assets") or []:
        name = str(a.get("name") or "")
        if re.match(mpv_pat, name):
            dl_url = str(a.get("browser_download_url") or "")
            if not tag:
                tag = name
            break
    # Extract YYYYMMDD from asset/tag for fair comparison with file mtime on fresh bundles
    latest_date = ""
    m = re.search(r"(\d{4})(\d{2})(\d{2})", tag or dl_url)
    if m:
        latest_date = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    latest_disp = latest_date or tag

    if saved:
        avail = bool(dl_url and _parse_ver_tuple(latest_disp) > _parse_ver_tuple(saved))
    elif cur:
        avail = bool(dl_url and _parse_ver_tuple(latest_disp) > _parse_ver_tuple(cur))
    else:
        avail = bool(dl_url)
    return EngineComponentUpdate(
        "libmpv",
        "libmpv (mpv player)",
        cur or "missing",
        latest_disp or cur,
        avail,
        dl_url,
        latest_disp,
        needs_restart=True,
    )


def get_companion_engines_summary() -> str:
    ejs = get_ytdlp_ejs_version() or "?"
    qjs = get_quickjs_version() or "missing"
    ff = get_ffmpeg_version() or "missing"
    mpv_v = get_libmpv_version() or "missing"
    return f"yt-dlp-ejs: {ejs} | QuickJS: {qjs} | FFmpeg: {ff} | libmpv: {mpv_v}"


def check_all_engine_updates(
    ytdlp_channel: str = "stable",
    timeout: int = 15,
    include_ytdlp: bool = True,
) -> list[EngineComponentUpdate]:
    results: list[EngineComponentUpdate] = []
    if include_ytdlp:
        try:
            yt_res = check_ytdlp_updates(channel=ytdlp_channel, timeout=timeout)
            results.append(
                EngineComponentUpdate(
                    "ytdlp",
                    "yt-dlp",
                    yt_res.current_version,
                    yt_res.latest_version,
                    yt_res.update_available,
                    yt_res.download_url,
                    yt_res.latest_version,
                )
            )
        except Exception:
            pass

    for fn in (check_ytdlp_ejs_update, check_quickjs_update, check_ffmpeg_update, check_libmpv_update):
        try:
            results.append(fn(timeout=timeout))
        except Exception:
            pass
    return results


def _safe_extract_zip(zip_path: Path, extract_root: Path) -> None:
    extract_root.mkdir(parents=True, exist_ok=True)
    extract_base = extract_root.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = Path(member.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                continue
            target = (extract_root / member_path).resolve()
            if not str(target).startswith(str(extract_base)):
                continue
            zf.extract(member, extract_root)


SEVEN_ZIP_7ZR_URL = "https://www.7-zip.org/a/7zr.exe"


def _find_7zip_cli() -> Path | None:
    """Locate an installed 7z/7za/7zr executable in BIN_DIR, PATH, or Program Files."""
    for name in ("7zr", "7z", "7za"):
        local = BIN_DIR / f"{name}.exe"
        if local.is_file():
            return local
        found = find_binary(name)
        if found:
            return Path(found)
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            for sub in ("7z.exe", "7za.exe"):
                cand = Path(base) / "7-Zip" / sub
                if cand.is_file():
                    return cand
    return None


def _ensure_7zr_binary(timeout: int = 60) -> Path:
    """Download standalone 7zr.exe into BIN_DIR as fallback when py7zr/tar cannot extract."""
    existing = _find_7zip_cli()
    if existing is not None:
        return existing
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    target = BIN_DIR / "7zr.exe"
    tmp_exe = BIN_DIR / "_7zr.exe.tmp"
    try:
        _download_file(SEVEN_ZIP_7ZR_URL, tmp_exe, timeout=timeout)
        with tmp_exe.open("rb") as fh:
            head = fh.read(2)
        if head != b"MZ" or tmp_exe.stat().st_size < 100_000:
            raise RuntimeError("Downloaded 7zr.exe is invalid.")
        tmp_exe.replace(target)
        return target
    finally:
        if tmp_exe.exists():
            tmp_exe.unlink(missing_ok=True)


def _validate_extracted_tree(extract_root: Path) -> None:
    extract_base = extract_root.resolve()
    for p in extract_root.rglob("*"):
        if not str(p.resolve()).startswith(str(extract_base)):
            raise RuntimeError(f"Unsafe extracted entry path: {p}")


def _cleanup_dir(path: Path) -> None:
    """Remove temporary staging directory cleanly on Windows (retries brief locks, clears read-only)."""
    if not path.exists():
        return

    def _on_err(func, target_path, _exc_info):
        try:
            os.chmod(target_path, stat.S_IWRITE)
            func(target_path)
        except Exception:
            pass

    for attempt in range(5):
        shutil.rmtree(path, onerror=_on_err)
        if not path.exists():
            return
        gc.collect()
        if attempt < 4:
            time.sleep(0.15)


def _safe_extract_7z(archive_path: Path, extract_root: Path) -> None:
    """Safely extract a .7z archive, handling BCJ2 filters that py7zr rejects."""
    extract_root.mkdir(parents=True, exist_ok=True)
    extract_base = extract_root.resolve()
    py7zr_err: Exception | None = None

    if zipfile.is_zipfile(archive_path):
        _safe_extract_zip(archive_path, extract_root)
        return

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cli_7z = _find_7zip_cli()
    if cli_7z is not None:
        src_cmd = archive_path
        tmp_7z: Path | None = None
        if archive_path.suffix.lower() != ".7z":
            tmp_7z = archive_path.with_suffix(".7z")
            shutil.copy2(archive_path, tmp_7z)
            src_cmd = tmp_7z
        try:
            res = subprocess.run(
                [str(cli_7z), "x", "-y", f"-o{extract_root}", str(src_cmd)],
                capture_output=True,
                text=True,
                creationflags=flags,
            )
            if res.returncode == 0 and any(extract_root.iterdir()):
                _validate_extracted_tree(extract_root)
                return
        finally:
            if tmp_7z is not None and tmp_7z.exists():
                tmp_7z.unlink(missing_ok=True)
        shutil.rmtree(extract_root, ignore_errors=True)
        extract_root.mkdir(parents=True, exist_ok=True)

    try:
        import py7zr

        # Own the binary file handle ourselves so Windows releases the .7z even if py7zr raises on BCJ2.
        with archive_path.open("rb") as arc_fh:
            with py7zr.SevenZipFile(arc_fh, mode="r") as sz:
                for name in sz.getnames():
                    member_path = Path(name)
                    if member_path.is_absolute() or ".." in member_path.parts:
                        raise RuntimeError(f"Unsafe archive entry: {name}")
                    target = (extract_root / member_path).resolve()
                    if not str(target).startswith(str(extract_base)):
                        raise RuntimeError(f"Unsafe archive entry path: {name}")
                sz.extractall(path=extract_root)
                return
    except ImportError:
        pass
    except Exception as exc:
        if isinstance(exc, RuntimeError) and str(exc).startswith("Unsafe archive entry"):
            raise
        py7zr_err = exc
        shutil.rmtree(extract_root, ignore_errors=True)
        extract_root.mkdir(parents=True, exist_ok=True)

    src_for_cmd = archive_path
    temp_7z_copy: Path | None = None
    if archive_path.suffix.lower() != ".7z":
        temp_7z_copy = archive_path.with_suffix(".7z")
        shutil.copy2(archive_path, temp_7z_copy)
        src_for_cmd = temp_7z_copy

    try:
        tar_res = subprocess.run(
            ["tar", "-xf", str(src_for_cmd), "-C", str(extract_root)],
            capture_output=True,
            text=True,
            creationflags=flags,
        )
        if tar_res.returncode == 0 and any(extract_root.iterdir()):
            _validate_extracted_tree(extract_root)
            return
        shutil.rmtree(extract_root, ignore_errors=True)
        extract_root.mkdir(parents=True, exist_ok=True)

        # Fetch standalone 7zr.exe into BIN_DIR for BCJ2 and other filters unsupported by py7zr/tar
        zr_bin = _ensure_7zr_binary()
        res_zr = subprocess.run(
            [str(zr_bin), "x", "-y", f"-o{extract_root}", str(src_for_cmd)],
            capture_output=True,
            text=True,
            creationflags=flags,
        )
        if res_zr.returncode == 0 and any(extract_root.iterdir()):
            _validate_extracted_tree(extract_root)
            return

        detail = (res_zr.stderr or res_zr.stdout or tar_res.stderr or str(py7zr_err or "")).strip()
        raise RuntimeError(f"Failed to extract 7z archive: {detail}")
    finally:
        if temp_7z_copy is not None and temp_7z_copy.exists():
            temp_7z_copy.unlink(missing_ok=True)


def _download_file(url: str, dest: Path, timeout: int = 120) -> None:
    with requests.get(url, headers={"User-Agent": HEADERS["User-Agent"]}, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    fh.write(chunk)


def install_engine_update(item: EngineComponentUpdate, timeout: int = 120) -> bool:
    """Install one engine update inside BIN_DIR and clean up staging files afterwards."""
    if not item.download_url:
        return False

    if item.key == "ytdlp":
        install_ytdlp_update(item.download_url, timeout=timeout)
        return False

    BIN_DIR.mkdir(parents=True, exist_ok=True)
    YTDLP_EXT_DIR.mkdir(parents=True, exist_ok=True)

    safe_key = re.sub(r"[^A-Za-z0-9_-]+", "_", str(item.key or "engine"))
    tmp_dir = BIN_DIR / f"_tmp_update_{safe_key}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    try:
        url_name = Path(urlparse(item.download_url).path).name or "payload.bin"
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", url_name) or "payload.bin"
        dl_path = tmp_dir / safe_name
        _download_file(item.download_url, dl_path, timeout=max(timeout, 240))

        if item.key == "ytdlp_ejs":
            ext = tmp_dir / "ext"
            _safe_extract_zip(dl_path, ext)
            src = ext / "yt_dlp_ejs"
            if not src.is_dir():
                found = next(ext.rglob("yt_dlp_ejs/__init__.py"), None)
                if found is None:
                    raise RuntimeError("Invalid yt-dlp-ejs wheel package.")
                src = found.parent
            dest = YTDLP_EXT_DIR / "yt_dlp_ejs"
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(src, dest)
            ext_str = str(YTDLP_EXT_DIR)
            if ext_str in sys.path:
                sys.path.remove(ext_str)
            sys.path.insert(0, ext_str)
            for mod_name in [k for k in list(sys.modules) if k == "yt_dlp_ejs" or k.startswith("yt_dlp_ejs.")]:
                sys.modules.pop(mod_name, None)
            importlib.invalidate_caches()
            _record_engine_version("ytdlp_ejs", item.latest_version)
            return False

        if item.key == "quickjs":
            target = BIN_DIR / "qjs.exe"
            staged = BIN_DIR / "qjs.exe.new"
            shutil.copy2(dl_path, staged)
            try:
                staged.replace(target)
                _record_engine_version("quickjs", item.latest_version)
                return False
            except OSError:
                _record_engine_version("quickjs", item.latest_version)
                return True

        if item.key == "ffmpeg":
            ext = tmp_dir / "ff"
            _safe_extract_zip(dl_path, ext)
            need_restart = False
            for exe_name in ("ffmpeg.exe", "ffprobe.exe"):
                found = next(ext.rglob(exe_name), None)
                if found is not None:
                    staged = BIN_DIR / f"{exe_name}.new"
                    shutil.copy2(found, staged)
                    try:
                        staged.replace(BIN_DIR / exe_name)
                    except OSError:
                        need_restart = True
            _record_engine_version("ffmpeg", item.latest_version)
            return need_restart

        if item.key == "libmpv":
            ext = tmp_dir / "mpv"
            _safe_extract_7z(dl_path, ext)
            found = next(ext.rglob("libmpv-2.dll"), None)
            if found is None:
                raise RuntimeError("libmpv-2.dll not found inside archive.")
            staged = BIN_DIR / "libmpv-2.dll.new"
            shutil.copy2(found, staged)
            need_restart = True
            try:
                staged.replace(BIN_DIR / "libmpv-2.dll")
                need_restart = False
            except OSError:
                need_restart = True
            _record_engine_version("libmpv", item.latest_version)
            return need_restart
    finally:
        _cleanup_dir(tmp_dir)

    return False
