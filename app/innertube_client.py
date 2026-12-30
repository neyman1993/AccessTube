from __future__ import annotations

import asyncio
import hashlib
import http.cookiejar
import http.cookies
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import aiohttp
import requests

from app.error_logger import error_logger
from app.paths import DATA_DIR
from app.youtube_service import VideoItem

INNERTUBE_SESSION_FILE = DATA_DIR / "innertube_session.json"
COOKIES_TXT_FILE = DATA_DIR / "cookies.txt"
BROWSER_PROFILE_DIR = DATA_DIR / "browser_auth"

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
)


def _lookup_app_path_reg(exe_name: str) -> str | None:
    if os.name != "nt":
        return None
    try:
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as k:
                    val, _t = winreg.QueryValueEx(k, None)
                    if val and os.path.isfile(str(val).strip('"')):
                        return str(val).strip('"')
            except OSError:
                continue
    except Exception:
        pass
    return None


def find_all_chromium_browsers() -> list[tuple[str, str]]:
    """Return list of (display_name, exe_path) for installed Chromium browsers on Windows."""
    import shutil

    specs: list[tuple[str, list[str], list[str]]] = [
        (
            "Microsoft Edge",
            [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
            ],
            ["msedge.exe"],
        ),
        (
            "Google Chrome",
            [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            ],
            ["chrome.exe"],
        ),
        (
            "Yandex Browser",
            [
                os.path.expandvars(r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe"),
                r"C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe",
                r"C:\Program Files\Yandex\YandexBrowser\Application\browser.exe",
            ],
            ["browser.exe"],
        ),
        (
            "Brave",
            [
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            ],
            ["brave.exe"],
        ),
        (
            "Opera",
            [
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera\opera.exe"),
                r"C:\Program Files\Opera\opera.exe",
                r"C:\Program Files (x86)\Opera\opera.exe",
            ],
            ["opera.exe"],
        ),
        (
            "Opera GX",
            [
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera GX\opera.exe"),
                r"C:\Program Files\Opera GX\opera.exe",
            ],
            [],
        ),
        (
            "Vivaldi",
            [
                os.path.expandvars(r"%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe"),
                r"C:\Program Files\Vivaldi\Application\vivaldi.exe",
            ],
            ["vivaldi.exe"],
        ),
        (
            "Chromium",
            [
                os.path.expandvars(r"%LOCALAPPDATA%\Chromium\Application\chrome.exe"),
                r"C:\Program Files\Chromium\Application\chrome.exe",
            ],
            [],
        ),
    ]
    found: list[tuple[str, str]] = []
    seen_paths: set[str] = set()
    for name, paths, exes in specs:
        chosen = ""
        for p in paths:
            if p and os.path.isfile(p):
                chosen = p
                break
        if not chosen:
            for ex in exes:
                reg_p = _lookup_app_path_reg(ex)
                if reg_p and os.path.isfile(reg_p):
                    if name != "Yandex Browser" or "yandex" in reg_p.lower():
                        chosen = reg_p
                        break
                w = shutil.which(ex)
                if w and os.path.isfile(w):
                    chosen = w
                    break
        if chosen:
            norm = os.path.normcase(os.path.abspath(chosen))
            if norm not in seen_paths:
                seen_paths.add(norm)
                found.append((name, chosen))
    return found


def find_chromium_browser() -> str | None:
    """Locate Microsoft Edge, Chrome, Yandex Browser, Brave, Opera, or Vivaldi executable."""
    browsers = find_all_chromium_browsers()
    return browsers[0][1] if browsers else None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def write_netscape_cookies(cookies: list[dict[str, Any]], out_path: Path) -> None:
    """Write cookies in Netscape cookies.txt format for yt-dlp."""
    lines = ["# Netscape HTTP Cookie File", "# Generated by YouTubeClient", ""]
    for c in cookies:
        domain = str(c.get("domain") or "")
        if not domain:
            continue
        include_sub = "TRUE" if domain.startswith(".") else "FALSE"
        path = str(c.get("path") or "/")
        secure = "TRUE" if c.get("secure") else "FALSE"
        exp = c.get("expires", 0)
        try:
            expiry = max(0, int(float(exp)))
        except Exception:
            expiry = 0
        name = str(c.get("name") or "")
        value = str(c.get("value") or "")
        if not name:
            continue
        lines.append(f"{domain}\t{include_sub}\t{path}\t{secure}\t{expiry}\t{name}\t{value}")
    _atomic_write_text(out_path, "\n".join(lines) + "\n")


AUTH_COOKIE_NAMES: frozenset[str] = frozenset(
    {
        "SID",
        "HSID",
        "SSID",
        "APISID",
        "SAPISID",
        "SIDCC",
        "__Secure-1PSID",
        "__Secure-3PSID",
        "__Secure-1PAPISID",
        "__Secure-3PAPISID",
        "__Secure-1PSIDCC",
        "__Secure-3PSIDCC",
        "__Secure-1PSIDTS",
        "__Secure-3PSIDTS",
        "LOGIN_INFO",
        "LSID",
        "OSID",
        "__Secure-OSID",
        "__Host-GAPS",
        "__Host-1PLSID",
        "__Host-3PLSID",
        "ACCOUNT_CHOOSER",
    }
)

# Google-account-only cookies must remain in cookies.txt for accounts.google.com,
# but should NOT be sent in YouTube's Cookie header or merged into InnerTube headers.
_GOOGLE_ONLY_COOKIE_NAMES: frozenset[str] = frozenset(
    {
        "LSID",
        "OSID",
        "__Secure-OSID",
        "__Host-GAPS",
        "__Host-1PLSID",
        "__Host-3PLSID",
        "ACCOUNT_CHOOSER",
    }
)


def _sanitize_browser_ua(ua: str | None) -> str:
    clean = str(ua or "").strip().replace("HeadlessChrome/", "Chrome/")
    return clean or DEFAULT_UA


def _normalize_cookie_domain_family(dom: str) -> str:
    low = str(dom or "").lstrip(".").lower()
    if low == "youtube.com" or low.endswith(".youtube.com"):
        return "youtube"
    if low == "google.com" or low.endswith(".google.com"):
        return "google"
    return ""


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(str(tmp), str(path))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _extract_yt_cookies_header(cookies: list[dict[str, Any]]) -> tuple[str, str]:
    """Return (cookie_header_string, sapisid_value) for youtube.com without .google.com pollution."""
    now_ts = int(time.time())
    yt_by_name: dict[str, str] = {}
    google_by_name: dict[str, str] = {}
    for c in cookies:
        fam = _normalize_cookie_domain_family(str(c.get("domain") or ""))
        if not fam:
            continue
        name = str(c.get("name") or "").strip()
        val = str(c.get("value") or "").strip()
        if not name or not val or val.lower() == "deleted":
            continue
        if name in _GOOGLE_ONLY_COOKIE_NAMES:
            continue
        try:
            exp = int(float(c.get("expires") or 0))
        except Exception:
            exp = 0
        if exp > 0 and exp < now_ts:
            continue
        if fam == "youtube":
            yt_by_name[name] = val
        elif fam == "google":
            google_by_name[name] = val

    # When youtube.com has its own SAPISID cookies, keep YouTube's Cookie header strictly isolated
    # from .google.com cookies (mixed .google.com SID/SIDCC/HSID breaks WEB/WEB_REMIX auth).
    yt_has_sapisid = bool({"SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"} & set(yt_by_name))
    if yt_has_sapisid:
        by_name = yt_by_name
    else:
        by_name = {**google_by_name, **yt_by_name}

    sapisid = by_name.get("SAPISID") or by_name.get("__Secure-3PAPISID") or by_name.get("__Secure-1PAPISID") or ""
    header = "; ".join(f"{k}={v}" for k, v in by_name.items())
    return header, sapisid


class BrowserLoginError(RuntimeError):
    """Structured error from browser login / cookie extraction for clean localization."""

    def __init__(self, code: str, detail: str = "", browser: str = "") -> None:
        self.code = code
        self.detail = detail
        self.browser = browser
        super().__init__(detail or code)


class SessionExpiredError(RuntimeError):
    """Raised when saved Google/YouTube cookies have expired or server treats session as guest."""


_SESSION_LOCK = threading.RLock()
_BROWSER_LOCK = threading.Lock()


def _parse_cookie_header(header: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in str(header or "").split(";"):
        chunk = part.strip()
        if not chunk or "=" not in chunk:
            continue
        k, v = chunk.split("=", 1)
        name = k.strip()
        val = v.strip()
        if name and val and val.lower() != "deleted":
            out[name] = val
    return out


def _serialize_cookie_header(by_name: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in by_name.items() if k and v)


def _response_logged_in_state(data: Any) -> bool | None:
    """Return True if InnerTube responseContext confirms logged-in user, False if logged out, else None."""
    if not isinstance(data, dict):
        return None
    rc = data.get("responseContext")
    if not isinstance(rc, dict):
        return None
    for svc in rc.get("serviceTrackingParams") or []:
        if not isinstance(svc, dict):
            continue
        for param in svc.get("params") or []:
            if not isinstance(param, dict):
                continue
            key = str(param.get("key") or "")
            if key in ("logged_in", "yt_li"):
                val = str(param.get("value") or "").strip()
                if val == "1":
                    return True
                if val == "0":
                    return False
    return None


def _ytm_library_has_sections(data: Any) -> bool:
    """Return True if a WEB_REMIX library response contains expected library sections/items."""
    if not isinstance(data, dict):
        return False
    section_ids = {"FEmusic_liked_playlists", "FEmusic_liked_videos", "FEmusic_library_corpus_artists", "FEmusic_library_corpus_track_artists"}
    for node in _iter_dicts(data):
        if any(
            k in node
            for k in (
                "musicResponsiveListItemRenderer",
                "musicTwoRowItemRenderer",
                "musicShelfRenderer",
                "musicCarouselShelfRenderer",
                "gridRenderer",
            )
        ):
            return True
        if str(node.get("browseId") or "") in section_ids:
            return True
    return False


def _cdp_close_browser(port: int, proc: subprocess.Popen[Any]) -> None:
    """Close Chromium cleanly via CDP Browser.close so cookies/profile SQLite flush to disk."""
    if proc.poll() is not None:
        return
    try:
        raw = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.0).read()
        info = json.loads(raw)
        ws_url = str(info.get("webSocketDebuggerUrl") or "")
        if not ws_url:
            raw_list = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.0).read()
            targets = json.loads(raw_list)
            tgt = next((t for t in targets if t.get("webSocketDebuggerUrl")), None)
            ws_url = str((tgt or {}).get("webSocketDebuggerUrl") or "")
        if ws_url:
            async def _send_close() -> None:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(ws_url, timeout=2) as ws:
                        await ws.send_json({"id": 999, "method": "Browser.close"})
                        await asyncio.sleep(0.15)
            asyncio.run(_send_close())
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
        return
    except Exception:
        pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


def interactive_browser_login(
    timeout_sec: int = 240,
    browser_exe: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Open chosen Chromium browser (Edge, Chrome, Yandex, Brave, Opera, Vivaldi) for Google login.

    Captures session cookies automatically via local CDP once signed in.
    Returns (cookies_list, account_label).
    """
    exe = (browser_exe or "").strip() or find_chromium_browser()
    if not exe or not os.path.isfile(exe):
        raise BrowserLoginError(
            "no_browser",
            "No supported Chromium browser was found on this PC.",
        )

    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    port = _pick_free_port()
    login_url = "https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F"

    with _BROWSER_LOCK:
        try:
            proc = subprocess.Popen(
                [
                    exe,
                    f"--user-data-dir={BROWSER_PROFILE_DIR}",
                    f"--remote-debugging-port={port}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--new-window",
                    f"--app={login_url}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            raise BrowserLoginError("launch_failed", str(exc), browser=exe) from exc

        captured_cookies: list[dict[str, Any]] = []
        captured_ua: str = DEFAULT_UA
        deadline = time.monotonic() + timeout_sec

        async def _poll_cdp() -> list[dict[str, Any]]:
            nonlocal captured_ua
            auth_seen_at: float | None = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    raw = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5).read()
                    targets = json.loads(raw)
                    page_target = next(
                        (t for t in targets if t.get("webSocketDebuggerUrl") and t.get("type") == "page"),
                        None,
                    )
                    if page_target:
                        cur_url = str(page_target.get("url") or "").lower()
                        ws_url = page_target["webSocketDebuggerUrl"]
                        async with aiohttp.ClientSession() as session:
                            async with session.ws_connect(ws_url, timeout=5) as ws:
                                await ws.send_json({"id": 1, "method": "Network.getAllCookies"})
                                msg = await ws.receive_json(timeout=5)
                                if msg.get("id") == 1:
                                    cookies = (msg.get("result") or {}).get("cookies") or []
                                else:
                                    cookies = []
                                yt_cookies = [
                                    c
                                    for c in cookies
                                    if "youtube.com" in str(c.get("domain", "")).lower()
                                    or "google.com" in str(c.get("domain", "")).lower()
                                ]
                                names_yt = {
                                    c["name"]
                                    for c in yt_cookies
                                    if "youtube.com" in str(c.get("domain", "")).lower()
                                }
                                on_youtube = (
                                    ("youtube.com" in cur_url or "music.youtube.com" in cur_url)
                                    and "accounts.google" not in cur_url
                                    and "consent.youtube" not in cur_url
                                )
                                has_auth = bool({"SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"} & names_yt) and bool(
                                    {"SID", "__Secure-3PSID", "__Secure-1PSID"} & names_yt
                                )
                                if on_youtube and has_auth:
                                    now = time.monotonic()
                                    if auth_seen_at is None:
                                        auth_seen_at = now
                                    has_fresh = ("LOGIN_INFO" in names_yt) and bool(
                                        {"__Secure-1PSIDTS", "__Secure-3PSIDTS", "SIDCC"} & names_yt
                                    )
                                    if has_fresh or (now - auth_seen_at) >= 2.5:
                                        try:
                                            await ws.send_json({"id": 2, "method": "Browser.getVersion"})
                                            vmsg = await ws.receive_json(timeout=2)
                                            ua_raw = str((vmsg.get("result") or {}).get("userAgent") or "")
                                            if ua_raw:
                                                captured_ua = _sanitize_browser_ua(ua_raw)
                                        except Exception:
                                            pass
                                        try:
                                            await ws.send_json({"id": 99, "method": "Browser.close"})
                                        except Exception:
                                            pass
                                        return yt_cookies
                except Exception:
                    pass
                await asyncio.sleep(0.35)
            return []

        try:
            captured_cookies = asyncio.run(_poll_cdp())
        finally:
            _cdp_close_browser(port, proc)

    if not captured_cookies:
        raise BrowserLoginError(
            "login_closed",
            "Login window was closed or timed out before sign-in completed.",
            browser=exe,
        )

    client = InnerTubeAuthClient.from_cookies_list(captured_cookies, user_agent=captured_ua)
    label = client.fetch_account_name() or "Google / YouTube"
    client.save_session(label=label, cookies_list=captured_cookies)
    return captured_cookies, label


def refresh_browser_profile_session(browser_exe: str | None = None, timeout_sec: int = 20) -> bool:
    """Silently refresh YouTube cookies using the persistent Chromium profile in data/browser_auth."""
    if not ((BROWSER_PROFILE_DIR / "Local State").is_file() or (BROWSER_PROFILE_DIR / "Default").is_dir()):
        return False

    exe = (browser_exe or "").strip()
    if not exe or not os.path.isfile(exe):
        exe = find_chromium_browser() or ""
    if not exe or not os.path.isfile(exe):
        return False

    if not _BROWSER_LOCK.acquire(blocking=False):
        return False

    try:
        existing = InnerTubeAuthClient.load_saved()
        base_ua = _sanitize_browser_ua(getattr(existing, "user_agent", "") if existing else DEFAULT_UA)
        prev_hdr = str(getattr(existing, "cookie_header", "") or "")
        prev_map = _parse_cookie_header(prev_hdr)
        port = _pick_free_port()

        cmd = [
            exe,
            f"--user-data-dir={BROWSER_PROFILE_DIR}",
            f"--remote-debugging-port={port}",
            "--headless=new",
            f"--user-agent={base_ua}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-gpu",
            "--mute-audio",
            "https://www.youtube.com/",
        ]
        popen_kw: dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
            popen_kw["creationflags"] = subprocess.CREATE_NO_WINDOW

        try:
            proc = subprocess.Popen(cmd, **popen_kw)
        except Exception as exc:
            error_logger.log_auth_issue("Silent profile refresh failed to start browser", exc=exc)
            return False

        refreshed_cookies: list[dict[str, Any]] = []
        captured_ua = base_ua
        aborted_login_wall = False
        deadline = time.monotonic() + max(8, int(timeout_sec))

        async def _poll_refresh() -> list[dict[str, Any]]:
            nonlocal captured_ua, aborted_login_wall
            yt_seen_at: float | None = None
            login_wall_since: float | None = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    raw = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5).read()
                    targets = json.loads(raw)
                    page_target = next(
                        (t for t in targets if t.get("webSocketDebuggerUrl") and t.get("type") == "page"),
                        None,
                    )
                    if page_target:
                        cur_url = str(page_target.get("url") or "").lower()
                        is_login_wall = (
                            "accounts.google." in cur_url
                            and any(
                                seg in cur_url
                                for seg in ("/servicelogin", "/v3/signin", "/interactivelogin", "/accountchooser", "/signin/rejected")
                            )
                        )
                        if is_login_wall:
                            now = time.monotonic()
                            if login_wall_since is None:
                                login_wall_since = now
                            elif (now - login_wall_since) >= 2.0:
                                aborted_login_wall = True
                                return []
                        else:
                            login_wall_since = None

                        ws_url = page_target["webSocketDebuggerUrl"]
                        on_youtube = (
                            ("youtube.com" in cur_url or "music.youtube.com" in cur_url)
                            and "accounts.google" not in cur_url
                            and "consent.youtube" not in cur_url
                        )
                        if on_youtube:
                            now = time.monotonic()
                            if yt_seen_at is None:
                                yt_seen_at = now
                            async with aiohttp.ClientSession() as session:
                                async with session.ws_connect(ws_url, timeout=5) as ws:
                                    await ws.send_json({"id": 1, "method": "Network.getAllCookies"})
                                    msg = await ws.receive_json(timeout=5)
                                    cookies = (msg.get("result") or {}).get("cookies") or []
                                    yt_cookies = [
                                        c
                                        for c in cookies
                                        if "youtube.com" in str(c.get("domain", "")).lower()
                                        or "google.com" in str(c.get("domain", "")).lower()
                                    ]
                                    yt_map = {
                                        str(c.get("name") or ""): str(c.get("value") or "")
                                        for c in yt_cookies
                                        if "youtube.com" in str(c.get("domain", "")).lower()
                                    }
                                    names_yt = set(yt_map.keys())
                                    has_auth = bool({"SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"} & names_yt) and bool(
                                        {"SID", "__Secure-3PSID", "__Secure-1PSID"} & names_yt
                                    )
                                    rotated_any = any(
                                        yt_map.get(k) and yt_map.get(k) != prev_map.get(k)
                                        for k in ("__Secure-1PSIDTS", "__Secure-3PSIDTS", "SIDCC", "__Secure-1PSIDCC", "__Secure-3PSIDCC")
                                    )
                                    elapsed_yt = now - yt_seen_at
                                    if has_auth and (elapsed_yt >= 1.5 or (rotated_any and elapsed_yt >= 0.8)):
                                        try:
                                            await ws.send_json({"id": 2, "method": "Browser.getVersion"})
                                            vmsg = await ws.receive_json(timeout=2)
                                            ua_raw = str((vmsg.get("result") or {}).get("userAgent") or "")
                                            if ua_raw:
                                                captured_ua = _sanitize_browser_ua(ua_raw)
                                        except Exception:
                                            pass
                                        try:
                                            await ws.send_json({"id": 99, "method": "Browser.close"})
                                        except Exception:
                                            pass
                                        return yt_cookies
                except Exception:
                    pass
                await asyncio.sleep(0.35)
            return []

        try:
            refreshed_cookies = asyncio.run(_poll_refresh())
        finally:
            _cdp_close_browser(port, proc)

        if aborted_login_wall:
            error_logger.log_auth_issue("Silent profile refresh reached Google sign-in page; manual sign-in required")
            return False
        if not refreshed_cookies:
            error_logger.log_auth_issue("Silent profile refresh timed out without auth cookies")
            return False

        hdr, sapisid = _extract_yt_cookies_header(refreshed_cookies)
        if not hdr or not sapisid:
            error_logger.log_auth_issue("Silent profile refresh yielded incomplete YouTube cookies")
            return False

        client = InnerTubeAuthClient(
            cookie_header=hdr,
            sapisid=sapisid,
            account_label=getattr(existing, "account_label", "") or "",
            session_state="saved",
            user_agent=captured_ua,
        )
        if not client.account_label or client.account_label.startswith("Google"):
            fetched = client.fetch_account_name()
            if fetched:
                client.account_label = fetched
        client.save_session(label=client.account_label or "Google / YouTube", cookies_list=refreshed_cookies)
        error_logger.log_auth_issue("Silent Chromium profile cookie refresh completed", f"cookies={len(refreshed_cookies)}")
        return True
    finally:
        _BROWSER_LOCK.release()


def resolve_firefox_profile_path(folder: str | Path) -> str | None:
    """Locate a Firefox profile directory containing cookies.sqlite inside a standard or portable Firefox Data folder."""
    root = Path(folder)
    if not root.is_dir():
        return None
    if (root / "cookies.sqlite").is_file():
        return str(root)
    for rel in ("profile", "Data/profile", "Data"):
        cand = root / rel
        if (cand / "cookies.sqlite").is_file():
            return str(cand)
    candidates: list[Path] = []
    for base in (root, root / "Profiles", root / "Data", root / "Data" / "Profiles"):
        if base.is_dir():
            try:
                for sub in base.iterdir():
                    if sub.is_dir() and (sub / "cookies.sqlite").is_file():
                        candidates.append(sub / "cookies.sqlite")
            except OSError:
                pass
    if not candidates:
        try:
            for p in root.rglob("cookies.sqlite"):
                if len(p.relative_to(root).parts) <= 4:
                    candidates.append(p)
        except OSError:
            pass
    if not candidates:
        return None
    newest = max(candidates, key=lambda p: p.stat().st_mtime)
    return str(newest.parent)


def import_cookies_from_installed_browser(browser_name: str, profile: str | None = None) -> str:
    """Extract YouTube cookies from an installed or portable browser via yt-dlp's cookie extractor."""
    import yt_dlp.cookies

    resolved_profile = (profile or "").strip() or None
    if resolved_profile and browser_name.lower() == "firefox":
        found = resolve_firefox_profile_path(resolved_profile)
        resolved_profile = found or resolved_profile

    try:
        jar = yt_dlp.cookies.extract_cookies_from_browser(browser_name, profile=resolved_profile)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "dpapi" in low or "decrypt" in low:
            raise BrowserLoginError("dpapi", msg, browser=browser_name) from exc
        if "could not find" in low or "not exist" in low or isinstance(exc, FileNotFoundError):
            raise BrowserLoginError("browser_not_found", msg, browser=browser_name) from exc
        raise BrowserLoginError("cookie_import_failed", msg, browser=browser_name) from exc

    cookies_list: list[dict[str, Any]] = []
    for c in jar:
        dom = str(c.domain or "").lower()
        if "youtube.com" in dom or "google.com" in dom:
            cookies_list.append(
                {
                    "domain": c.domain,
                    "path": c.path or "/",
                    "secure": bool(c.secure),
                    "expires": c.expires or 0,
                    "name": c.name,
                    "value": c.value,
                }
            )

    _hdr, sapisid = _extract_yt_cookies_header(cookies_list)
    if not sapisid:
        raise BrowserLoginError("no_session", f"No active YouTube sign-in session found in {browser_name}.", browser=browser_name)

    client = InnerTubeAuthClient.from_cookies_list(cookies_list)
    label = client.fetch_account_name() or f"Google ({browser_name})"
    client.save_session(label=label, cookies_list=cookies_list)
    return label


def load_cookies_txt_as_list(path: Path) -> list[dict[str, Any]]:
    jar = http.cookiejar.MozillaCookieJar(str(path))
    jar.load(ignore_discard=True, ignore_expires=True)
    out: list[dict[str, Any]] = []
    for c in jar:
        out.append(
            {
                "domain": c.domain,
                "path": c.path or "/",
                "secure": bool(c.secure),
                "expires": c.expires or 0,
                "name": c.name,
                "value": c.value,
            }
        )
    return out


class InnerTubeAuthClient:
    """Authenticated YouTube InnerTube client using browser session cookies + SAPISIDHASH."""

    _SESSION_CACHE: dict[str, tuple[int, "InnerTubeAuthClient"]] = {}

    def __init__(
        self,
        cookie_header: str = "",
        sapisid: str = "",
        account_label: str = "",
        session_state: str = "saved",
        user_agent: str = "",
    ) -> None:
        self.cookie_header = cookie_header
        self.sapisid = sapisid
        self.account_label = account_label
        self.session_state = session_state if cookie_header and sapisid else "disconnected"
        self.user_agent = _sanitize_browser_ua(user_agent)
        self._api_key = ""
        self._client_name = "1"
        self._client_version = "2.20251101.00.00"
        self._visitor_data = ""
        self._session_index: str | None = None
        self._delegated_session_id: str | None = None
        self._user_session_id: str | None = None
        self._ytcfg_fetched_at: float = 0.0
        self._synced_cookies_mtime_ns = 0

    @classmethod
    def from_cookies_list(
        cls,
        cookies: list[dict[str, Any]],
        label: str = "",
        user_agent: str = "",
    ) -> "InnerTubeAuthClient":
        hdr, sapisid = _extract_yt_cookies_header(cookies)
        return cls(
            cookie_header=hdr,
            sapisid=sapisid,
            account_label=label,
            session_state="saved",
            user_agent=user_agent,
        )

    @classmethod
    def load_saved(cls) -> "InnerTubeAuthClient | None":
        with _SESSION_LOCK:
            if INNERTUBE_SESSION_FILE.is_file():
                try:
                    cache_key = str(INNERTUBE_SESSION_FILE.resolve())
                    mtime_ns = INNERTUBE_SESSION_FILE.stat().st_mtime_ns
                    cached = cls._SESSION_CACHE.get(cache_key)
                    if cached and cached[0] == mtime_ns and cached[1].is_valid():
                        cached[1].sync_from_cookies_txt()
                        return cached[1]
                    data = json.loads(INNERTUBE_SESSION_FILE.read_text(encoding="utf-8"))
                    if data.get("cookie_header") and data.get("sapisid"):
                        client = cls(
                            cookie_header=str(data["cookie_header"]),
                            sapisid=str(data["sapisid"]),
                            account_label=str(data.get("account_label") or "Google / YouTube"),
                            session_state="saved",
                            user_agent=str(data.get("user_agent") or ""),
                        )
                        if data.get("visitor_data"):
                            client._visitor_data = str(data["visitor_data"])
                        if data.get("session_index") is not None and str(data.get("session_index")) != "":
                            client._session_index = str(data["session_index"])
                        if data.get("delegated_session_id"):
                            client._delegated_session_id = str(data["delegated_session_id"])
                        if data.get("user_session_id"):
                            client._user_session_id = str(data["user_session_id"])
                        cls._SESSION_CACHE[cache_key] = (mtime_ns, client)
                        client.sync_from_cookies_txt()
                        return client
                except Exception as exc:
                    error_logger.log_auth_issue("Failed to load innertube_session.json", exc=exc)
            if COOKIES_TXT_FILE.is_file():
                try:
                    cookies = load_cookies_txt_as_list(COOKIES_TXT_FILE)
                    client = cls.from_cookies_list(cookies)
                    if client.is_valid():
                        try:
                            client._synced_cookies_mtime_ns = COOKIES_TXT_FILE.stat().st_mtime_ns
                        except OSError:
                            pass
                        return client
                except Exception as exc:
                    error_logger.log_auth_issue("Failed to load cookies.txt fallback", exc=exc)
            return None

    @classmethod
    def sync_active_from_cookies_txt(cls, path: Path | None = None) -> list[str]:
        """Pull rotated cookies saved by yt-dlp into the active InnerTube session."""
        with _SESSION_LOCK:
            target = path or COOKIES_TXT_FILE
            if not target.is_file():
                return []
            client: InnerTubeAuthClient | None = None
            if INNERTUBE_SESSION_FILE.is_file():
                try:
                    cache_key = str(INNERTUBE_SESSION_FILE.resolve())
                    cached = cls._SESSION_CACHE.get(cache_key)
                    if cached and cached[1].is_valid():
                        client = cached[1]
                except Exception:
                    pass
            if client is None:
                client = cls.load_saved()
            if client is None:
                return []
            return client.sync_from_cookies_txt(target)

    def sync_from_cookies_txt(self, path: Path | None = None) -> list[str]:
        """Merge rotated auth cookies written into cookies.txt (e.g. by yt-dlp) back into this session."""
        target = path or COOKIES_TXT_FILE
        with _SESSION_LOCK:
            if not target.is_file():
                return []
            try:
                mtime_ns = target.stat().st_mtime_ns
            except OSError:
                return []
            if mtime_ns and mtime_ns == self._synced_cookies_mtime_ns:
                return []
            try:
                cookies = load_cookies_txt_as_list(target)
            except Exception as exc:
                error_logger.log_auth_issue("Failed reading cookies.txt during sync", exc=exc)
                return []
            now_ts = int(time.time())
            yt_preferred: dict[str, str] = {}
            google_fallback: dict[str, str] = {}
            for c in cookies:
                fam = _normalize_cookie_domain_family(str(c.get("domain") or ""))
                if not fam:
                    continue
                name = str(c.get("name") or "").strip()
                val = str(c.get("value") or "").strip()
                if not name or name not in AUTH_COOKIE_NAMES or name in _GOOGLE_ONLY_COOKIE_NAMES or not val or val.lower() == "deleted":
                    continue
                try:
                    exp = int(float(c.get("expires") or 0))
                except Exception:
                    exp = 0
                if exp > 0 and exp < now_ts:
                    continue
                if fam == "youtube":
                    yt_preferred[name] = val
                elif fam == "google":
                    google_fallback[name] = val

            # If cookies.txt contains any YouTube-domain auth cookies, never pull .google.com cookies
            # into YouTube's Cookie header (prevents .google.com SID/HSID/SIDCC collisions).
            preferred = yt_preferred if yt_preferred else google_fallback

            by_name = _parse_cookie_header(self.cookie_header)
            # Strip any previously leaked Google-only cookies from cookie_header if present
            for gname in list(by_name.keys()):
                if gname in _GOOGLE_ONLY_COOKIE_NAMES:
                    by_name.pop(gname, None)
            changed: list[str] = []
            for name, val in preferred.items():
                if by_name.get(name) != val:
                    by_name[name] = val
                    changed.append(name)

            self._synced_cookies_mtime_ns = mtime_ns
            if not changed:
                return []

            self.cookie_header = _serialize_cookie_header(by_name)
            new_sapisid = by_name.get("SAPISID") or by_name.get("__Secure-3PAPISID") or by_name.get("__Secure-1PAPISID")
            if new_sapisid:
                self.sapisid = new_sapisid
            if INNERTUBE_SESSION_FILE.is_file():
                self.save_session()
            error_logger.log_auth_issue("Synced rotated cookies from cookies.txt", f"names={changed}")
            return changed

    def is_valid(self) -> bool:
        return bool(self.cookie_header and self.sapisid)

    def save_session(self, label: str = "", cookies_list: list[dict[str, Any]] | None = None) -> None:
        with _SESSION_LOCK:
            if label:
                self.account_label = label
            data_obj: dict[str, Any] = {
                "account_label": self.account_label,
                "sapisid": self.sapisid,
                "cookie_header": self.cookie_header,
                "user_agent": self.user_agent,
            }
            if self._visitor_data:
                data_obj["visitor_data"] = self._visitor_data
            if self._session_index is not None:
                data_obj["session_index"] = self._session_index
            if self._delegated_session_id:
                data_obj["delegated_session_id"] = self._delegated_session_id
            if self._user_session_id:
                data_obj["user_session_id"] = self._user_session_id
            payload = json.dumps(
                data_obj,
                ensure_ascii=False,
                indent=2,
            )
            _atomic_write_text(INNERTUBE_SESSION_FILE, payload)
            try:
                cache_key = str(INNERTUBE_SESSION_FILE.resolve())
                mtime_ns = INNERTUBE_SESSION_FILE.stat().st_mtime_ns
                self._SESSION_CACHE[cache_key] = (mtime_ns, self)
            except Exception:
                pass
            if cookies_list:
                write_netscape_cookies(cookies_list, COOKIES_TXT_FILE)
                try:
                    self._synced_cookies_mtime_ns = COOKIES_TXT_FILE.stat().st_mtime_ns
                except OSError:
                    pass

    @staticmethod
    def clear_session() -> None:
        with _SESSION_LOCK:
            try:
                InnerTubeAuthClient._SESSION_CACHE.pop(str(INNERTUBE_SESSION_FILE.resolve()), None)
            except Exception:
                InnerTubeAuthClient._SESSION_CACHE.clear()
            if INNERTUBE_SESSION_FILE.is_file():
                INNERTUBE_SESSION_FILE.unlink()

    def _sapisid_hash(self, origin: str = "https://www.youtube.com") -> str:
        ts = int(time.time())
        by_name = _parse_cookie_header(self.cookie_header)
        base_sid = (
            by_name.get("SAPISID")
            or by_name.get("__Secure-3PAPISID")
            or by_name.get("__Secure-1PAPISID")
            or self.sapisid
        )
        uid = str(self._user_session_id or "").strip()
        suffix = "_u" if uid else ""
        parts: list[str] = []
        for label, val in (
            ("SAPISIDHASH", base_sid),
            ("SAPISID1PHASH", by_name.get("__Secure-1PAPISID") or ""),
            ("SAPISID3PHASH", by_name.get("__Secure-3PAPISID") or ""),
        ):
            if not val:
                continue
            raw_in = f"{uid} {ts} {val} {origin}" if uid else f"{ts} {val} {origin}"
            digest = hashlib.sha1(raw_in.encode("utf-8")).hexdigest()
            parts.append(f"{label} {ts}_{digest}{suffix}")
        return " ".join(parts)

    def get_auth_headers(self, origin: str = "https://www.youtube.com") -> dict[str, str]:
        with _SESSION_LOCK:
            hdrs = {
                "User-Agent": self.user_agent or DEFAULT_UA,
                "Origin": origin,
                "X-Origin": origin,
                "Referer": origin.rstrip("/") + "/",
                "X-Youtube-Bootstrap-Logged-In": "true",
                "X-Goog-AuthUser": self._session_index if self._session_index is not None else "0",
                "Authorization": self._sapisid_hash(origin),
                "Cookie": self.cookie_header,
            }
            if self._delegated_session_id:
                hdrs["X-Goog-PageId"] = self._delegated_session_id
            if self._visitor_data:
                hdrs["X-Goog-Visitor-Id"] = self._visitor_data
            return hdrs

    def update_cookies_from_response(self, resp: Any) -> list[str]:
        """Merge rotating cookies (SIDCC, __Secure-1PSIDCC, __Secure-3PSIDCC, etc.) from an HTTP response."""
        if resp is None:
            return []
        incoming: list[tuple[str, str, str, int, bool]] = []
        jar = getattr(resp, "cookies", None)
        if jar is not None:
            try:
                for item in jar:
                    if hasattr(item, "name") and hasattr(item, "value"):
                        dom = str(getattr(item, "domain", "") or "")
                        exp = getattr(item, "expires", 0) or 0
                        sec = bool(getattr(item, "secure", False))
                        incoming.append((str(item.name), str(item.value), dom, int(exp or 0), sec))
                if not incoming and hasattr(jar, "items"):
                    for k, v in jar.items():
                        incoming.append((str(k), str(v), "", 0, str(k).startswith("__Secure-")))
            except Exception:
                pass

        # Fallback: parse Set-Cookie headers when mock/raw response didn't populate resp.cookies
        if not incoming:
            raw_hdrs: list[str] = []
            raw_obj = getattr(resp, "raw", None)
            raw_map = getattr(raw_obj, "headers", None)
            if raw_map is not None and hasattr(raw_map, "getlist"):
                raw_hdrs.extend(str(h) for h in raw_map.getlist("Set-Cookie") if h)
            else:
                hdrs = getattr(resp, "headers", None)
                if isinstance(hdrs, dict) or hasattr(hdrs, "get"):
                    sc = hdrs.get("Set-Cookie") or hdrs.get("set-cookie")
                    if sc:
                        raw_hdrs.append(str(sc))
            for raw_sc in raw_hdrs:
                parsed = http.cookies.SimpleCookie()
                try:
                    parsed.load(raw_sc)
                except Exception:
                    continue
                for name, morsel in parsed.items():
                    dom = str(morsel.get("domain") or "")
                    sec = bool(morsel.get("secure")) or name.startswith("__Secure-")
                    exp = 0
                    ma = str(morsel.get("max-age") or "").strip()
                    if ma.isdigit() and int(ma) > 0:
                        exp = int(time.time()) + int(ma)
                    incoming.append((str(name), str(morsel.value), dom, exp, sec))

        if not incoming:
            return []

        changed: list[str] = []
        updated_meta: dict[str, tuple[str, int, bool, str]] = {}
        login_info_wiped = False
        now_ts = int(time.time())
        with _SESSION_LOCK:
            by_name = _parse_cookie_header(self.cookie_header)
            for name, val, dom, exp, sec in incoming:
                if not name:
                    continue
                dom_fam = _normalize_cookie_domain_family(dom)
                if dom and not dom_fam:
                    continue
                if name == "LOGIN_INFO" and dom_fam != "google" and (not val or val.lower() == "deleted" or (exp > 0 and exp < now_ts)):
                    login_info_wiped = True
                    by_name.pop("LOGIN_INFO", None)
                    continue
                if name not in AUTH_COOKIE_NAMES or name in _GOOGLE_ONLY_COOKIE_NAMES or not val or val.lower() == "deleted":
                    continue
                if exp > 0 and exp < now_ts:
                    continue
                # InnerTube requests hit youtube.com / music.youtube.com; never pollute YouTube Cookie header with .google.com values.
                if dom_fam == "google":
                    continue
                if by_name.get(name) != val:
                    by_name[name] = val
                    changed.append(name)
                    updated_meta[name] = (dom or ".youtube.com", exp, sec, val)

            if login_info_wiped:
                self.cookie_header = _serialize_cookie_header(by_name)
                was_expired = self.session_state == "expired"
                self.session_state = "expired"
                if INNERTUBE_SESSION_FILE.is_file():
                    self.save_session()
                if not was_expired:
                    error_logger.log_auth_issue("Server wiped LOGIN_INFO cookie", "source=http")

            if not changed:
                return []

            self.cookie_header = _serialize_cookie_header(by_name)
            new_sapisid = by_name.get("SAPISID") or by_name.get("__Secure-3PAPISID") or by_name.get("__Secure-1PAPISID")
            if new_sapisid:
                self.sapisid = new_sapisid

            if INNERTUBE_SESSION_FILE.is_file():
                self.save_session()

            if COOKIES_TXT_FILE.is_file():
                try:
                    existing_list = load_cookies_txt_as_list(COOKIES_TXT_FILE)
                    by_idx: dict[tuple[str, str], list[int]] = {}
                    for i, c in enumerate(existing_list):
                        fam = _normalize_cookie_domain_family(str(c.get("domain") or "")) or "youtube"
                        by_idx.setdefault((str(c.get("name") or ""), fam), []).append(i)
                    fallback_exp = int(time.time()) + 30 * 86400
                    for cname, (cdom, cexp, csec, cval) in updated_meta.items():
                        exp_use = cexp if cexp > 0 else fallback_exp
                        target_fam = _normalize_cookie_domain_family(cdom) or "youtube"
                        key = (cname, target_fam)
                        if key in by_idx:
                            for idx in by_idx[key]:
                                existing_list[idx]["value"] = cval
                                if cexp > 0:
                                    existing_list[idx]["expires"] = cexp
                        else:
                            if cname.startswith("__Host-"):
                                netscape_dom = cdom or "www.youtube.com"
                            elif cdom:
                                netscape_dom = cdom if cdom.startswith(".") else f".{cdom.lstrip('.')}"
                            else:
                                netscape_dom = ".youtube.com"
                            existing_list.append(
                                {
                                    "domain": netscape_dom,
                                    "path": "/",
                                    "secure": bool(csec or cname.startswith("__Secure-") or cname.startswith("__Host-")),
                                    "expires": exp_use,
                                    "name": cname,
                                    "value": cval,
                                }
                            )
                    write_netscape_cookies(existing_list, COOKIES_TXT_FILE)
                    try:
                        self._synced_cookies_mtime_ns = COOKIES_TXT_FILE.stat().st_mtime_ns
                    except OSError:
                        pass
                except Exception as exc:
                    error_logger.log_auth_issue("Failed updating cookies.txt with rotated cookies", f"names={changed}", exc=exc)
            error_logger.log_auth_issue("Updated rotating cookies", f"source=http, names={changed}")

        return changed

    def _ensure_ytcfg(self, force: bool = False) -> None:
        if not force and self._api_key:
            if self._ytcfg_fetched_at <= 0.0 or (time.monotonic() - self._ytcfg_fetched_at) < 21600.0:
                return
        clean_hdr = _serialize_cookie_header(_parse_cookie_header(self.cookie_header))
        resp = requests.get(
            "https://www.youtube.com/",
            headers={
                "User-Agent": self.user_agent or DEFAULT_UA,
                "Cookie": clean_hdr,
                "Accept": "text/html",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=15,
        )
        self.update_cookies_from_response(resp)
        resp_url = str(getattr(resp, "url", "") or "").lower()
        if "accounts.google." in resp_url:
            self.session_state = "expired"
            error_logger.log_auth_issue("Homepage bootstrap redirected to sign-in", "state=expired")
            raise SessionExpiredError("Google/YouTube session expired.")
        resp.raise_for_status()
        html = resp.text
        m_key = re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html)
        m_ver = re.search(r'"(?:INNERTUBE_CONTEXT_CLIENT_VERSION|INNERTUBE_CLIENT_VERSION)"\s*:\s*"([^"]+)"', html)
        m_cname = re.search(r'"INNERTUBE_CONTEXT_CLIENT_NAME"\s*:\s*"?(\d+)"?', html)
        m_vis = re.search(r'"VISITOR_DATA"\s*:\s*"([^"]+)"', html)
        m_sidx = re.search(r'"(?:SESSION_INDEX|sessionIndex)"\s*:\s*"?(\d+)"?', html)
        m_del = re.search(r'"(?:DELEGATED_SESSION_ID|delegatedSessionId)"\s*:\s*"([^"]*)"', html)
        m_uid = re.search(r'"USER_SESSION_ID"\s*:\s*"([^"]*)"', html)
        meta_changed = False
        if m_key:
            self._api_key = m_key.group(1)
        if m_ver:
            self._client_version = m_ver.group(1)
        if m_cname:
            self._client_name = m_cname.group(1)
        if m_vis and m_vis.group(1) != self._visitor_data:
            self._visitor_data = m_vis.group(1)
            meta_changed = True
        if m_sidx and m_sidx.group(1) != self._session_index:
            self._session_index = m_sidx.group(1)
            meta_changed = True
        if m_del:
            del_val = m_del.group(1) or None
            if del_val != self._delegated_session_id:
                self._delegated_session_id = del_val
                meta_changed = True
        if m_uid:
            uid_val = m_uid.group(1) or None
            if uid_val != self._user_session_id:
                self._user_session_id = uid_val
                meta_changed = True
        self._ytcfg_fetched_at = time.monotonic()
        if meta_changed and INNERTUBE_SESSION_FILE.is_file():
            try:
                self.save_session()
            except Exception:
                pass
        if not self._api_key:
            raise RuntimeError("Could not obtain YouTube InnerTube API key.")

    def _post(self, endpoint: str, body: dict[str, Any], _retried_ytcfg: bool = False) -> dict[str, Any]:
        self._ensure_ytcfg()
        origin = "https://www.youtube.com"
        payload = {
            "context": {
                "client": {
                    "clientName": "WEB",
                    "clientVersion": self._client_version,
                    "hl": "en",
                    "gl": "US",
                }
            },
            **body,
        }
        headers = {
            "Content-Type": "application/json",
            "X-Youtube-Client-Name": self._client_name or "1",
            "X-Youtube-Client-Version": self._client_version,
            **self.get_auth_headers(origin),
        }
        resp = requests.post(
            f"https://www.youtube.com/youtubei/v1/{endpoint}?key={self._api_key}",
            headers=headers,
            json=payload,
            timeout=20,
        )
        status = int(getattr(resp, "status_code", 200) or 200)
        if status < 400:
            self.update_cookies_from_response(resp)
        if status == 403 and not _retried_ytcfg:
            try:
                self._ensure_ytcfg(force=True)
                return self._post(endpoint, body, _retried_ytcfg=True)
            except SessionExpiredError:
                raise
            except Exception:
                pass
        if status in (401, 403):
            self.session_state = "expired"
            error_logger.log_auth_issue("InnerTube request unauthorized", f"endpoint={endpoint}, status={status}")
            raise SessionExpiredError("Google/YouTube session expired.")
        resp.raise_for_status()
        data = resp.json()
        li = _response_logged_in_state(data)
        if li is False:
            was_expired = self.session_state == "expired"
            self.session_state = "expired"
            if not was_expired:
                error_logger.log_auth_issue("InnerTube response marked guest", f"endpoint={endpoint}, logged_in=False")
        elif li is True and self.session_state == "saved":
            self.session_state = "verified"
        return data

    def _verify_web_account_menu(self) -> tuple[str, bool | None]:
        """Cross-check https://www.youtube.com/youtubei/v1/account/account_menu before declaring expiration."""
        origin = "https://www.youtube.com"
        payload = {
            "context": {
                "client": {
                    "clientName": "WEB",
                    "clientVersion": self._client_version,
                    "hl": "en",
                    "gl": "US",
                }
            },
            "deviceTheme": "DEVICE_THEME_SUPPORTED",
        }
        headers = {
            "Content-Type": "application/json",
            "X-Youtube-Client-Name": self._client_name or "1",
            "X-Youtube-Client-Version": self._client_version,
            **self.get_auth_headers(origin),
        }
        url = "https://www.youtube.com/youtubei/v1/account/account_menu"
        if self._api_key:
            url = f"{url}?key={self._api_key}"
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=10)
            status = int(getattr(resp, "status_code", 200) or 200)
            if status < 400:
                self.update_cookies_from_response(resp)
            if status >= 500:
                return "error", None
            if status in (401, 403):
                return ("expired" if self._api_key else "error"), None
            if status >= 400:
                return "error", None
            data = resp.json()
        except Exception as exc:
            error_logger.log_auth_issue("WEB verify fallback request failed", exc=exc)
            return "error", None

        li = _response_logged_in_state(data)
        name = _find_first_text(data, "accountName")
        handle = _find_first_text(data, "channelHandle")
        has_acct_header = any("activeAccountHeaderRenderer" in d for d in _iter_dicts(data))
        if li is True or name or handle or has_acct_header:
            return "verified", li
        if li is False:
            return "expired", False
        return "ambiguous", None

    def verify_session(self) -> str:
        """Perform lightweight account checks to distinguish 'verified', 'expired', or 'saved'."""
        if not self.is_valid():
            self.session_state = "disconnected"
            return self.session_state
        origin = "https://music.youtube.com"
        payload = {
            "context": {
                "client": {
                    "clientName": "WEB_REMIX",
                    "clientVersion": "1.20260707.12.00",
                    "hl": "en",
                }
            },
            "deviceTheme": "DEVICE_THEME_SUPPORTED",
        }
        headers = {
            "Content-Type": "application/json",
            "X-Youtube-Client-Name": "67",
            "X-Youtube-Client-Version": "1.20260707.12.00",
            **self.get_auth_headers(origin),
        }
        status = 200
        try:
            resp = requests.post(
                "https://music.youtube.com/youtubei/v1/account/account_menu",
                headers=headers,
                json=payload,
                timeout=10,
            )
            status = int(getattr(resp, "status_code", 200) or 200)
            if status < 400:
                self.update_cookies_from_response(resp)
            if status in (401, 403):
                web_state, web_li = self._verify_web_account_menu()
                if web_state == "verified":
                    self.session_state = "verified"
                    error_logger.log_auth_issue(
                        "WEB fallback confirmed session after WEB_REMIX HTTP error",
                        f"ytm_status={status}",
                    )
                    return self.session_state
                if web_state == "error":
                    if self.session_state not in ("verified", "expired"):
                        self.session_state = "saved"
                    error_logger.log_auth_issue(
                        "Session verify inconclusive after WEB_REMIX HTTP error",
                        f"ytm_status={status}, web_li={web_li}",
                    )
                    return self.session_state
                self.session_state = "expired"
                error_logger.log_auth_issue(
                    "Session verified as expired",
                    f"ytm_status={status}, web_state={web_state}",
                )
                return self.session_state
            if status >= 500:
                error_logger.log_auth_issue("WEB_REMIX verify server error", f"status={status}")
                return self.session_state if self.session_state != "expired" else "saved"
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            # Keep 'saved' when offline/timeout — do not claim expiration on transient network loss.
            if self.session_state not in ("verified", "expired"):
                self.session_state = "saved"
            error_logger.log_auth_issue("Session verify transient network failure", f"state={self.session_state}", exc=exc)
            return self.session_state
        except Exception as exc:
            if self.session_state not in ("verified", "expired"):
                self.session_state = "saved"
            error_logger.log_auth_issue("Session verify unexpected error", f"state={self.session_state}", exc=exc)
            return self.session_state

        li = _response_logged_in_state(data)
        name = _find_first_text(data, "accountName")
        handle = _find_first_text(data, "channelHandle")
        has_acct_header = any("activeAccountHeaderRenderer" in d for d in _iter_dicts(data))
        if li is True or name or handle or has_acct_header:
            new_label = f"{name} ({handle})" if (name and handle) else (name or handle)
            if new_label and (not self.account_label or self.account_label.startswith("Google")):
                self.account_label = new_label
                try:
                    self.save_session()
                except Exception as exc:
                    error_logger.log_auth_issue("Failed persisting updated account label", exc=exc)
            self.session_state = "verified"
            return self.session_state

        # WEB_REMIX did not confirm login; cross-check WEB before marking session expired.
        web_state, web_li = self._verify_web_account_menu()
        if web_state == "verified":
            self.session_state = "verified"
            error_logger.log_auth_issue(
                "WEB fallback confirmed session after non-auth WEB_REMIX response",
                f"ytm_logged_in={li}",
            )
            return self.session_state
        if li is None and web_state in ("error", "ambiguous"):
            if self.session_state not in ("verified", "expired"):
                self.session_state = "saved"
            error_logger.log_auth_issue(
                "Session verify inconclusive (kept saved)",
                f"ytm_logged_in={li}, web_state={web_state}, web_li={web_li}",
            )
            return self.session_state

        self.session_state = "expired"
        error_logger.log_auth_issue(
            "Session verified as expired",
            f"ytm_logged_in={li}, web_state={web_state}, web_li={web_li}",
        )
        return self.session_state

    def fetch_account_name(self) -> str:
        try:
            data = self._post("account/account_menu", {"deviceTheme": "DEVICE_THEME_SUPPORTED"})
            name = _find_first_text(data, "accountName")
            handle = _find_first_text(data, "channelHandle")
            if name and handle:
                self.session_state = "verified"
                return f"{name} ({handle})"
            if name or handle:
                self.session_state = "verified"
                return name or handle
            return ""
        except Exception as exc:
            error_logger.log_auth_issue("fetch_account_name failed", exc=exc)
            return ""

    def fetch_subscribed_channels(self) -> list[dict[str, str]]:
        channels: dict[str, dict[str, str]] = {}

        def _collect_from_browse(payload: dict[str, Any]) -> list[str]:
            tokens: list[str] = []
            for node in _iter_dicts(payload):
                for key in ("channelRenderer", "gridChannelRenderer"):
                    if key in node:
                        ch = node[key]
                        cid = str(ch.get("channelId") or "")
                        title = _runs_text(ch.get("title"))
                        if cid:
                            channels[cid] = {
                                "channel_id": cid,
                                "title": title or cid,
                                "url": f"https://www.youtube.com/channel/{cid}",
                            }
                cc = node.get("continuationCommand")
                if isinstance(cc, dict) and cc.get("token"):
                    tokens.append(str(cc["token"]))
            return tokens

        # 1. Fetch FEchannels and follow pagination continuations (so >100 subscriptions load completely)
        try:
            data = self._post("browse", {"browseId": "FEchannels"})
            queue = _collect_from_browse(data)
            seen_tokens: set[str] = set()
            pages = 0
            while queue and pages < 20:
                tok = queue.pop(0)
                if tok in seen_tokens:
                    continue
                seen_tokens.add(tok)
                pages += 1
                next_data = self._post("browse", {"continuation": tok})
                queue.extend(_collect_from_browse(next_data))
        except Exception as exc:
            error_logger.log_auth_issue("fetch_subscribed_channels(FEchannels) failed", exc=exc)

        # 2. Also inspect guide endpoint (catches any channels missed by FEchannels)
        try:
            gdata = self._post("guide", {})
            for node in _iter_dicts(gdata):
                ge = node.get("guideEntryRenderer")
                if not isinstance(ge, dict):
                    continue
                ep = (ge.get("navigationEndpoint") or {}).get("browseEndpoint") or {}
                cid = str(ep.get("browseId") or "")
                if cid.startswith("UC"):
                    title = (
                        _runs_text(ge.get("formattedTitle"))
                        or _runs_text(ge.get("title"))
                        or str((ge.get("accessibility") or {}).get("accessibilityData", {}).get("label") or cid)
                    )
                    channels.setdefault(
                        cid,
                        {
                            "channel_id": cid,
                            "title": title.strip() or cid,
                            "url": f"https://www.youtube.com/channel/{cid}",
                        },
                    )
        except Exception as exc:
            error_logger.log_auth_issue("fetch_subscribed_channels(guide) failed", exc=exc)

        return list(channels.values())

    def _fetch_browse_paged(
        self,
        browse_id: str,
        start: int = 1,
        limit: int = 50,
    ) -> tuple[list[VideoItem], bool]:
        start_idx = max(1, start)
        target_total = (start_idx - 1 + limit + 1) if limit > 0 else 10000
        max_pages = max(25, (target_total // 20) + 5) if limit > 0 else 200
        items: list[VideoItem] = []
        seen_ids: set[str] = set()
        seen_tokens: set[str] = set()

        data = self._post("browse", {"browseId": browse_id})
        if (
            browse_id in ("VLLM", "VLWL", "FEsubscriptions", "FEhistory", "FElibrary", "FEplaylist_aggregation")
            and _response_logged_in_state(data) is False
        ):
            self.session_state = "expired"
            error_logger.log_auth_issue("Personal browse feed marked guest", f"browse_id={browse_id}, logged_in=False")
            raise SessionExpiredError("Google/YouTube session expired.")
        queue: list[str] = []
        while True:
            page_items = _extract_videos_from_browse(data, limit=max(200, target_total - len(items)))
            for it in page_items:
                if it.video_id not in seen_ids:
                    seen_ids.add(it.video_id)
                    items.append(it)
            if len(items) >= target_total:
                break
            for node in _iter_dicts(data):
                cc = node.get("continuationCommand")
                if isinstance(cc, dict) and cc.get("token"):
                    tok = str(cc["token"])
                    if tok not in seen_tokens:
                        queue.append(tok)
            while queue and queue[0] in seen_tokens:
                queue.pop(0)
            if not queue or len(seen_tokens) >= max_pages:
                break
            tok = queue.pop(0)
            seen_tokens.add(tok)
            data = self._post("browse", {"continuation": tok})

        window = items[start_idx - 1:]
        if limit > 0:
            has_more = len(window) > limit
            return window[:limit], has_more
        return window, False

    def fetch_subscriptions_feed_paged(self, start: int = 1, limit: int = 50) -> tuple[list[VideoItem], bool]:
        return self._fetch_browse_paged("FEsubscriptions", start=start, limit=limit)

    def fetch_home_feed_paged(self, start: int = 1, limit: int = 50) -> tuple[list[VideoItem], bool]:
        return self._fetch_browse_paged("FEwhat_to_watch", start=start, limit=limit)

    def fetch_subscriptions_feed(self, limit: int = 50) -> list[VideoItem]:
        items, _more = self.fetch_subscriptions_feed_paged(start=1, limit=limit)
        return items

    def fetch_history_paged(self, start: int = 1, limit: int = 50) -> tuple[list[VideoItem], bool]:
        return self._fetch_browse_paged("FEhistory", start=start, limit=limit)

    def fetch_liked_videos(self, limit: int = 40) -> list[VideoItem]:
        return self.fetch_playlist_videos("LL", limit=limit)

    def fetch_playlist_videos_paged(
        self,
        playlist_id_or_url: str,
        start: int = 1,
        limit: int = 50,
    ) -> tuple[list[VideoItem], bool]:
        pid = playlist_id_or_url.strip()
        m = re.search(r"[?&]list=([A-Za-z0-9_-]+)", pid)
        if m:
            pid = m.group(1)
        browse_id = pid if pid.startswith("VL") else f"VL{pid}"
        return self._fetch_browse_paged(browse_id, start=start, limit=limit)

    def fetch_playlist_videos(self, playlist_id_or_url: str, limit: int = 200) -> list[VideoItem]:
        items, _more = self.fetch_playlist_videos_paged(playlist_id_or_url, start=1, limit=limit)
        return items

    def fetch_playlists(self) -> list[VideoItem]:
        playlists: dict[str, VideoItem] = {}

        # 1. Library Playlists tab (contains all user-created and saved playlists + LL + WL)
        for root_bid in ("FEplaylist_aggregation", "FElibrary"):
            try:
                data = self._post("browse", {"browseId": root_bid})
                queue = _extract_playlists_from_payload(data, playlists)
                seen_tokens: set[str] = set()
                pages = 0
                while queue and pages < 50:
                    tok = queue.pop(0)
                    if tok in seen_tokens:
                        continue
                    seen_tokens.add(tok)
                    pages += 1
                    next_data = self._post("browse", {"continuation": tok})
                    queue.extend(_extract_playlists_from_payload(next_data, playlists))
            except Exception:
                pass

        # 2. Sidebar guide fallback (catches Watch Later / Liked Videos if omitted)
        try:
            gdata = self._post("guide", {})
            for node in _iter_dicts(gdata):
                ge = node.get("guideEntryRenderer")
                if not isinstance(ge, dict):
                    continue
                browse = (ge.get("navigationEndpoint") or {}).get("browseEndpoint") or {}
                bid = str(browse.get("browseId") or "")
                if bid.startswith("VL"):
                    pid = bid[2:]
                    if pid and pid not in playlists:
                        title = _runs_text(ge.get("title")) or str(ge.get("formattedTitle", {}).get("simpleText") or pid)
                        playlists[pid] = VideoItem(
                            video_id=pid,
                            title=title,
                            url=f"https://www.youtube.com/playlist?list={pid}",
                            item_type="playlist",
                        )
        except Exception as exc:
            error_logger.log_auth_issue("fetch_playlists failed", exc=exc)

        return list(playlists.values())

    def rate_video(self, video_id: str, rating: str) -> None:
        endpoint = {
            "like": "like/like",
            "dislike": "like/dislike",
            "none": "like/removelike",
        }.get(rating)
        if not endpoint:
            raise ValueError(f"Unsupported rating: {rating}")
        self._post(endpoint, {"target": {"videoId": video_id}})

    def subscribe_channel(self, channel_id: str, subscribe: bool = True) -> None:
        ep = "subscription/subscribe" if subscribe else "subscription/unsubscribe"
        self._post(ep, {"channelIds": [channel_id]})

    def get_add_to_playlist_options(self, video_id: str) -> list[dict[str, Any]]:
        data = self._post("playlist/get_add_to_playlist", {"videoIds": [video_id]})
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for node in _iter_dicts(data):
            opt = node.get("playlistAddToOptionRenderer")
            if isinstance(opt, dict):
                pid = str(opt.get("playlistId") or "")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                title = _runs_text(opt.get("title")) or pid
                contains = str(opt.get("containsSelectedVideos") or "NONE").upper() == "ALL"
                out.append({"playlist_id": pid, "title": title, "contains": contains})
        return out

    def edit_playlist_video(self, playlist_id: str, video_id: str, add: bool = True) -> None:
        if add:
            action = {"action": "ACTION_ADD_VIDEO", "addedVideoId": video_id}
        else:
            action = {"action": "ACTION_REMOVE_VIDEO_BY_VIDEO_ID", "removedVideoId": video_id}
        self._post("browse/edit_playlist", {"playlistId": playlist_id, "actions": [action]})

    def create_playlist(
        self,
        title: str,
        privacy_status: str = "PRIVATE",
        video_ids: list[str] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "title": title.strip(),
            "privacyStatus": privacy_status if privacy_status in ("PRIVATE", "UNLISTED", "PUBLIC") else "PRIVATE",
        }
        if video_ids:
            payload["videoIds"] = list(video_ids)
        resp = self._post("playlist/create", payload)
        return str(resp.get("playlistId") or "")

    def rename_playlist(self, playlist_id: str, new_title: str) -> None:
        self._post(
            "browse/edit_playlist",
            {
                "playlistId": playlist_id,
                "actions": [{"action": "ACTION_SET_PLAYLIST_NAME", "playlistName": new_title.strip()}],
            },
        )

    def delete_playlist(self, playlist_id: str) -> None:
        self._post("playlist/delete", {"playlistId": playlist_id})

    def set_playlist_privacy(self, playlist_id: str, privacy_status: str) -> None:
        priv = str(privacy_status or "PRIVATE").upper()
        if priv not in ("PRIVATE", "UNLISTED", "PUBLIC"):
            priv = "PRIVATE"
        self._post(
            "browse/edit_playlist",
            {
                "playlistId": playlist_id,
                "actions": [{"action": "ACTION_SET_PLAYLIST_PRIVACY", "playlistPrivacy": priv}],
            },
        )

    def set_playlist_description(self, playlist_id: str, description: str) -> None:
        self._post(
            "browse/edit_playlist",
            {
                "playlistId": playlist_id,
                "actions": [{"action": "ACTION_SET_PLAYLIST_DESCRIPTION", "playlistDescription": description}],
            },
        )

    def move_playlist_video(
        self,
        playlist_id: str,
        set_video_id: str,
        target_set_video_id: str | None = None,
    ) -> None:
        if not playlist_id or not set_video_id:
            raise ValueError("Playlist ID and setVideoId are required to reorder playlist items.")
        action: dict[str, Any] = {
            "action": "ACTION_MOVE_VIDEO_BEFORE",
            "setVideoId": set_video_id,
        }
        if target_set_video_id:
            action["movedSetVideoIdPredecessor"] = target_set_video_id
        self._post("browse/edit_playlist", {"playlistId": playlist_id, "actions": [action]})

    def create_comment(self, video_id: str, text: str) -> dict[str, Any]:
        clean = text.strip()
        if not clean:
            raise ValueError("Comment text cannot be empty.")
        d0 = self._post("next", {"videoId": video_id})
        params = ""
        tokens: list[str] = []
        for node in _iter_dicts(d0):
            cc = node.get("continuationCommand")
            if isinstance(cc, dict) and cc.get("token"):
                tokens.append(str(cc["token"]))
        if tokens:
            dc = self._post("next", {"continuation": tokens[0]})
            for node in _iter_dicts(dc):
                p = node.get("createCommentParams")
                if isinstance(p, str) and p:
                    params = p
                    break
        if not params:
            for node in _iter_dicts(d0):
                p = node.get("createCommentParams")
                if isinstance(p, str) and p:
                    params = p
                    break
        if not params:
            raise RuntimeError("Could not obtain createCommentParams for commenting.")
        return self._post("comment/create_comment", {"createCommentParams": params, "commentText": clean})

    def reply_to_comment(self, create_reply_params: str, text: str) -> dict[str, Any]:
        clean = text.strip()
        if not clean:
            raise ValueError("Reply text cannot be empty.")
        if not create_reply_params:
            raise RuntimeError("Reply parameters missing for this comment.")
        return self._post(
            "comment/create_comment_reply",
            {"createReplyParams": create_reply_params, "commentText": clean},
        )

    def perform_comment_action(self, action_token: str) -> dict[str, Any]:
        if not action_token:
            raise RuntimeError("Action token missing for this comment.")
        return self._post("comment/perform_comment_action", {"actions": [action_token]})

    def edit_comment(self, update_params: str, new_text: str) -> dict[str, Any]:
        clean = (new_text or "").strip()
        if not clean:
            raise ValueError("Comment text cannot be empty.")
        if not update_params:
            raise RuntimeError("Update parameters missing for this comment.")
        return self._post(
            "comment/update_comment",
            {"updateCommentParams": update_params, "commentText": clean},
        )

    def send_live_chat_message(self, send_params: str, message_text: str) -> dict[str, Any]:
        clean = (message_text or "").strip()
        if not clean:
            raise ValueError("Chat message cannot be empty.")
        if not send_params:
            raise RuntimeError("Live chat send parameters are missing (chat may be read-only or disabled).")
        import secrets

        return self._post(
            "live_chat/send_message",
            {
                "params": send_params,
                "richMessage": {"textSegments": [{"text": clean}]},
                "clientMessageId": f"AccessTube-{secrets.token_hex(8)}",
            },
        )

    def fetch_notifications(self, limit: int = 50) -> list[VideoItem]:
        """Fetch YouTube account Bell notifications inbox."""
        data = self._post(
            "notification/get_notification_menu",
            {"notificationsMenuRequestType": "NOTIFICATIONS_MENU_REQUEST_TYPE_INBOX"},
        )
        items: list[VideoItem] = []
        seen: set[str] = set()
        for node in _iter_dicts(data):
            nr = node.get("notificationRenderer")
            if not isinstance(nr, dict):
                continue
            nid = str(nr.get("notificationId") or "")
            if nid and nid in seen:
                continue
            if nid:
                seen.add(nid)
            msg = _runs_text(nr.get("shortMessage")) or _runs_text(nr.get("title")) or "Notification"
            sent = _runs_text(nr.get("sentTimeText"))
            nav = nr.get("navigationEndpoint") or {}
            we = nav.get("watchEndpoint") or {}
            be = nav.get("browseEndpoint") or {}
            vid = str(we.get("videoId") or "")
            ch_id = str(be.get("browseId") or "") if str(be.get("browseId") or "").startswith("UC") else ""
            ch_name = ""
            # Extract channel name from footer / text if present
            if not vid and not ch_id:
                url = str(((nav.get("commandMetadata") or {}).get("webCommandMetadata") or {}).get("url") or "")
                if url and not url.startswith("http"):
                    url = f"https://www.youtube.com{url}"
            else:
                url = (
                    f"https://www.youtube.com/watch?v={vid}"
                    if vid
                    else f"https://www.youtube.com/channel/{ch_id}"
                )
            comment_params = str(we.get("params") or "")
            is_read = bool(nr.get("read", False))
            items.append(
                VideoItem(
                    video_id=vid or ch_id or nid,
                    title=msg,
                    url=url or "https://www.youtube.com/",
                    channel=ch_name,
                    channel_id=ch_id,
                    channel_url=f"https://www.youtube.com/channel/{ch_id}" if ch_id else "",
                    published=sent,
                    item_type="video" if vid else ("channel" if ch_id else "video"),
                    notif_data={
                        "notification_id": nid,
                        "video_id": vid,
                        "channel_id": ch_id,
                        "comment_params": comment_params,
                        "is_read": is_read,
                    },
                )
            )
            if limit > 0 and len(items) >= limit:
                break
        return items

    def set_channel_notification_preference(self, channel_id: str, mode: str) -> bool:
        """Set YouTube Bell notification level ('all' | 'personalized' | 'none') for a channel."""
        cid = (channel_id or "").strip()
        if not cid or not self.is_valid():
            raise RuntimeError("Valid Google session and channel ID are required.")
        data = self._post("browse", {"browseId": cid})
        mode_low = (mode or "personalized").strip().lower()
        target_keywords = {
            "all": ("all", "все", "tümü", "hamısı"),
            "personalized": ("personal", "персонал", "kişiselleş", "fərdi"),
            "none": ("none", "off", "отключ", "hiç", "heç", "yox"),
        }.get(mode_low, ("personal",))

        chosen_params = ""
        for node in _iter_dicts(data):
            snt = node.get("subscriptionNotificationToggleButtonRenderer")
            if not isinstance(snt, dict):
                continue
            for subn in _iter_dicts(snt):
                ep = subn.get("modifyChannelNotificationPreferenceEndpoint")
                if isinstance(ep, dict) and ep.get("params"):
                    text_ctx = (
                        _runs_text(subn.get("text"))
                        or str(((subn.get("accessibility") or {}).get("accessibilityData") or {}).get("label") or "")
                    ).lower()
                    if any(k in text_ctx for k in target_keywords):
                        chosen_params = str(ep["params"])
                        break
            if chosen_params:
                break

        if not chosen_params:
            raise RuntimeError("Notification preference option is unavailable (ensure you are subscribed to this channel).")
        self._post("notification/modify_channel_notification_preference", {"params": chosen_params})
        return True

    def report_watch_history(self, video_id: str) -> None:
        """Report playback + initial watchtime ping so YouTube marks this video in account Watch History."""
        if not video_id or not self.is_valid():
            return
        import secrets
        from urllib.parse import urlencode

        data = self._post(
            "player",
            {
                "videoId": video_id,
                "playbackContext": {
                    "contentPlaybackContext": {"html5Preference": "HTML5_PREF_WANTS"}
                },
            },
        )
        pt = data.get("playbackTracking") or {}
        pb_url = str((pt.get("videostatsPlaybackUrl") or {}).get("baseUrl") or "")
        wt_url = str((pt.get("videostatsWatchtimeUrl") or {}).get("baseUrl") or "")
        if not pb_url:
            return
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
        cpn = "".join(secrets.choice(alphabet) for _ in range(16))
        headers = {
            "User-Agent": DEFAULT_UA,
            "Origin": "https://www.youtube.com",
            "Referer": f"https://www.youtube.com/watch?v={video_id}",
            "Cookie": self.cookie_header,
        }
        common_q = urlencode({"cpn": cpn, "el": "detailpage", "ver": "2", "fmt": "251"})
        sep1 = "&" if "?" in pb_url else "?"
        requests.get(f"{pb_url}{sep1}{common_q}", headers=headers, timeout=10)
        if wt_url:
            wt_q = urlencode({"cpn": cpn, "el": "detailpage", "ver": "2", "fmt": "251", "st": "0", "et": "5", "state": "playing"})
            sep2 = "&" if "?" in wt_url else "?"
            requests.get(f"{wt_url}{sep2}{wt_q}", headers=headers, timeout=10)


def _runs_text(obj: Any) -> str:
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return str(obj["simpleText"])
    runs = obj.get("runs")
    if isinstance(runs, list):
        return "".join(str(r.get("text") or "") for r in runs if isinstance(r, dict))
    return ""


def _iter_dicts(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _iter_dicts(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_dicts(item)


def _find_first_text(data: Any, key: str) -> str:
    for d in _iter_dicts(data):
        if key in d:
            txt = _runs_text(d[key])
            if txt:
                return txt
    return ""


def _extract_videos_from_browse(data: dict[str, Any], limit: int = 50) -> list[VideoItem]:
    items: list[VideoItem] = []
    seen: set[str] = set()
    for node in _iter_dicts(data):
        # Classic videoRenderer / gridVideoRenderer / playlistVideoRenderer
        vr = node.get("videoRenderer") or node.get("gridVideoRenderer") or node.get("playlistVideoRenderer")
        if isinstance(vr, dict):
            vid = str(vr.get("videoId") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            title = _runs_text(vr.get("title")) or vid
            channel = _runs_text(vr.get("longBylineText")) or _runs_text(vr.get("shortBylineText")) or _runs_text(vr.get("ownerText"))
            dur = _runs_text(vr.get("lengthText"))
            pub = _runs_text(vr.get("publishedTimeText"))

            cid = ""
            for byline_key in ("longBylineText", "shortBylineText", "ownerText"):
                bl = vr.get(byline_key) or {}
                for run in bl.get("runs") or []:
                    ep = (run.get("navigationEndpoint") or {}).get("browseEndpoint") or {}
                    if str(ep.get("browseId") or "").startswith("UC"):
                        cid = str(ep["browseId"])
                        break
                if cid:
                    break

            items.append(
                VideoItem(
                    video_id=vid,
                    title=title,
                    url=f"https://www.youtube.com/watch?v={vid}",
                    channel=channel,
                    channel_id=cid,
                    channel_url=f"https://www.youtube.com/channel/{cid}" if cid else "",
                    duration_str=dur,
                    published=pub,
                    item_type="video",
                    set_video_id=str(vr.get("setVideoId") or ""),
                )
            )
            if len(items) >= limit:
                break

        # Newer YouTube lockupViewModel
        lvm = node.get("lockupViewModel")
        if isinstance(lvm, dict) and lvm.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
            vid = str(lvm.get("contentId") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            meta = lvm.get("metadata", {}).get("lockupMetadataViewModel", {})
            title = str((meta.get("title") or {}).get("content") or vid)
            channel = ""
            pub = ""
            rows = (meta.get("metadata") or {}).get("contentMetadataViewModel", {}).get("metadataRows") or []
            if rows:
                parts0 = rows[0].get("metadataParts") or []
                if parts0:
                    channel = str((parts0[0].get("text") or {}).get("content") or "")
                if len(rows) > 1:
                    parts1 = rows[1].get("metadataParts") or []
                    if parts1:
                        pub = str((parts1[-1].get("text") or {}).get("content") or "")
            items.append(
                VideoItem(
                    video_id=vid,
                    title=title,
                    url=f"https://www.youtube.com/watch?v={vid}",
                    channel=channel,
                    published=pub,
                    item_type="video",
                )
            )
            if len(items) >= limit:
                break

        # YouTube Shorts shelf / grid items (shortsLockupViewModel / reelItemRenderer)
        slvm = node.get("shortsLockupViewModel")
        if isinstance(slvm, dict):
            nav_cmd = ((slvm.get("onTap") or {}).get("innertubeCommand") or {})
            vid = str((nav_cmd.get("reelWatchEndpoint") or {}).get("videoId") or "")
            if not vid:
                ent = str(slvm.get("entityId") or "")
                if ent.startswith("shorts-shelf-item-"):
                    vid = ent.removeprefix("shorts-shelf-item-")
            if vid and vid not in seen:
                seen.add(vid)
                om = slvm.get("overlayMetadata") or {}
                title = (
                    _runs_text(om.get("primaryText"))
                    or str((om.get("primaryText") or {}).get("content") or "")
                    or str(slvm.get("accessibilityText") or "").split(" - play Short")[0].strip()
                    or vid
                )
                views = _runs_text(om.get("secondaryText")) or str((om.get("secondaryText") or {}).get("content") or "")
                items.append(
                    VideoItem(
                        video_id=vid,
                        title=title,
                        url=f"https://www.youtube.com/shorts/{vid}",
                        duration_str="Shorts",
                        published=views,
                        item_type="video",
                    )
                )
                if len(items) >= limit:
                    break
    return items


def _extract_playlists_from_payload(payload: dict[str, Any], out: dict[str, VideoItem]) -> list[str]:
    """Collect playlist items (classic renderers + newer lockupViewModel) and continuation tokens."""
    tokens: list[str] = []
    for node in _iter_dicts(payload):
        for key in ("playlistRenderer", "gridPlaylistRenderer", "compactPlaylistRenderer"):
            pr = node.get(key)
            if isinstance(pr, dict):
                pid = str(pr.get("playlistId") or "")
                if pid and pid not in out:
                    title = _runs_text(pr.get("title")) or pid
                    channel = _runs_text(pr.get("shortBylineText")) or _runs_text(pr.get("longBylineText"))
                    count_txt = _runs_text(pr.get("videoCountText")) or _runs_text(pr.get("videoCountShortText"))
                    out[pid] = VideoItem(
                        video_id=pid,
                        title=title,
                        url=f"https://www.youtube.com/playlist?list={pid}",
                        channel=channel,
                        published=count_txt,
                        item_type="playlist",
                    )

        lvm = node.get("lockupViewModel")
        if isinstance(lvm, dict) and lvm.get("contentType") == "LOCKUP_CONTENT_TYPE_PLAYLIST":
            pid = str(lvm.get("contentId") or "")
            if pid and pid not in out:
                meta = (lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                title = str((meta.get("title") or {}).get("content") or pid)
                channel = ""
                rows = ((meta.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []
                if rows:
                    parts0 = rows[0].get("metadataParts") or []
                    if parts0:
                        channel = str((parts0[0].get("text") or {}).get("content") or "")
                out[pid] = VideoItem(
                    video_id=pid,
                    title=title,
                    url=f"https://www.youtube.com/playlist?list={pid}",
                    channel=channel,
                    item_type="playlist",
                )

        cc = node.get("continuationCommand")
        if isinstance(cc, dict) and cc.get("token"):
            tokens.append(str(cc["token"]))
    return tokens


def _parse_chat_item_dict(item: dict[str, Any]) -> dict[str, str] | None:
    """Parse one liveChat item dict into {id, author, text, time_text, kind, badge}."""
    if not isinstance(item, dict):
        return None
    for rkey in (
        "liveChatTextMessageRenderer",
        "liveChatPaidMessageRenderer",
        "liveChatPaidStickerRenderer",
        "liveChatMembershipItemRenderer",
        "liveChatSponsorshipsGiftPurchaseAnnouncementRenderer",
    ):
        r = item.get(rkey)
        if not isinstance(r, dict):
            continue
        mid = str(r.get("id") or "")
        author = _runs_text(r.get("authorName")) or ""
        if rkey == "liveChatSponsorshipsGiftPurchaseAnnouncementRenderer":
            hdr = ((r.get("header") or {}).get("liveChatSponsorshipsHeaderRenderer") or {})
            author = _runs_text(hdr.get("authorName")) or author
            msg = _runs_text(hdr.get("primaryText")) or "Gifted memberships"
        else:
            msg = _runs_text(r.get("message")) or _runs_text(r.get("headerSubtext")) or _runs_text(r.get("headerPrimaryText"))
        amount = _runs_text(r.get("purchaseAmountText"))
        if amount:
            msg = f"[{amount}] {msg}".strip()
        time_txt = _runs_text(r.get("timestampText"))
        badges: list[str] = []
        for b in r.get("authorBadges") or []:
            lr = (b.get("liveChatAuthorBadgeRenderer") or {})
            tip = str(lr.get("tooltip") or "").strip()
            if tip:
                badges.append(tip)
        if not author and not msg:
            continue
        return {
            "id": mid,
            "author": author or "User",
            "text": msg or "",
            "time_text": time_txt,
            "badge": ", ".join(badges),
            "kind": rkey,
        }
    return None


def parse_live_chat_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Parse live_chat/get_live_chat or get_live_chat_replay JSON response cleanly."""
    lco = ((data.get("continuationContents") or {}).get("liveChatContinuation") or {})
    messages: list[dict[str, str]] = []

    def _collect_actions(actions_list: list[Any]) -> None:
        for act in actions_list or []:
            if not isinstance(act, dict):
                continue
            acia = act.get("addChatItemAction")
            if isinstance(acia, dict):
                parsed = _parse_chat_item_dict(acia.get("item") or {})
                if parsed:
                    messages.append(parsed)
                continue
            rcia = act.get("replayChatItemAction")
            if isinstance(rcia, dict):
                _collect_actions(rcia.get("actions") or [])

    _collect_actions(lco.get("actions") or [])

    next_tok = ""
    timeout_ms = 3000
    is_replay = False
    for cont in lco.get("continuations") or []:
        if not isinstance(cont, dict):
            continue
        for ckey in (
            "invalidationContinuationData",
            "timedContinuationData",
            "reloadContinuationData",
            "liveChatReplayContinuationData",
        ):
            cdata = cont.get(ckey)
            if isinstance(cdata, dict) and cdata.get("continuation"):
                next_tok = str(cdata["continuation"])
                if ckey == "liveChatReplayContinuationData":
                    is_replay = True
                if cdata.get("timeoutMs"):
                    try:
                        timeout_ms = max(1500, min(15000, int(cdata["timeoutMs"])))
                    except Exception:
                        pass
                break
        if next_tok:
            break

    view_modes: list[tuple[str, str]] = []
    hdr = ((lco.get("header") or {}).get("liveChatHeaderRenderer") or {})
    sub_items = (((hdr.get("viewSelector") or {}).get("sortFilterSubMenuRenderer") or {}).get("subMenuItems") or [])
    for sm in sub_items:
        title = str(sm.get("title") or "").strip()
        tok = str((((sm.get("continuation") or {}).get("reloadContinuationData") or {}).get("continuation")) or "")
        if title and tok:
            view_modes.append((title, tok))

    send_params = ""
    ap = (lco.get("actionPanel") or {}).get("liveChatMessageInputRenderer") or {}
    send_ep = (((((ap.get("sendButton") or {}).get("buttonRenderer") or {}).get("serviceEndpoint") or {}).get("sendLiveChatMessageEndpoint")) or {})
    if send_ep.get("params"):
        send_params = str(send_ep["params"])

    return {
        "messages": messages,
        "continuation": next_tok,
        "timeout_ms": timeout_ms,
        "view_modes": view_modes,
        "send_params": send_params,
        "is_replay": is_replay,
    }
