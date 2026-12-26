from __future__ import annotations

import logging
import re
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

from app.paths import DATA_DIR

ERROR_LOG_FILE = DATA_DIR / "error.log"

_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_HEADER_SECRET = re.compile(
    r"(?i)\b(authorization|cookie|set-cookie)\s*[:=]\s*[^\r\n]+"
)
_RE_AUTH_SCHEME = re.compile(r"(?i)\b(SAPISIDHASH|Bearer)\s+[^\s;,\"']+")
_RE_KV_SECRET = re.compile(
    r"(?i)\b("
    r"SID|HSID|SSID|APISID|SAPISID|SIDCC|"
    r"__Secure-1PSID|__Secure-3PSID|__Secure-1PAPISID|__Secure-3PAPISID|"
    r"__Secure-1PSIDCC|__Secure-3PSIDCC|__Secure-1PSIDTS|__Secure-3PSIDTS|"
    r"LOGIN_INFO|LSID|OSID|ACCOUNT_CHOOSER|"
    r"password|passwd|pwd|client_secret|access_token|refresh_token|id_token|cookie_header|sapisid"
    r")\s*([=:])\s*(?:\"[^\"]*\"|'[^']*'|[^\s;,&\"'\}\]]+)"
)


def sanitize_diagnostic_text(text: str) -> str:
    """Strip emails, cookies, passwords, and auth tokens from diagnostic log text."""
    if not text:
        return ""
    cleaned = _RE_EMAIL.sub("[REDACTED_EMAIL]", str(text))
    cleaned = _RE_HEADER_SECRET.sub(lambda m: f"{m.group(1)}: [REDACTED]", cleaned)
    cleaned = _RE_AUTH_SCHEME.sub(lambda m: f"{m.group(1)} [REDACTED]", cleaned)
    cleaned = _RE_KV_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", cleaned)
    return cleaned


class TechnicalErrorLogger:
    """Optional opt-in logger capturing ONLY technical errors and tracebacks."""

    def __init__(self) -> None:
        self.enabled: bool = False
        self._lock = threading.Lock()
        self._handler: RotatingFileHandler | None = None
        self._logger = logging.getLogger("youtube_client.errors")
        self._logger.setLevel(logging.ERROR)
        self._logger.propagate = False
        self._hooks_installed = False

    def apply_config(self, config) -> None:
        self.enabled = bool(config.get("logging", "error_log_enabled", default=False))

    def _ensure_handler(self) -> None:
        if self._handler is not None:
            return
        ERROR_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            ERROR_LOG_FILE,
            maxBytes=1_048_576,
            backupCount=2,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        self._logger.addHandler(handler)
        self._handler = handler

    def log_error(self, context: str, exc: BaseException | str, force: bool = False) -> None:
        if not self.enabled and not force:
            return
        with self._lock:
            try:
                self._ensure_handler()
                if isinstance(exc, BaseException):
                    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
                    self._logger.error("%s: %s\n%s", context, exc, tb)
                else:
                    self._logger.error("%s: %s", context, str(exc))
            except Exception:
                pass

    def log_auth_issue(
        self,
        event: str,
        detail: str = "",
        exc: BaseException | None = None,
        force: bool = False,
    ) -> None:
        """Log sanitized auth/session diagnostics without emails, logins, or cookie values."""
        if not self.enabled and not force:
            return
        clean_event = sanitize_diagnostic_text(event)
        clean_detail = sanitize_diagnostic_text(detail)
        with self._lock:
            try:
                self._ensure_handler()
                if exc is not None:
                    tb = sanitize_diagnostic_text(
                        "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
                    )
                    clean_exc = sanitize_diagnostic_text(str(exc))
                    msg = f"[AUTH] {clean_event}"
                    if clean_detail:
                        msg += f" ({clean_detail})"
                    msg += f": {type(exc).__name__}: {clean_exc}"
                    if tb:
                        msg += f"\n{tb}"
                    self._logger.error("%s", msg)
                else:
                    msg = f"[AUTH] {clean_event}"
                    if clean_detail:
                        msg += f": {clean_detail}"
                    self._logger.error("%s", msg)
            except Exception:
                pass

    def install_hooks(self) -> None:
        if self._hooks_installed:
            return
        self._hooks_installed = True
        orig_sys_hook = sys.excepthook
        orig_thread_hook = getattr(threading, "excepthook", None)

        def _sys_hook(exc_type, exc_value, exc_tb) -> None:
            if issubclass(exc_type, Exception):
                try:
                    self.log_error("Unhandled exception", exc_value, force=True)
                except Exception:
                    pass
            orig_sys_hook(exc_type, exc_value, exc_tb)

        sys.excepthook = _sys_hook

        if orig_thread_hook is not None:
            def _thread_hook(args) -> None:
                if args.exc_value and isinstance(args.exc_value, Exception):
                    tname = getattr(args.thread, "name", "thread")
                    self.log_error(f"Thread error ({tname})", args.exc_value)
                orig_thread_hook(args)

            threading.excepthook = _thread_hook


error_logger = TechnicalErrorLogger()
