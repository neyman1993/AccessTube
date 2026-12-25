from __future__ import annotations

import datetime
import platform
import sys
import traceback
from pathlib import Path


def _base_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _describe_startup_failure(exc: BaseException) -> str:
    """Append missing DLL diagnostics when libmpv fails to load."""
    details = str(exc)
    low = details.lower()
    if "mpv" not in low and "libmpv" not in low:
        return details
    try:
        from app.paths import BIN_DIR, diagnose_dll_dependencies

        dll_path = BIN_DIR / "libmpv-2.dll"
        if not dll_path.is_file():
            return f"{details}\n\nMissing file: {dll_path}"
        if dll_path.stat().st_size < 1024 * 1024:
            return f"{details}\n\nlibmpv-2.dll looks incomplete ({dll_path.stat().st_size} bytes)."
        missing = diagnose_dll_dependencies(dll_path)
        if missing:
            return f"{details}\n\nMissing system DLL dependency: {', '.join(missing)}"
    except Exception:
        pass
    return details


def write_startup_crash_log(context: str, exc: BaseException) -> Path:
    """Always write fatal startup/unhandled crash details to error.log even before UI/config load."""
    base = _base_app_dir()
    candidates = [base / "data" / "error.log", base / "error.log"]
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    diag = _describe_startup_failure(exc)
    entry = (
        f"{stamp} [FATAL] {context}: {diag}\n"
        f"Python={sys.version.split()[0]} | OS={platform.platform()} | Frozen={getattr(sys, 'frozen', False)} | Base={base}\n"
        f"{tb}\n"
        + "-" * 72
        + "\n"
    )
    for target in candidates:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as fh:
                fh.write(entry)
            return target
        except Exception:
            continue
    return candidates[0]


def _show_fatal_startup_dialog(log_path: Path, exc: BaseException) -> None:
    msg = (
        f"AccessTube could not start:\n{_describe_startup_failure(exc)}\n\n"
        f"Technical details were written to:\n{log_path}"
    )
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, msg, "AccessTube — Startup Error", 0x10)
            return
        except Exception:
            pass
    sys.stderr.write(msg + "\n")


def main() -> None:
    from app.paths import setup_portable_environment

    # Must run before importing mpv or yt_dlp so libmpv-2.dll and external yt_dlp updates are resolved
    setup_portable_environment()

    import wx  # noqa: E402

    from app.config import ConfigManager, apply_proxy_environment  # noqa: E402
    from app.error_logger import error_logger  # noqa: E402
    from app.i18n import i18n  # noqa: E402
    from app.ui.details_dialogs import ensure_license_accepted  # noqa: E402
    from app.ui.main_frame import MainFrame  # noqa: E402

    config = ConfigManager()
    apply_proxy_environment(config)
    error_logger.apply_config(config)
    error_logger.install_hooks()
    i18n.set_language(str(config.get("language", default="system") or "system"))

    app = wx.App(False)
    if not ensure_license_accepted(config):
        app.Destroy()
        return
    frame = MainFrame(config)
    app.SetTopWindow(frame)
    frame.Show()
    app.MainLoop()
    if getattr(app, "_accesstube_hard_exit", False) and getattr(sys, "frozen", False):
        os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as exc:
        log_path = write_startup_crash_log("Startup crash", exc)
        _show_fatal_startup_dialog(log_path, exc)
        sys.exit(1)
