from __future__ import annotations

import copy
import os
import threading
import webbrowser
from pathlib import Path
from typing import Any

import wx

from app.accessibility import SPEECH_CATEGORIES, speaker
from app.app_updater import AppUpdateResult, check_app_updates
from app.config import DEFAULT_GLOBAL_HOTKEYS, DEFAULT_HOTKEYS, ConfigManager, apply_proxy_environment, build_proxy_url, get_system_proxy_url
from app.engine_updater import (
    EngineComponentUpdate,
    check_all_engine_updates,
    get_companion_engines_summary,
    install_engine_update,
)
from app.error_logger import ERROR_LOG_FILE
from app.hotkeys import ACTION_ORDER, GLOBAL_HOTKEY_ORDER, format_shortcut_display
from app.i18n import _, i18n
from app.paths import DATA_DIR, resolve_download_folder
from app.theme import apply_theme, set_active_theme_mode
from app.tts_dubbing import (
    TTS_TRANSLATION_LANGUAGES,
    TtsVoice,
    discover_voices,
    format_voice_label,
    get_sample_text_for_voice,
    group_voices_by_language,
    play_audio_clip_blocking,
    synthesize_cue_to_file,
)
from app.ui.details_dialogs import (
    EQ_PRESET_CODES,
    AppUpdateDialog,
    EqualizerDialog,
    YtmCountriesDialog,
    format_ytm_country_label,
)
from app.ui.hotkey_dialog import HotkeyCaptureDialog
from app.version import APP_VERSION
from app.ytdlp_updater import (
    UpdateCheckResult,
    check_for_updates,
    get_current_ytdlp_info,
    install_update,
)

LANG_CHOICES = [
    ("system", "settings.lang.system"),
    ("az", "settings.lang.az"),
    ("ru", "settings.lang.ru"),
    ("en", "settings.lang.en"),
    ("tr", "settings.lang.tr"),
    ("uk", "settings.lang.uk"),
    ("ar", "settings.lang.ar"),
    ("de", "settings.lang.de"),
    ("fr", "settings.lang.fr"),
    ("es", "settings.lang.es"),
]
THEME_MODES = [
    ("system", "settings.theme.system"),
    ("light", "settings.theme.light"),
    ("dark", "settings.theme.dark"),
]
AUDIO_TRACK_PREFS = [
    ("original", "settings.pb_audio_pref_orig"),
    ("auto", "settings.pb_audio_pref_auto"),
    ("lang", "settings.pb_audio_pref_lang"),
]

AUDIO_FORMATS = ["mp3", "m4a", "opus"]
MP3_BITRATES = ["64", "96", "128", "192", "256", "320"]
VIDEO_FORMATS = ["mp4", "mkv", "webm"]
VIDEO_QUALITIES = ["best", "2160", "1440", "1080", "720", "480", "360"]
PLAYLIST_NUMBERING_MODES = [
    ("none", "settings.dl_num_none"),
    ("dot", "settings.dl_num_dot"),
    ("dash", "settings.dl_num_dash"),
    ("bracket", "settings.dl_num_bracket"),
]
STREAM_HEIGHTS = ["2160", "1440", "1080", "720", "480", "360"]
SPEED_STEPS = ["0.1", "0.25", "0.5"]
HWDEC_MODES = ["auto", "d3d11va", "no"]
REPEAT_MODES = [
    ("off", "settings.pb_repeat_off"),
    ("one", "settings.pb_repeat_one"),
    ("all", "settings.pb_repeat_all"),
]
JS_ENGINES = [
    ("auto", "settings.engine_js_auto"),
    ("quickjs", "settings.engine_js_quickjs"),
    ("deno", "settings.engine_js_deno"),
    ("node", "settings.engine_js_node"),
    ("none", "settings.engine_js_none"),
]
UPDATE_CHANNELS = [
    ("stable", "settings.upd_channel_stable"),
    ("beta", "settings.upd_channel_beta"),
]
SEARCH_LIMIT_CHOICES = [
    (25, "25"),
    (50, "50"),
    (100, "100"),
    (200, "200"),
    (300, "300"),
    (500, "500"),
    (0, "settings.limit_unlimited"),
]


class SettingsDialog(wx.Dialog):
    """Tabbed accessible settings dialog."""

    def __init__(self, parent: wx.Window, config: ConfigManager) -> None:
        super().__init__(
            parent,
            title=_("settings.title"),
            size=(780, 720),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.config = config
        self.language_changed = False
        self._hotkeys_draft: dict[str, dict[str, Any]] = copy.deepcopy(
            self.config.get("hotkeys", default=DEFAULT_HOTKEYS) or DEFAULT_HOTKEYS
        )
        self._global_hotkeys_draft: dict[str, dict[str, Any]] = copy.deepcopy(
            self.config.get("global_hotkeys", default=DEFAULT_GLOBAL_HOTKEYS) or DEFAULT_GLOBAL_HOTKEYS
        )
        self._eq_preset_draft: str = str(self.config.get("playback", "eq_preset", default="flat") or "flat")
        if self._eq_preset_draft not in EQ_PRESET_CODES:
            self._eq_preset_draft = "flat"
        self._eq_bands_draft: list[int] = list(self.config.get("playback", "eq_bands", default=[0] * 10) or [0] * 10)
        self._eq_norm_draft: bool = bool(self.config.get("playback", "normalize_audio", default=False))
        self._last_update_check: UpdateCheckResult | None = None
        self._last_app_update: AppUpdateResult | None = None
        self._last_engine_checks: list[EngineComponentUpdate] = []
        player = getattr(parent, "player", None)
        if player is not None and hasattr(player, "get_audio_devices"):
            self._audio_devices: list[tuple[str, str]] = list(player.get_audio_devices())
        else:
            self._audio_devices = [("auto", _("settings.pb_audio_device_auto"))]

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        self.notebook = wx.Notebook(panel)
        self._build_general_tab()
        self._build_accessibility_tab()
        self._build_downloads_tab()
        self._build_playback_tab()
        self._build_tts_tab()
        self._build_sponsorblock_tab()
        self._build_network_tab()
        self._build_updates_tab()
        self._build_hotkeys_tab()

        root.Add(self.notebook, 1, wx.ALL | wx.EXPAND, 10)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        btn_row.AddStretchSpacer(1)
        ok_btn = wx.Button(panel, wx.ID_OK, label=_("common.save"))
        cancel_btn = wx.Button(panel, wx.ID_CANCEL, label=_("common.cancel"))
        btn_row.Add(ok_btn, 0, wx.RIGHT, 8)
        btn_row.Add(cancel_btn, 0)
        root.Add(btn_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        panel.SetSizer(root)
        apply_theme(self)
        self.CentreOnParent()

        ok_btn.SetDefault()
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_dialog_char_hook)
        ok_btn.Bind(wx.EVT_BUTTON, self._on_save)

    def _on_dialog_char_hook(self, event: wx.KeyEvent) -> None:
        code = event.GetKeyCode()
        mods = event.GetModifiers()
        if code == wx.WXK_ESCAPE and mods == 0:
            if self.IsModal():
                self.EndModal(wx.ID_CANCEL)
            else:
                self.Close()
            return
        if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and mods == 0:
            focused = self.FindFocus()
            if isinstance(focused, wx.Button):
                event.Skip()
                return
            if isinstance(focused, wx.TextCtrl) and focused.HasFlag(wx.TE_MULTILINE):
                event.Skip()
                return
            self._on_save(None)
            return
        event.Skip()

    # ------------------------------------------------------------------
    # Tab 1: General & Language
    # ------------------------------------------------------------------

    def _build_general_tab(self) -> None:
        page = wx.Panel(self.notebook)
        grid = wx.FlexGridSizer(cols=2, vgap=12, hgap=12)
        grid.AddGrowableCol(1, 1)

        grid.Add(wx.StaticText(page, label=_("settings.lang_label")), 0, wx.ALIGN_CENTER_VERTICAL)
        self._lang_choices = i18n.get_language_choices(reload=True)
        lang_labels = [lbl for _code, lbl in self._lang_choices]
        self.lang_choice = wx.Choice(page, choices=lang_labels)
        cur_lang = str(self.config.get("language", default="system") or "system").strip().lower()
        lang_idx = next((i for i, (code, _lbl) in enumerate(self._lang_choices) if code == cur_lang), 0)
        self.lang_choice.SetSelection(lang_idx)
        grid.Add(self.lang_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.theme_label")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.theme_choice = wx.Choice(page, choices=[_(k) for _code, k in THEME_MODES])
        cur_theme = str(self.config.get("theme", default="system") or "system").lower()
        theme_idx = next((i for i, (code, _lbl) in enumerate(THEME_MODES) if code == cur_theme), 0)
        self.theme_choice.SetSelection(theme_idx)
        grid.Add(self.theme_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.search_limit")), 0, wx.ALIGN_CENTER_VERTICAL)
        limit_labels = [_(lbl) if lbl.startswith("settings.") else lbl for _val, lbl in SEARCH_LIMIT_CHOICES]
        self.search_limit_choice = wx.Choice(page, choices=limit_labels)
        cur_limit = self.config.get("search_limit", default=50)
        cur_limit_int = 0 if cur_limit in (0, "0", None) else int(cur_limit)
        limit_idx = next((i for i, (v, _l) in enumerate(SEARCH_LIMIT_CHOICES) if v == cur_limit_int), -1)
        if limit_idx < 0:
            limit_idx = next((i for i, (v, _l) in enumerate(SEARCH_LIMIT_CHOICES) if v > 0 and v >= cur_limit_int), 1)
        self.search_limit_choice.SetSelection(limit_idx)
        grid.Add(self.search_limit_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.comments_limit")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.comments_limit_spin = wx.SpinCtrl(
            page,
            min=5,
            max=200,
            initial=int(self.config.get("comments_limit", default=40) or 40),
        )
        grid.Add(self.comments_limit_spin, 0)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(grid, 0, wx.ALL | wx.EXPAND, 14)

        self.minimize_tray_cb = wx.CheckBox(page, label=_("settings.minimize_to_tray"))
        self.minimize_tray_cb.SetValue(bool(self.config.get("minimize_to_tray", default=False)))
        vbox.Add(self.minimize_tray_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.notif_startup_cb = wx.CheckBox(page, label=_("settings.notif_check_on_start"))
        self.notif_startup_cb.SetValue(bool(self.config.get("notifications", "check_on_start", default=False)))
        vbox.Add(self.notif_startup_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.notif_popup_cb = wx.CheckBox(page, label=_("settings.notif_show_popup"))
        self.notif_popup_cb.SetValue(bool(self.config.get("notifications", "show_popup", default=True)))
        vbox.Add(self.notif_popup_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        self._general_page = page
        self._sync_notif_visibility(layout=False)

        raw_ctry = self.config.get("ytm_countries", default=["AUTO"]) or ["AUTO"]
        self._ytm_countries_draft: list[str] = [str(c).upper() for c in raw_ctry if c] or ["AUTO"]
        ytm_row = wx.BoxSizer(wx.HORIZONTAL)
        self.ytm_countries_lbl = wx.StaticText(page, label="")
        self.ytm_countries_btn = wx.Button(page, label=_("settings.ytm_countries_btn"))
        ytm_row.Add(self.ytm_countries_lbl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        ytm_row.Add(self.ytm_countries_btn, 0)
        vbox.Add(ytm_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)
        self._refresh_ytm_countries_label()

        log_row = wx.BoxSizer(wx.HORIZONTAL)
        self.error_log_cb = wx.CheckBox(page, label=_("settings.error_log_enable"))
        self.error_log_cb.SetValue(bool(self.config.get("logging", "error_log_enabled", default=False)))
        self.error_log_open_btn = wx.Button(page, label=_("settings.error_log_open"))
        log_row.Add(self.error_log_cb, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        log_row.Add(self.error_log_open_btn, 0)
        vbox.Add(log_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 14)

        self.notif_startup_cb.Bind(wx.EVT_CHECKBOX, lambda _e: self._sync_notif_visibility(layout=True))
        self.ytm_countries_btn.Bind(wx.EVT_BUTTON, self._on_pick_ytm_countries)
        self.error_log_cb.Bind(wx.EVT_CHECKBOX, self._on_toggle_error_log)
        self.error_log_open_btn.Bind(wx.EVT_BUTTON, lambda _e: os.startfile(str(DATA_DIR)) if DATA_DIR.exists() else None)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.general"))

    def _refresh_ytm_countries_label(self) -> None:
        names = [format_ytm_country_label(c) for c in self._ytm_countries_draft]
        self.ytm_countries_lbl.SetLabel(_("settings.ytm_countries_summary", countries=", ".join(names)))

    def _on_pick_ytm_countries(self, _e: wx.CommandEvent) -> None:
        with YtmCountriesDialog(self, selected_codes=self._ytm_countries_draft) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self._ytm_countries_draft = list(dlg.selected_codes)
                self._refresh_ytm_countries_label()
                if hasattr(self, "_general_page"):
                    self._general_page.Layout()

    def _sync_notif_visibility(self, layout: bool = True) -> None:
        show = bool(self.notif_startup_cb.GetValue())
        self.notif_popup_cb.Enable(show)
        self.notif_popup_cb.Show(show)
        if layout and hasattr(self, "_general_page"):
            self._general_page.Layout()

    def _sync_proxy_visibility(self, layout: bool = True) -> None:
        show = bool(self.proxy_enable_cb.GetValue())
        self.proxy_panel.Enable(show)
        self.proxy_panel.Show(show)
        if layout and hasattr(self, "_network_page"):
            self._network_page.Layout()

    def _on_test_proxy(self, _event: wx.CommandEvent) -> None:
        use_manual = bool(self.proxy_enable_cb.GetValue())
        use_sys = bool(self.net_sys_proxy_cb.GetValue())
        px_url: str | None = None
        if use_manual:
            draft = {
                "proxy": {
                    "enabled": True,
                    "scheme": self._proxy_schemes[max(0, self.proxy_scheme_choice.GetSelection())],
                    "host": self.proxy_host_txt.GetValue().strip(),
                    "port": self.proxy_port_txt.GetValue().strip(),
                    "username": self.proxy_user_txt.GetValue().strip(),
                    "password": self.proxy_pass_txt.GetValue(),
                }
            }
            px_url = build_proxy_url(draft)
            if not px_url:
                wx.MessageBox(_("settings.proxy_need_host"), _("settings.proxy_box"), wx.OK | wx.ICON_WARNING, self)
                return
        elif use_sys:
            px_url = get_system_proxy_url()
            if not px_url:
                wx.MessageBox(_("settings.proxy_need_config"), _("settings.proxy_box"), wx.OK | wx.ICON_WARNING, self)
                return
        else:
            wx.MessageBox(_("settings.proxy_need_config"), _("settings.proxy_box"), wx.OK | wx.ICON_WARNING, self)
            return
        self.proxy_test_btn.Enable(False)

        def _worker() -> None:
            yt = getattr(self.GetParent(), "yt", None)
            if yt and hasattr(yt, "test_proxy_connection"):
                ok, info = yt.test_proxy_connection(px_url)
            else:
                import requests
                try:
                    r = requests.get("https://www.youtube.com/generate_204", proxies={"http": px_url, "https": px_url}, timeout=10)
                    ok, info = r.status_code in (200, 204), f"HTTP {r.status_code}"
                except Exception as exc:
                    ok, info = False, str(exc)
            wx.CallAfter(self._on_test_proxy_done, ok, info)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_test_proxy_done(self, ok: bool, info: str) -> None:
        if not self:
            return
        self.proxy_test_btn.Enable(True)
        if ok:
            wx.MessageBox(_("settings.proxy_test_ok", info=info), _("settings.proxy_box"), wx.OK | wx.ICON_INFORMATION, self)
        else:
            wx.MessageBox(_("settings.proxy_test_err", error=info), _("settings.proxy_box"), wx.OK | wx.ICON_ERROR, self)

    def _on_toggle_error_log(self, _event: wx.CommandEvent) -> None:
        if self.error_log_cb.GetValue():
            ans = wx.MessageBox(
                _("settings.error_log_warn", path=str(ERROR_LOG_FILE)),
                _("settings.error_log_warn_title"),
                wx.YES_NO | wx.ICON_WARNING,
                self,
            )
            if ans != wx.YES:
                self.error_log_cb.SetValue(False)

    # ------------------------------------------------------------------
    # Tab 2: Accessibility
    # ------------------------------------------------------------------

    def _build_accessibility_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.speech_cb = wx.CheckBox(page, label=_("settings.speech_announce"))
        master_on = bool(self.config.get("speech_announcements", default=True))
        self.speech_cb.SetValue(master_on)
        vbox.Add(self.speech_cb, 0, wx.ALL, 14)

        self.speech_cat_panel = wx.Panel(page)
        cat_vbox = wx.BoxSizer(wx.VERTICAL)
        speech_box = wx.StaticBox(self.speech_cat_panel, label=_("settings.speech_box"))
        speech_sizer = wx.StaticBoxSizer(speech_box, wx.VERTICAL)

        cat_cfg = self.config.get("speech_categories", default={}) or {}
        self.speech_cat_cbs: dict[str, wx.CheckBox] = {}
        for cat in SPEECH_CATEGORIES:
            cb = wx.CheckBox(self.speech_cat_panel, label=_(f"settings.speech_cat.{cat}"))
            cb.SetValue(bool(cat_cfg.get(cat, True)))
            self.speech_cat_cbs[cat] = cb
            speech_sizer.Add(cb, 0, wx.ALL, 6)

        cat_vbox.Add(speech_sizer, 0, wx.EXPAND)
        self.speech_cat_panel.SetSizer(cat_vbox)
        vbox.Add(self.speech_cat_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 14)

        def _sync_accessibility_visibility(_evt=None) -> None:
            on = self.speech_cb.GetValue()
            self.speech_cat_panel.Enable(on)
            self.speech_cat_panel.Show(on)
            page.Layout()

        _sync_accessibility_visibility()
        self.speech_cb.Bind(wx.EVT_CHECKBOX, _sync_accessibility_visibility)

        lc_box = wx.StaticBox(page, label=_("settings.live_chat_box"))
        lc_sizer = wx.StaticBoxSizer(lc_box, wx.VERTICAL)
        lc_cfg = self.config.get("live_chat", default={}) or {}
        self.lc_speak_cb = wx.CheckBox(page, label=_("settings.live_chat_speak"))
        self.lc_speak_cb.SetValue(bool(lc_cfg.get("speak_new", False)))
        lc_sizer.Add(self.lc_speak_cb, 0, wx.ALL, 6)
        vbox.Add(lc_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 14)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.accessibility"))

    # ------------------------------------------------------------------
    # Tab 2: Downloads
    # ------------------------------------------------------------------

    def _build_downloads_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)

        folder_row = wx.BoxSizer(wx.HORIZONTAL)
        folder_row.Add(wx.StaticText(page, label=_("settings.dl_folder")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        resolved_dl = str(resolve_download_folder(str(self.config.get("download", "folder", default="downloads") or "downloads")))
        self.dl_folder_txt = wx.TextCtrl(page, value=resolved_dl)
        browse_btn = wx.Button(page, label=_("settings.dl_browse"))
        folder_row.Add(self.dl_folder_txt, 1, wx.RIGHT, 8)
        folder_row.Add(browse_btn, 0)
        vbox.Add(folder_row, 0, wx.ALL | wx.EXPAND, 14)

        grid = wx.FlexGridSizer(cols=2, vgap=12, hgap=12)
        grid.AddGrowableCol(1, 1)

        grid.Add(wx.StaticText(page, label=_("settings.dl_audio_fmt")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.audio_fmt_choice = wx.Choice(page, choices=[f.upper() for f in AUDIO_FORMATS])
        cur_af = str(self.config.get("download", "audio_format", default="mp3") or "mp3").lower()
        self.audio_fmt_choice.SetSelection(AUDIO_FORMATS.index(cur_af) if cur_af in AUDIO_FORMATS else 0)
        grid.Add(self.audio_fmt_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.dl_mp3_bitrate")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.bitrate_choice = wx.Choice(page, choices=MP3_BITRATES)
        cur_br = str(self.config.get("download", "mp3_bitrate", default="192") or "192")
        self.bitrate_choice.SetSelection(MP3_BITRATES.index(cur_br) if cur_br in MP3_BITRATES else 3)
        grid.Add(self.bitrate_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.dl_video_fmt")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.video_fmt_choice = wx.Choice(page, choices=[f.upper() for f in VIDEO_FORMATS])
        cur_vf = str(self.config.get("download", "video_format", default="mp4") or "mp4").lower()
        self.video_fmt_choice.SetSelection(VIDEO_FORMATS.index(cur_vf) if cur_vf in VIDEO_FORMATS else 0)
        grid.Add(self.video_fmt_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.dl_video_quality")), 0, wx.ALIGN_CENTER_VERTICAL)
        vq_labels = [_("settings.dl_quality_best") if q == "best" else f"{q}p" for q in VIDEO_QUALITIES]
        self.video_quality_choice = wx.Choice(page, choices=vq_labels)
        cur_vq = str(self.config.get("download", "video_quality", default="1080") or "1080").lower()
        self.video_quality_choice.SetSelection(VIDEO_QUALITIES.index(cur_vq) if cur_vq in VIDEO_QUALITIES else 3)
        grid.Add(self.video_quality_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.dl_pl_numbering")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.pl_numbering_choice = wx.Choice(page, choices=[_(k) for _c, k in PLAYLIST_NUMBERING_MODES])
        cur_num = str(self.config.get("download", "playlist_numbering", default="none") or "none").lower()
        num_idx = next((i for i, (code, _lbl) in enumerate(PLAYLIST_NUMBERING_MODES) if code == cur_num), 0)
        self.pl_numbering_choice.SetSelection(num_idx)
        grid.Add(self.pl_numbering_choice, 0, wx.EXPAND)

        vbox.Add(grid, 0, wx.LEFT | wx.RIGHT | wx.EXPAND, 14)

        self.dl_subtitles_cb = wx.CheckBox(page, label=_("settings.dl_subtitles"))
        self.dl_subtitles_cb.SetValue(bool(self.config.get("download", "download_subtitles", default=False)))
        vbox.Add(self.dl_subtitles_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 14)

        self.dl_embed_meta_cb = wx.CheckBox(page, label=_("settings.dl_embed_meta"))
        self.dl_embed_meta_cb.SetValue(bool(self.config.get("download", "embed_metadata_thumbnail", default=False)))
        vbox.Add(self.dl_embed_meta_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 8)

        self.dl_skip_downloaded_cb = wx.CheckBox(page, label=_("settings.dl_skip_downloaded"))
        self.dl_skip_downloaded_cb.SetValue(bool(self.config.get("download", "skip_downloaded", default=True)))
        vbox.Add(self.dl_skip_downloaded_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 8)

        sub_row = wx.BoxSizer(wx.HORIZONTAL)
        sub_row.Add(wx.StaticText(page, label=_("settings.dl_sub_langs")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.dl_sub_langs_txt = wx.TextCtrl(
            page,
            value=str(self.config.get("download", "subtitle_langs", default="ru,en,tr,az") or "ru,en,tr,az"),
        )
        sub_row.Add(self.dl_sub_langs_txt, 1)
        vbox.Add(sub_row, 0, wx.ALL | wx.EXPAND, 14)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.downloads"))

        browse_btn.Bind(wx.EVT_BUTTON, self._on_browse_dl_folder)

    def _on_browse_dl_folder(self, _event: wx.CommandEvent) -> None:
        with wx.DirDialog(self, message=_("settings.dl_folder"), defaultPath=self.dl_folder_txt.GetValue()) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.dl_folder_txt.SetValue(dlg.GetPath())

    # ------------------------------------------------------------------
    # Tab 3: Playback & Engine
    # ------------------------------------------------------------------

    def _build_playback_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.pb_audio_only_cb = wx.CheckBox(page, label=_("settings.pb_audio_only"))
        self.pb_audio_only_cb.SetValue(bool(self.config.get("playback", "audio_only_default", default=True)))
        vbox.Add(self.pb_audio_only_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 12)

        self.pb_show_video_cb = wx.CheckBox(page, label=_("settings.pb_show_video"))
        self.pb_show_video_cb.SetValue(bool(self.config.get("playback", "show_video_panel", default=False)))
        vbox.Add(self.pb_show_video_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 8)

        grid = wx.FlexGridSizer(cols=2, vgap=8, hgap=12)
        grid.AddGrowableCol(1, 1)

        boost_on = bool(self.config.get("playback", "volume_boost", default=False))
        max_vol = 120 if boost_on else 100
        init_vol = max(0, min(max_vol, int(self.config.get("playback", "volume", default=80) or 80)))
        grid.Add(wx.StaticText(page, label=_("settings.pb_volume")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.pb_vol_spin = wx.SpinCtrl(page, min=0, max=max_vol, initial=init_vol)
        grid.Add(self.pb_vol_spin, 0)

        grid.Add(wx.StaticText(page, label=_("settings.pb_seek_step")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.pb_seek_spin = wx.SpinCtrl(page, min=1, max=300, initial=int(self.config.get("playback", "seek_step", default=10) or 10))
        grid.Add(self.pb_seek_spin, 0)

        grid.Add(wx.StaticText(page, label=_("settings.pb_seek_step_big")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.pb_seek_big_spin = wx.SpinCtrl(page, min=5, max=600, initial=int(self.config.get("playback", "seek_step_big", default=60) or 60))
        grid.Add(self.pb_seek_big_spin, 0)

        grid.Add(wx.StaticText(page, label=_("settings.pb_speed_step")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.speed_step_choice = wx.Choice(page, choices=SPEED_STEPS)
        cur_ss = str(self.config.get("playback", "speed_step", default=0.25))
        self.speed_step_choice.SetSelection(SPEED_STEPS.index(cur_ss) if cur_ss in SPEED_STEPS else 1)
        grid.Add(self.speed_step_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.pb_max_stream_height")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.stream_height_choice = wx.Choice(page, choices=[f"{h}p" for h in STREAM_HEIGHTS])
        cur_sh = str(self.config.get("playback", "max_video_height", default=1080))
        self.stream_height_choice.SetSelection(STREAM_HEIGHTS.index(cur_sh) if cur_sh in STREAM_HEIGHTS else 2)
        grid.Add(self.stream_height_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.pb_hwdec")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.hwdec_choice = wx.Choice(page, choices=HWDEC_MODES)
        cur_hw = str(self.config.get("playback", "hwdec", default="auto") or "auto")
        self.hwdec_choice.SetSelection(HWDEC_MODES.index(cur_hw) if cur_hw in HWDEC_MODES else 0)
        grid.Add(self.hwdec_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.pb_repeat")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.repeat_choice = wx.Choice(page, choices=[_(k) for _c, k in REPEAT_MODES])
        cur_rep = str(self.config.get("playback", "repeat_mode", default="off") or "off")
        rep_idx = next((i for i, (code, _lbl) in enumerate(REPEAT_MODES) if code == cur_rep), 0)
        self.repeat_choice.SetSelection(rep_idx)
        grid.Add(self.repeat_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.pb_audio_pref")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.audio_pref_choice = wx.Choice(page, choices=[_(k) for _c, k in AUDIO_TRACK_PREFS])
        cur_ap = str(self.config.get("playback", "audio_track_pref", default="original") or "original")
        ap_idx = next((i for i, (code, _lbl) in enumerate(AUDIO_TRACK_PREFS) if code == cur_ap), 0)
        self.audio_pref_choice.SetSelection(ap_idx)
        grid.Add(self.audio_pref_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.pb_audio_device")), 0, wx.ALIGN_CENTER_VERTICAL)
        cur_dev = str(self.config.get("playback", "audio_device", default="auto") or "auto")
        if all(code != cur_dev for code, _lbl in self._audio_devices):
            self._audio_devices.append((cur_dev, cur_dev))
        dev_labels = [
            (_("settings.pb_audio_device_auto") if code == "auto" else lbl)
            for code, lbl in self._audio_devices
        ]
        self.audio_device_choice = wx.Choice(page, choices=dev_labels)
        dev_idx = next((i for i, (code, _lbl) in enumerate(self._audio_devices) if code == cur_dev), 0)
        self.audio_device_choice.SetSelection(dev_idx)
        grid.Add(self.audio_device_choice, 0, wx.EXPAND)

        grid.Add(wx.StaticText(page, label=_("settings.engine_js_label")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.js_engine_choice = wx.Choice(page, choices=[_(k) for _code, k in JS_ENGINES])
        cur_js = str(self.config.get("engine", "js_runtime", default="auto") or "auto")
        js_idx = next((i for i, (code, _lbl) in enumerate(JS_ENGINES) if code == cur_js), 0)
        self.js_engine_choice.SetSelection(js_idx)
        grid.Add(self.js_engine_choice, 0, wx.EXPAND)

        vbox.Add(grid, 0, wx.ALL | wx.EXPAND, 12)

        self.pb_vol_boost_cb = wx.CheckBox(page, label=_("settings.pb_vol_boost"))
        self.pb_vol_boost_cb.SetValue(boost_on)
        vbox.Add(self.pb_vol_boost_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.pb_vol_boost_cb.Bind(wx.EVT_CHECKBOX, self._on_toggle_vol_boost)

        self.pb_shuffle_cb = wx.CheckBox(page, label=_("settings.pb_shuffle"))
        self.pb_shuffle_cb.SetValue(bool(self.config.get("playback", "shuffle", default=False)))
        vbox.Add(self.pb_shuffle_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.pb_remember_pos_cb = wx.CheckBox(page, label=_("settings.pb_remember_pos"))
        self.pb_remember_pos_cb.SetValue(bool(self.config.get("playback", "remember_position", default=False)))
        vbox.Add(self.pb_remember_pos_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.pb_remember_speed_cb = wx.CheckBox(page, label=_("settings.pb_remember_speed"))
        self.pb_remember_speed_cb.SetValue(bool(self.config.get("playback", "remember_speed", default=False)))
        vbox.Add(self.pb_remember_speed_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.pb_remember_track_cb = wx.CheckBox(page, label=_("settings.pb_remember_track"))
        self.pb_remember_track_cb.SetValue(bool(self.config.get("playback", "remember_audio_track", default=False)))
        vbox.Add(self.pb_remember_track_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.pb_sync_history_cb = wx.CheckBox(page, label=_("settings.pb_sync_history"))
        self.pb_sync_history_cb.SetValue(bool(self.config.get("playback", "sync_watch_history", default=False)))
        vbox.Add(self.pb_sync_history_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.pb_ytm_autoplay_cb = wx.CheckBox(page, label=_("settings.pb_ytm_autoplay_radio"))
        self.pb_ytm_autoplay_cb.SetValue(bool(self.config.get("playback", "ytm_autoplay_radio", default=True)))
        vbox.Add(self.pb_ytm_autoplay_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.audio_lang_panel = wx.Panel(page)
        al_row = wx.BoxSizer(wx.HORIZONTAL)
        al_row.Add(wx.StaticText(self.audio_lang_panel, label=_("settings.pb_audio_lang")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.audio_lang_txt = wx.TextCtrl(
            self.audio_lang_panel,
            value=str(self.config.get("playback", "audio_track_lang", default="") or ""),
        )
        al_row.Add(self.audio_lang_txt, 1)
        self.audio_lang_panel.SetSizer(al_row)
        vbox.Add(self.audio_lang_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 8)
        self._playback_page = page
        self._sync_audio_lang_visibility(layout=False)
        self.audio_pref_choice.Bind(wx.EVT_CHOICE, lambda _e: self._sync_audio_lang_visibility(layout=True))

        eq_row = wx.BoxSizer(wx.HORIZONTAL)
        eq_row.Add(wx.StaticText(page, label=_("eq.preset_label")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.eq_preset_choice = wx.Choice(page, choices=[_(f"eq.preset.{c}") for c in EQ_PRESET_CODES])
        self.eq_preset_choice.SetSelection(EQ_PRESET_CODES.index(self._eq_preset_draft))
        self.eq_customize_btn = wx.Button(page, label=_("settings.eq_configure_btn"))
        eq_row.Add(self.eq_preset_choice, 1)
        eq_row.Add(self.eq_customize_btn, 0, wx.LEFT, 8)
        vbox.Add(eq_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 8)
        self._sync_eq_btn_visibility(layout=False)

        self.pb_norm_audio_cb = wx.CheckBox(page, label=_("eq.normalize"))
        self.pb_norm_audio_cb.SetValue(self._eq_norm_draft)
        vbox.Add(self.pb_norm_audio_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.eq_preset_choice.Bind(wx.EVT_CHOICE, self._on_eq_preset_choice)
        self.eq_customize_btn.Bind(wx.EVT_BUTTON, lambda _e: self._open_eq_dialog())
        self.pb_norm_audio_cb.Bind(wx.EVT_CHECKBOX, self._on_eq_norm_cb)

        path_row = wx.BoxSizer(wx.HORIZONTAL)
        path_row.Add(wx.StaticText(page, label=_("settings.engine_js_path")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.js_path_txt = wx.TextCtrl(page, value=str(self.config.get("engine", "js_runtime_path", default="") or ""))
        js_browse_btn = wx.Button(page, label=_("settings.dl_browse"))
        path_row.Add(self.js_path_txt, 1, wx.RIGHT, 8)
        path_row.Add(js_browse_btn, 0)
        vbox.Add(path_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.playback"))
        js_browse_btn.Bind(wx.EVT_BUTTON, self._on_browse_js)

    def _sync_audio_lang_visibility(self, layout: bool = True) -> None:
        idx = self.audio_pref_choice.GetSelection()
        code = AUDIO_TRACK_PREFS[idx][0] if 0 <= idx < len(AUDIO_TRACK_PREFS) else "original"
        show = code == "lang"
        self.audio_lang_panel.Enable(show)
        self.audio_lang_panel.Show(show)
        if layout and hasattr(self, "_playback_page"):
            self._playback_page.Layout()

    def _sync_eq_btn_visibility(self, layout: bool = True) -> None:
        show = self._eq_preset_draft == "custom"
        self.eq_customize_btn.Enable(show)
        self.eq_customize_btn.Show(show)
        if layout and hasattr(self, "_playback_page"):
            self._playback_page.Layout()

    def _on_eq_preset_choice(self, _event: wx.CommandEvent) -> None:
        idx = self.eq_preset_choice.GetSelection()
        if not (0 <= idx < len(EQ_PRESET_CODES)):
            return
        code = EQ_PRESET_CODES[idx]
        self._eq_preset_draft = code
        self._sync_eq_btn_visibility(layout=True)
        if code == "custom":
            self._open_eq_dialog()

    def _on_eq_norm_cb(self, _event: wx.CommandEvent) -> None:
        self._eq_norm_draft = bool(self.pb_norm_audio_cb.GetValue())

    def _open_eq_dialog(self) -> None:
        player = getattr(self.GetParent(), "player", None)
        with EqualizerDialog(
            self,
            preset=self._eq_preset_draft,
            bands=self._eq_bands_draft,
            normalize=self._eq_norm_draft,
            player=player,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self._eq_preset_draft = dlg.preset
                self._eq_bands_draft = list(dlg.bands)
                self._eq_norm_draft = bool(dlg.normalize)
                self.eq_preset_choice.SetSelection(EQ_PRESET_CODES.index(self._eq_preset_draft))
                self.pb_norm_audio_cb.SetValue(self._eq_norm_draft)
        self._sync_eq_btn_visibility(layout=True)

    def _on_toggle_vol_boost(self, _event: wx.CommandEvent) -> None:
        boost = self.pb_vol_boost_cb.GetValue()
        cur = self.pb_vol_spin.GetValue()
        if boost:
            self.pb_vol_spin.SetRange(0, 120)
            self.pb_vol_spin.SetValue(min(120, cur + 15 if cur >= 85 else cur + 10))
        else:
            clamped = min(100, cur)
            self.pb_vol_spin.SetRange(0, 100)
            self.pb_vol_spin.SetValue(clamped)

    def _on_browse_js(self, _event: wx.CommandEvent) -> None:
        with wx.FileDialog(self, message=_("settings.engine_js_path"), wildcard="Executable (*.exe)|*.exe|All (*.*)|*.*") as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.js_path_txt.SetValue(dlg.GetPath())

    # ------------------------------------------------------------------
    # Tab 4: App (Release) & yt-dlp Updates (Release / Beta)
    # ------------------------------------------------------------------

    def _build_updates_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # Box 1: App Updates (Release channel only, no GitHub URL shown)
        app_box = wx.StaticBox(page, label=_("settings.app_upd_box"))
        app_sizer = wx.StaticBoxSizer(app_box, wx.VERTICAL)
        app_sizer.Add(wx.StaticText(page, label=_("settings.app_upd_current", version=APP_VERSION)), 0, wx.ALL, 6)

        self.app_upd_startup_cb = wx.CheckBox(page, label=_("settings.app_upd_on_start"))
        self.app_upd_startup_cb.SetValue(bool(self.config.get("engine", "check_app_updates_on_start", default=True)))
        app_sizer.Add(self.app_upd_startup_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        app_btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.app_check_btn = wx.Button(page, label=_("settings.app_upd_check_btn"))
        self.app_open_btn = wx.Button(page, label=_("settings.app_upd_open_btn"))
        self.app_open_btn.Enable(False)
        app_btn_row.Add(self.app_check_btn, 0, wx.RIGHT, 8)
        app_btn_row.Add(self.app_open_btn, 0)
        app_sizer.Add(app_btn_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.app_upd_status_lbl = wx.StaticText(page, label="")
        app_sizer.Add(self.app_upd_status_lbl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 6)
        vbox.Add(app_sizer, 0, wx.ALL | wx.EXPAND, 10)

        # Box 2: yt-dlp Engine Updates ONLY
        yt_box = wx.StaticBox(page, label=_("settings.yt_upd_box"))
        yt_sizer = wx.StaticBoxSizer(yt_box, wx.VERTICAL)

        ver, src = get_current_ytdlp_info()
        self.upd_ver_lbl = wx.StaticText(page, label=_("settings.upd_current", version=ver))
        self.upd_src_lbl = wx.StaticText(page, label=_("settings.upd_source", source=src))
        yt_sizer.Add(self.upd_ver_lbl, 0, wx.LEFT | wx.TOP | wx.RIGHT, 6)
        yt_sizer.Add(self.upd_src_lbl, 0, wx.LEFT | wx.TOP | wx.RIGHT, 4)

        ch_row = wx.BoxSizer(wx.HORIZONTAL)
        ch_row.Add(wx.StaticText(page, label=_("settings.upd_channel")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.upd_channel_choice = wx.Choice(page, choices=[_(k) for _code, k in UPDATE_CHANNELS])
        cur_ch = str(self.config.get("engine", "ytdlp_channel", default="stable") or "stable")
        ch_idx = next((i for i, (code, _lbl) in enumerate(UPDATE_CHANNELS) if code == cur_ch), 0)
        self.upd_channel_choice.SetSelection(ch_idx)
        ch_row.Add(self.upd_channel_choice, 0)
        yt_sizer.Add(ch_row, 0, wx.ALL, 6)

        self.upd_startup_cb = wx.CheckBox(page, label=_("settings.upd_on_start"))
        self.upd_startup_cb.SetValue(bool(self.config.get("engine", "check_updates_on_start", default=False)))
        yt_sizer.Add(self.upd_startup_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)

        self.upd_auto_install_cb = wx.CheckBox(page, label=_("settings.upd_auto_install"))
        self.upd_auto_install_cb.SetValue(bool(self.config.get("engine", "auto_update_ytdlp_on_start", default=False)))
        yt_sizer.Add(self.upd_auto_install_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.upd_check_btn = wx.Button(page, label=_("settings.upd_check_btn"))
        self.upd_install_btn = wx.Button(page, label=_("settings.upd_install_btn"))
        self.upd_install_btn.Enable(False)
        btn_row.Add(self.upd_check_btn, 0, wx.RIGHT, 8)
        btn_row.Add(self.upd_install_btn, 0)
        yt_sizer.Add(btn_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.upd_status_lbl = wx.StaticText(page, label="")
        yt_sizer.Add(self.upd_status_lbl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 6)
        vbox.Add(yt_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        # Box 3: Other Companion Engines (yt-dlp-ejs, QuickJS, FFmpeg, libmpv)
        eng_box = wx.StaticBox(page, label=_("settings.engines_box"))
        eng_sizer = wx.StaticBoxSizer(eng_box, wx.VERTICAL)
        self.engines_ver_lbl = wx.StaticText(page, label=get_companion_engines_summary())
        eng_sizer.Add(self.engines_ver_lbl, 0, wx.ALL, 6)

        self.engines_check_cb = wx.CheckBox(page, label=_("settings.engines_check_on_start"))
        self.engines_check_cb.SetValue(bool(self.config.get("engine", "check_engines_on_start", default=True)))
        eng_sizer.Add(self.engines_check_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)

        self.engines_auto_cb = wx.CheckBox(page, label=_("settings.engines_auto_install"))
        self.engines_auto_cb.SetValue(bool(self.config.get("engine", "auto_update_engines_on_start", default=False)))
        eng_sizer.Add(self.engines_auto_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        eng_btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.engines_check_btn = wx.Button(page, label=_("settings.engines_check_btn"))
        eng_btn_row.Add(self.engines_check_btn, 0)
        eng_sizer.Add(eng_btn_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.engines_status_lbl = wx.StaticText(page, label="")
        eng_sizer.Add(self.engines_status_lbl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 6)
        vbox.Add(eng_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)
        self._updates_page = page

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.updates"))

        self.app_check_btn.Bind(wx.EVT_BUTTON, self._on_check_app_updates)
        self.app_open_btn.Bind(wx.EVT_BUTTON, self._on_open_app_release)
        self.upd_check_btn.Bind(wx.EVT_BUTTON, self._on_check_updates)
        self.upd_install_btn.Bind(wx.EVT_BUTTON, self._on_install_update)
        self.engines_check_btn.Bind(wx.EVT_BUTTON, self._on_check_all_engines)

    def _on_check_app_updates(self, _event: wx.CommandEvent) -> None:
        self.app_check_btn.Enable(False)
        self.app_open_btn.Enable(False)
        self.app_upd_status_lbl.SetLabel(_("settings.upd_checking"))
        self._updates_page.Layout()
        speaker.say(_("settings.upd_checking"))

        def _worker() -> None:
            try:
                res = check_app_updates(channel="stable")
                wx.CallAfter(self._on_app_check_done, res, None)
            except Exception as exc:
                wx.CallAfter(self._on_app_check_done, None, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_app_check_done(self, res: AppUpdateResult | None, err: str | None) -> None:
        if not self:
            return
        self.app_check_btn.Enable(True)
        if err or res is None:
            msg = _("settings.upd_failed", error=err or "Unknown")
            self.app_upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
            wx.MessageBox(msg, _("settings.app_upd_box"), wx.OK | wx.ICON_ERROR, self)
            return

        self._last_app_update = res
        if res.update_available:
            header = _("settings.app_upd_available", latest=res.latest_version, current=res.current_version)
            self.app_open_btn.Enable(True)
        else:
            header = _("settings.upd_up_to_date", version=res.current_version)
            self.app_open_btn.Enable(bool(res.release_url))
        self.app_upd_status_lbl.SetLabel(header)
        self._updates_page.Layout()
        speaker.say(header)
        if res.update_available:
            with AppUpdateDialog(self, res) as dlg:
                dlg.ShowModal()
        else:
            wx.MessageBox(header, _("settings.app_upd_box"), wx.OK | wx.ICON_INFORMATION, self)

    def _on_open_app_release(self, _event: wx.CommandEvent) -> None:
        if not self._last_app_update:
            return
        target = self._last_app_update.download_url or self._last_app_update.release_url
        if target:
            webbrowser.open(target)

    def _selected_channel(self) -> str:
        idx = self.upd_channel_choice.GetSelection()
        if 0 <= idx < len(UPDATE_CHANNELS):
            return UPDATE_CHANNELS[idx][0]
        return "stable"

    def _on_check_updates(self, _event: wx.CommandEvent) -> None:
        ch = self._selected_channel()
        self.upd_check_btn.Enable(False)
        self.upd_install_btn.Enable(False)
        self.upd_status_lbl.SetLabel(_("settings.upd_checking"))
        self._updates_page.Layout()
        speaker.say(_("settings.upd_checking"))

        def _worker() -> None:
            try:
                res = check_for_updates(channel=ch)
                wx.CallAfter(self._on_check_done, res, None)
            except Exception as exc:
                wx.CallAfter(self._on_check_done, None, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_check_done(self, res: UpdateCheckResult | None, err: str | None) -> None:
        if not self:
            return
        self.upd_check_btn.Enable(True)
        if err or res is None:
            msg = _("settings.upd_failed", error=err or "Unknown")
            self.upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
            wx.MessageBox(msg, _("settings.yt_upd_box"), wx.OK | wx.ICON_ERROR, self)
            return

        self._last_update_check = res
        if res.update_available or res.channel == "beta":
            if res.update_available:
                msg = _("settings.upd_available", latest=res.latest_version, current=res.current_version)
            else:
                msg = _("settings.upd_up_to_date", version=res.current_version)
            self.upd_install_btn.Enable(True)
            self.upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
            if res.update_available:
                confirm = wx.MessageBox(
                    _("settings.upd_confirm_install", latest=res.latest_version, current=res.current_version),
                    _("settings.yt_upd_box"),
                    wx.YES_NO | wx.ICON_QUESTION,
                    self,
                )
                if confirm == wx.YES:
                    self._on_install_update(wx.CommandEvent())
        else:
            msg = _("settings.upd_up_to_date", version=res.current_version)
            self.upd_install_btn.Enable(False)
            self.upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
            wx.MessageBox(msg, _("settings.yt_upd_box"), wx.OK | wx.ICON_INFORMATION, self)

    def _on_install_update(self, _event: wx.CommandEvent) -> None:
        if not self._last_update_check:
            return
        res = self._last_update_check
        self.upd_check_btn.Enable(False)
        self.upd_install_btn.Enable(False)
        msg = _("settings.upd_downloading", version=res.latest_version)
        self.upd_status_lbl.SetLabel(msg)
        self._updates_page.Layout()
        speaker.say(msg)

        def _worker() -> None:
            try:
                install_update(res.download_url)
                wx.CallAfter(self._on_install_done, res.latest_version, None)
            except Exception as exc:
                wx.CallAfter(self._on_install_done, res.latest_version, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_install_done(self, version: str, err: str | None) -> None:
        if not self:
            return
        self.upd_check_btn.Enable(True)
        if err:
            msg = _("settings.upd_failed", error=err)
            self.upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
        else:
            ver, src = get_current_ytdlp_info()
            self.upd_ver_lbl.SetLabel(_("settings.upd_current", version=ver))
            self.upd_src_lbl.SetLabel(_("settings.upd_source", source=src))
            msg = _("settings.upd_installed", version=ver)
            self.upd_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg)
            wx.MessageBox(msg, _("settings.tab.updates"), wx.OK | wx.ICON_INFORMATION, self)

    def _on_check_all_engines(self, _event: wx.CommandEvent) -> None:
        self.engines_check_btn.Enable(False)
        self.engines_status_lbl.SetLabel(_("settings.upd_checking"))
        self._updates_page.Layout()
        speaker.say(_("settings.upd_checking"), category="actions")

        def _worker() -> None:
            try:
                items = check_all_engine_updates(include_ytdlp=False)
                wx.CallAfter(self._on_all_engines_checked, items, None)
            except Exception as exc:
                wx.CallAfter(self._on_all_engines_checked, [], str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_all_engines_checked(self, items: list[EngineComponentUpdate], err: str | None) -> None:
        if not self:
            return
        self.engines_check_btn.Enable(True)
        if err:
            msg = _("settings.upd_failed", error=err)
            self.engines_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            return
        self._last_engine_checks = items
        updates = [x for x in items if x.update_available]
        if not updates:
            summary = "\n".join(f"{x.name}: {x.current_version}" for x in items)
            msg = _("settings.engines_all_ok")
            self.engines_ver_lbl.SetLabel(get_companion_engines_summary())
            self.engines_status_lbl.SetLabel(msg)
            self._updates_page.Layout()
            speaker.say(msg, category="actions")
            wx.MessageBox(f"{msg}\n\n{summary}", _("settings.engines_box"), wx.OK | wx.ICON_INFORMATION, self)
            return

        upd_list = "\n".join(f"- {x.name}: {x.current_version} -> {x.latest_version}" for x in updates)
        confirm = wx.MessageBox(
            _("settings.engines_confirm_install", list=upd_list),
            _("settings.engines_box"),
            wx.YES_NO | wx.ICON_QUESTION,
            self,
        )
        if confirm != wx.YES:
            return

        self.engines_check_btn.Enable(False)
        msg = _("settings.engines_updating", count=len(updates))
        self.engines_status_lbl.SetLabel(msg)
        self._updates_page.Layout()
        speaker.say(msg, category="actions")

        def _install_worker() -> None:
            installed: list[str] = []
            need_restart = False
            errs: list[str] = []
            for upd in updates:
                try:
                    if install_engine_update(upd):
                        need_restart = True
                    installed.append(f"{upd.name} {upd.latest_version}")
                except Exception as exc:
                    errs.append(f"{upd.name}: {exc}")
            wx.CallAfter(self._on_all_engines_installed, installed, need_restart, errs)

        threading.Thread(target=_install_worker, daemon=True).start()

    def _on_all_engines_installed(self, installed: list[str], need_restart: bool, errs: list[str]) -> None:
        if not self:
            return
        self.engines_check_btn.Enable(True)
        self.engines_ver_lbl.SetLabel(get_companion_engines_summary())
        if installed:
            msg = _("settings.engines_updated", items=", ".join(installed))
            if errs:
                err_txt = "\n".join(errs)
                msg += f"\n\n{_('settings.engines_install_errors', errors=err_txt)}"
        else:
            msg = _("settings.upd_failed", error="; ".join(errs) or "Unknown")
        self.engines_status_lbl.SetLabel(msg.splitlines()[0])
        self._updates_page.Layout()
        speaker.say(msg.splitlines()[0], category="actions")
        if installed and need_restart:
            ans = wx.MessageBox(
                _("settings.engines_restart_prompt", message=msg),
                _("settings.engines_box"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            if ans == wx.YES:
                parent = self.GetParent()
                if self.IsModal():
                    self.EndModal(wx.ID_OK)
                if parent is not None and hasattr(parent, "_relaunch_app"):
                    wx.CallAfter(parent._relaunch_app)
                return
        else:
            wx.MessageBox(msg, _("settings.engines_box"), wx.OK | (wx.ICON_WARNING if errs and not installed else wx.ICON_INFORMATION), self)

    # ------------------------------------------------------------------
    # Tab: Synchronized Subtitle Voiceover (TTS)
    # ------------------------------------------------------------------

    def _build_tts_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)
        tts_cfg = dict(self.config.get("tts_dub", default={}) or {})

        self.tts_auto_enable_cb = wx.CheckBox(page, label=_("settings.tts_auto_enable"))
        self.tts_auto_enable_cb.SetValue(bool(tts_cfg.get("auto_enable", False)))
        vbox.Add(self.tts_auto_enable_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 12)

        self.tts_show_status_cb = wx.CheckBox(page, label=_("settings.tts_show_status"))
        self.tts_show_status_cb.SetValue(bool(tts_cfg.get("show_status_window", False)))
        vbox.Add(self.tts_show_status_cb, 0, wx.LEFT | wx.TOP | wx.RIGHT, 8)

        grid = wx.FlexGridSizer(cols=2, vgap=10, hgap=12)
        grid.AddGrowableCol(1, 1)

        # 1. Target translation language: strictly az -> tr -> ru first, then all languages
        grid.Add(wx.StaticText(page, label=_("settings.tts_target_lang")), 0, wx.ALIGN_CENTER_VERTICAL)
        lang_labels = [f"{name} ({code})" for code, name in TTS_TRANSLATION_LANGUAGES]
        self.tts_lang_choice = wx.Choice(page, choices=lang_labels)
        cur_lang = str(tts_cfg.get("target_lang") or "az").strip()
        lang_idx = next((i for i, (code, _nm) in enumerate(TTS_TRANSLATION_LANGUAGES) if code.lower() == cur_lang.lower()), 0)
        self.tts_lang_choice.SetSelection(lang_idx)
        grid.Add(self.tts_lang_choice, 0, wx.EXPAND)

        # 2. Voice Engine: ONLY 2 choices (Microsoft Neural OR Windows SAPI5 / OneCore)
        grid.Add(wx.StaticText(page, label=_("settings.tts_engine_filter")), 0, wx.ALIGN_CENTER_VERTICAL)
        self._tts_engine_modes = [
            ("edge", "settings.tts_engine.edge"),
            ("sapi", "settings.tts_engine.sapi"),
        ]
        self.tts_engine_choice = wx.Choice(page, choices=[_(k) for _c, k in self._tts_engine_modes])
        cur_eng = str(tts_cfg.get("engine_filter") or "edge").lower()
        if cur_eng not in ("edge", "sapi"):
            cur_eng = "sapi" if str(tts_cfg.get("voice_id") or "").startswith(("sapi5:", "sapi32:", "onecore:")) else "edge"
        eng_idx = next((i for i, (c, _k) in enumerate(self._tts_engine_modes) if c == cur_eng), 0)
        self.tts_engine_choice.SetSelection(eng_idx)
        grid.Add(self.tts_engine_choice, 0, wx.EXPAND)

        # 3. Voice Language (Edge: Multilingual ONLY at top -> az -> tr -> ru -> others; SAPI5: installed languages)
        self.tts_voice_lang_lbl = wx.StaticText(page, label=_("settings.tts_voice_lang"))
        grid.Add(self.tts_voice_lang_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
        self.tts_voice_lang_choice = wx.Choice(page, choices=[])
        grid.Add(self.tts_voice_lang_choice, 0, wx.EXPAND)

        # 4. Filtered Voice list (only voices belonging to the selected Engine + Voice Language)
        grid.Add(wx.StaticText(page, label=_("settings.tts_voice")), 0, wx.ALIGN_CENTER_VERTICAL)
        voice_row = wx.BoxSizer(wx.HORIZONTAL)
        self.tts_voice_choice = wx.Choice(page, choices=[])
        self.tts_refresh_btn = wx.Button(page, label=_("settings.tts_refresh_voices"))
        self.tts_test_btn = wx.Button(page, label=_("settings.tts_test_voice"))
        voice_row.Add(self.tts_voice_choice, 1, wx.RIGHT, 6)
        voice_row.Add(self.tts_refresh_btn, 0, wx.RIGHT, 6)
        voice_row.Add(self.tts_test_btn, 0)
        grid.Add(voice_row, 0, wx.EXPAND)

        # 5. Rate (-50..+100%)
        grid.Add(wx.StaticText(page, label=_("settings.tts_rate")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.tts_rate_spin = wx.SpinCtrl(page, min=-50, max=100, initial=int(tts_cfg.get("rate", 10) or 0))
        grid.Add(self.tts_rate_spin, 0, wx.EXPAND)

        # 6. Voice volume (10..150%)
        grid.Add(wx.StaticText(page, label=_("settings.tts_volume")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.tts_vol_spin = wx.SpinCtrl(page, min=10, max=150, initial=int(tts_cfg.get("volume", 100) or 100))
        grid.Add(self.tts_vol_spin, 0, wx.EXPAND)

        # 7. Constant video volume during voiceover session (0..100%)
        grid.Add(wx.StaticText(page, label=_("settings.tts_duck_volume")), 0, wx.ALIGN_CENTER_VERTICAL)
        raw_duck = tts_cfg.get("duck_volume", 30)
        duck_init = max(0, min(100, int(30 if raw_duck is None else raw_duck)))
        self.tts_duck_spin = wx.SpinCtrl(page, min=0, max=100, initial=duck_init)
        grid.Add(self.tts_duck_spin, 0, wx.EXPAND)

        vbox.Add(grid, 0, wx.ALL | wx.EXPAND, 12)

        self.tts_auto_fit_cb = wx.CheckBox(page, label=_("settings.tts_auto_fit"))
        self.tts_auto_fit_cb.SetValue(bool(tts_cfg.get("auto_fit", True)))
        vbox.Add(self.tts_auto_fit_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.tts_hint_lbl = wx.StaticText(page, label="")
        vbox.Add(self.tts_hint_lbl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

        self._tts_page = page
        self._tts_all_engine_voices: list[TtsVoice] = []
        self._tts_voice_lang_codes: list[tuple[str, str]] = []
        self._tts_grouped_voices: dict[str, list[TtsVoice]] = {}
        self._tts_voices: list[TtsVoice] = []
        self._selected_tts_voice_lang: str = str(tts_cfg.get("voice_lang") or "multilingual").lower()
        self._selected_tts_voice_id: str = str(tts_cfg.get("voice_id") or "edge:en-US-AvaMultilingualNeural")
        self._populate_tts_voices(force_refresh=False)

        self.tts_engine_choice.Bind(wx.EVT_CHOICE, lambda _e: self._on_tts_engine_changed())
        self.tts_voice_lang_choice.Bind(wx.EVT_CHOICE, lambda _e: self._on_tts_voice_lang_changed())
        self.tts_voice_choice.Bind(wx.EVT_CHOICE, lambda _e: self._on_tts_voice_selected())
        self.tts_refresh_btn.Bind(wx.EVT_BUTTON, lambda _e: self._refresh_tts_voices_async())
        self.tts_test_btn.Bind(wx.EVT_BUTTON, lambda _e: self._test_selected_tts_voice())
        self.tts_test_btn.Bind(
            wx.EVT_CHAR_HOOK,
            lambda e: self._test_selected_tts_voice() if e.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) else e.Skip(),
        )
        self.tts_refresh_btn.Bind(
            wx.EVT_CHAR_HOOK,
            lambda e: self._refresh_tts_voices_async() if e.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) else e.Skip(),
        )

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.tts_dub"))

    def _current_tts_engine_filter(self) -> str:
        idx = self.tts_engine_choice.GetSelection()
        if 0 <= idx < len(self._tts_engine_modes):
            return self._tts_engine_modes[idx][0]
        return "edge"

    def _sync_tts_engine_controls(self) -> None:
        is_edge = self._current_tts_engine_filter() == "edge"
        self.tts_refresh_btn.Show(is_edge)
        self.tts_refresh_btn.Enable(is_edge)
        self.tts_hint_lbl.SetLabel(_("settings.tts_hint_edge") if is_edge else _("settings.tts_hint_sapi"))

    def _apply_tts_voice_groups(self, voices: list[TtsVoice]) -> None:
        self._tts_all_engine_voices = voices
        self._sync_tts_engine_controls()
        lang_choices, grouped = group_voices_by_language(
            voices,
            multilingual_label=_("tts_dub.group_multilingual"),
        )
        self._tts_voice_lang_codes = lang_choices
        self._tts_grouped_voices = grouped
        self.tts_voice_lang_choice.Set([lbl for _c, lbl in lang_choices])

        if not lang_choices:
            self._tts_voices = []
            self.tts_voice_choice.Set([])
            return

        # Match saved voice's language group first, else saved _selected_tts_voice_lang, else index 0
        matched_v = next((v for v in voices if v.id == self._selected_tts_voice_id), None)
        pref_lang = (
            ("multilingual" if matched_v.is_multilingual else (matched_v.lang_code or "other").lower())
            if matched_v is not None
            else self._selected_tts_voice_lang
        )
        lang_idx = next((i for i, (c, _lbl) in enumerate(lang_choices) if c == pref_lang), 0)
        self.tts_voice_lang_choice.SetSelection(lang_idx)
        self._selected_tts_voice_lang = lang_choices[lang_idx][0]
        self._populate_voices_for_selected_lang()

    def _populate_voices_for_selected_lang(self) -> None:
        code = self._selected_tts_voice_lang
        sub = list(self._tts_grouped_voices.get(code, []))
        self._tts_voices = sub
        multi_tag = _("tts_dub.group_multilingual")
        self.tts_voice_choice.Set([format_voice_label(v, multilingual_tag=multi_tag) for v in sub])
        if sub:
            idx = next((i for i, v in enumerate(sub) if v.id == self._selected_tts_voice_id), 0)
            self.tts_voice_choice.SetSelection(idx)
            self._selected_tts_voice_id = sub[idx].id

    def _populate_tts_voices(self, force_refresh: bool = False) -> None:
        eng = self._current_tts_engine_filter()
        voices = discover_voices(engine_filter=eng, force_refresh_edge=force_refresh)
        self._apply_tts_voice_groups(voices)

    def _on_tts_engine_changed(self) -> None:
        self._populate_tts_voices(force_refresh=False)
        self._tts_page.Layout()

    def _on_tts_voice_lang_changed(self) -> None:
        idx = self.tts_voice_lang_choice.GetSelection()
        if 0 <= idx < len(self._tts_voice_lang_codes):
            self._selected_tts_voice_lang = self._tts_voice_lang_codes[idx][0]
            self._populate_voices_for_selected_lang()
            self._tts_page.Layout()

    def _on_tts_voice_selected(self) -> None:
        idx = self.tts_voice_choice.GetSelection()
        if 0 <= idx < len(self._tts_voices):
            self._selected_tts_voice_id = self._tts_voices[idx].id

    def _refresh_tts_voices_async(self) -> None:
        self.tts_refresh_btn.Disable()
        eng = self._current_tts_engine_filter()

        def _worker() -> None:
            voices = discover_voices(engine_filter=eng, force_refresh_edge=True)

            def _done() -> None:
                if not self:
                    return
                self.tts_refresh_btn.Enable()
                self._apply_tts_voice_groups(voices)
                self._tts_page.Layout()
                speaker.say(_("settings.tts_voices_refreshed", count=len(voices)), category="actions")

            wx.CallAfter(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _test_selected_tts_voice(self) -> None:
        import tempfile

        idx = self.tts_voice_choice.GetSelection()
        if not (0 <= idx < len(self._tts_voices)):
            speaker.say(_("msg.select_item"), category="actions")
            return
        voice = self._tts_voices[idx]
        lang_idx = self.tts_lang_choice.GetSelection()
        lang_code = TTS_TRANSLATION_LANGUAGES[lang_idx][0] if 0 <= lang_idx < len(TTS_TRANSLATION_LANGUAGES) else "en"
        sample_txt = get_sample_text_for_voice(voice, lang_code)
        rate_val = self.tts_rate_spin.GetValue()
        vol_val = self.tts_vol_spin.GetValue()
        px_draft = {
            "proxy": {
                "enabled": bool(self.proxy_enable_cb.GetValue()),
                "scheme": self._proxy_schemes[max(0, self.proxy_scheme_choice.GetSelection())],
                "host": self.proxy_host_txt.GetValue().strip(),
                "port": self.proxy_port_txt.GetValue().strip(),
                "username": self.proxy_user_txt.GetValue().strip(),
                "password": self.proxy_pass_txt.GetValue(),
            }
        }
        px_url = build_proxy_url(px_draft)
        self.tts_test_btn.Disable()
        speaker.say(_("settings.tts_testing_voice", voice=voice.name), category="actions")

        def _worker() -> None:
            tmp = tempfile.TemporaryDirectory(prefix="ytc_tts_test_")
            try:
                p = synthesize_cue_to_file(
                    sample_txt,
                    voice_id=voice.id,
                    out_dir=Path(tmp.name),
                    stem="preview",
                    rate_pct=rate_val,
                    target_lang=lang_code,
                    proxy_url=px_url,
                )
                play_audio_clip_blocking(p, volume=vol_val)
            except Exception as exc:
                err_msg = str(exc)

                def _show_err() -> None:
                    speaker.say(_("tts_dub.error", error=err_msg), category="actions")
                    wx.MessageBox(err_msg, _("app.title"), wx.OK | wx.ICON_ERROR, self)

                wx.CallAfter(_show_err)
            finally:
                try:
                    tmp.cleanup()
                except Exception:
                    pass
                wx.CallAfter(lambda: self and self.tts_test_btn.Enable())

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Tab: SponsorBlock (all disabled by default)
    # ------------------------------------------------------------------

    def _build_sponsorblock_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)
        sb_cfg = self.config.get("sponsorblock", default={}) or {}

        hint = wx.StaticText(page, label=_("settings.sb_hint"))
        hint.Wrap(680)
        vbox.Add(hint, 0, wx.ALL, 12)

        self.sb_enable_cb = wx.CheckBox(page, label=_("settings.sb_enable_playback"))
        self.sb_enable_cb.SetValue(bool(sb_cfg.get("enabled", False)))
        vbox.Add(self.sb_enable_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.sb_download_cb = wx.CheckBox(page, label=_("settings.sb_enable_download"))
        self.sb_download_cb.SetValue(bool(sb_cfg.get("remove_on_download", False)))
        vbox.Add(self.sb_download_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.sb_announce_cb = wx.CheckBox(page, label=_("settings.sb_announce_skip"))
        self.sb_announce_cb.SetValue(bool(sb_cfg.get("announce_skip", False)))
        vbox.Add(self.sb_announce_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        cats_box = wx.StaticBox(page, label=_("settings.sb_categories_box"))
        cats_sizer = wx.StaticBoxSizer(cats_box, wx.VERTICAL)
        raw_cats = sb_cfg.get("categories") or {}
        self.sb_cat_cbs: dict[str, wx.CheckBox] = {}
        for cat_key in ("sponsor", "selfpromo", "intro", "outro", "interaction", "music_offtopic"):
            cb = wx.CheckBox(page, label=_(f"settings.sb_cat.{cat_key}"))
            cb.SetValue(bool(raw_cats.get(cat_key, False)))
            self.sb_cat_cbs[cat_key] = cb
            cats_sizer.Add(cb, 0, wx.ALL, 6)
        vbox.Add(cats_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.sponsorblock"))

    def _build_network_tab(self) -> None:
        page = wx.Panel(self.notebook)
        self._network_page = page
        vbox = wx.BoxSizer(wx.VERTICAL)

        hint = wx.StaticText(page, label=_("settings.net_hint"))
        hint.Wrap(520)
        vbox.Add(hint, 0, wx.ALL | wx.EXPAND, 12)

        net_cfg = self.config.get("network", default={}) or {}
        px_cfg = self.config.get("proxy", default={}) or {}

        net_box = wx.StaticBox(page, label=_("settings.net_box"))
        net_sizer = wx.StaticBoxSizer(net_box, wx.VERTICAL)

        self.net_force_ipv4_cb = wx.CheckBox(page, label=_("settings.net_force_ipv4"))
        self.net_force_ipv4_cb.SetValue(bool(net_cfg.get("force_ipv4", False)))
        net_sizer.Add(self.net_force_ipv4_cb, 0, wx.ALL, 8)

        self.net_retries_cb = wx.CheckBox(page, label=_("settings.net_resilient_retries"))
        self.net_retries_cb.SetValue(bool(net_cfg.get("resilient_retries", False)))
        net_sizer.Add(self.net_retries_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.net_sys_proxy_cb = wx.CheckBox(page, label=_("settings.net_use_system_proxy"))
        self.net_sys_proxy_cb.SetValue(bool(px_cfg.get("use_system_proxy", False)))
        net_sizer.Add(self.net_sys_proxy_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        vbox.Add(net_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

        self.proxy_enable_cb = wx.CheckBox(page, label=_("settings.proxy_enable"))
        self.proxy_enable_cb.SetValue(bool(px_cfg.get("enabled", False)))
        vbox.Add(self.proxy_enable_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.proxy_panel = wx.Panel(page)
        px_box = wx.StaticBox(self.proxy_panel, label=_("settings.proxy_box"))
        px_box_sizer = wx.StaticBoxSizer(px_box, wx.VERTICAL)
        px_grid = wx.FlexGridSizer(cols=2, vgap=6, hgap=8)
        px_grid.AddGrowableCol(1, 1)

        self._proxy_schemes = ["http", "https", "socks5", "socks5h"]
        px_grid.Add(wx.StaticText(self.proxy_panel, label=_("settings.proxy_scheme")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.proxy_scheme_choice = wx.Choice(self.proxy_panel, choices=[s.upper() for s in self._proxy_schemes])
        cur_sch = str(px_cfg.get("scheme") or "http").lower()
        self.proxy_scheme_choice.SetSelection(self._proxy_schemes.index(cur_sch) if cur_sch in self._proxy_schemes else 0)
        px_grid.Add(self.proxy_scheme_choice, 0, wx.EXPAND)

        px_grid.Add(wx.StaticText(self.proxy_panel, label=_("settings.proxy_host")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.proxy_host_txt = wx.TextCtrl(self.proxy_panel, value=str(px_cfg.get("host") or ""))
        px_grid.Add(self.proxy_host_txt, 0, wx.EXPAND)

        px_grid.Add(wx.StaticText(self.proxy_panel, label=_("settings.proxy_port")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.proxy_port_txt = wx.TextCtrl(self.proxy_panel, value=str(px_cfg.get("port") or ""))
        px_grid.Add(self.proxy_port_txt, 0, wx.EXPAND)

        px_grid.Add(wx.StaticText(self.proxy_panel, label=_("settings.proxy_user")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.proxy_user_txt = wx.TextCtrl(self.proxy_panel, value=str(px_cfg.get("username") or ""))
        px_grid.Add(self.proxy_user_txt, 0, wx.EXPAND)

        px_grid.Add(wx.StaticText(self.proxy_panel, label=_("settings.proxy_pass")), 0, wx.ALIGN_CENTER_VERTICAL)
        self.proxy_pass_txt = wx.TextCtrl(self.proxy_panel, value=str(px_cfg.get("password") or ""), style=wx.TE_PASSWORD)
        px_grid.Add(self.proxy_pass_txt, 0, wx.EXPAND)

        px_box_sizer.Add(px_grid, 0, wx.ALL | wx.EXPAND, 6)
        self.proxy_panel.SetSizer(px_box_sizer)
        vbox.Add(self.proxy_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

        self.proxy_test_btn = wx.Button(page, label=_("settings.proxy_test_btn"))
        vbox.Add(self.proxy_test_btn, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        self._sync_proxy_visibility(layout=False)
        self.proxy_enable_cb.Bind(wx.EVT_CHECKBOX, lambda _e: self._sync_proxy_visibility(layout=True))
        self.proxy_test_btn.Bind(wx.EVT_BUTTON, self._on_test_proxy)

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.network"))

    # ------------------------------------------------------------------
    # Tab 5: Hotkeys
    # ------------------------------------------------------------------

    def _build_hotkeys_tab(self) -> None:
        page = wx.Panel(self.notebook)
        vbox = wx.BoxSizer(wx.VERTICAL)

        self.hk_list = wx.ListCtrl(page, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.hk_list.InsertColumn(0, _("settings.hk_col_action"), width=320)
        self.hk_list.InsertColumn(1, _("settings.hk_col_shortcut"), width=180)
        self.hk_list.InsertColumn(2, _("settings.hk_col_enabled"), width=110)
        vbox.Add(self.hk_list, 1, wx.ALL | wx.EXPAND, 10)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        edit_btn = wx.Button(page, label=_("settings.hk_edit"))
        toggle_btn = wx.Button(page, label=_("settings.hk_toggle"))
        clear_btn = wx.Button(page, label=_("settings.hk_clear"))
        reset_one_btn = wx.Button(page, label=_("settings.hk_reset_one"))
        reset_all_btn = wx.Button(page, label=_("settings.hk_reset_all"))

        btn_row.Add(edit_btn, 0, wx.RIGHT, 6)
        btn_row.Add(toggle_btn, 0, wx.RIGHT, 6)
        btn_row.Add(clear_btn, 0, wx.RIGHT, 6)
        btn_row.Add(reset_one_btn, 0, wx.RIGHT, 6)
        btn_row.Add(reset_all_btn, 0)
        vbox.Add(btn_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        self.global_hk_cb = wx.CheckBox(page, label=_("settings.global_hk_enable"))
        self.global_hk_cb.SetValue(bool(self.config.get("global_hotkeys_enabled", default=False)))
        vbox.Add(self.global_hk_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.global_hk_panel = wx.Panel(page)
        g_vbox = wx.BoxSizer(wx.VERTICAL)
        self.global_hk_list = wx.ListCtrl(self.global_hk_panel, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 145))
        self.global_hk_list.InsertColumn(0, _("settings.hk_col_action"), width=320)
        self.global_hk_list.InsertColumn(1, _("settings.global_hk_col_shortcut"), width=200)
        self.global_hk_list.InsertColumn(2, _("settings.hk_col_enabled"), width=100)
        g_vbox.Add(self.global_hk_list, 1, wx.BOTTOM | wx.EXPAND, 6)

        g_btn_row = wx.BoxSizer(wx.HORIZONTAL)
        g_edit_btn = wx.Button(self.global_hk_panel, label=_("settings.hk_edit"))
        g_toggle_btn = wx.Button(self.global_hk_panel, label=_("settings.hk_toggle"))
        g_reset_btn = wx.Button(self.global_hk_panel, label=_("settings.hk_reset_all"))
        g_btn_row.Add(g_edit_btn, 0, wx.RIGHT, 6)
        g_btn_row.Add(g_toggle_btn, 0, wx.RIGHT, 6)
        g_btn_row.Add(g_reset_btn, 0)
        g_vbox.Add(g_btn_row, 0, wx.EXPAND)
        self.global_hk_panel.SetSizer(g_vbox)
        vbox.Add(self.global_hk_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)
        self._hotkeys_page = page

        page.SetSizer(vbox)
        self.notebook.AddPage(page, _("settings.tab.hotkeys"))

        self._refresh_hotkeys_list(0)
        self._refresh_global_hotkeys_list(0)
        self._sync_global_hk_visibility(layout=False)

        self.hk_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda _e: self._edit_selected_hotkey())
        edit_btn.Bind(wx.EVT_BUTTON, lambda _e: self._edit_selected_hotkey())
        toggle_btn.Bind(wx.EVT_BUTTON, lambda _e: self._toggle_selected_hotkey())
        clear_btn.Bind(wx.EVT_BUTTON, lambda _e: self._clear_selected_hotkey())
        reset_one_btn.Bind(wx.EVT_BUTTON, lambda _e: self._reset_one_hotkey())
        reset_all_btn.Bind(wx.EVT_BUTTON, lambda _e: self._reset_all_hotkeys())
        self.global_hk_cb.Bind(wx.EVT_CHECKBOX, lambda _e: self._sync_global_hk_visibility(layout=True))
        self.global_hk_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda _e: self._edit_selected_global_hotkey())
        g_edit_btn.Bind(wx.EVT_BUTTON, lambda _e: self._edit_selected_global_hotkey())
        g_toggle_btn.Bind(wx.EVT_BUTTON, lambda _e: self._toggle_selected_global_hotkey())
        g_reset_btn.Bind(wx.EVT_BUTTON, lambda _e: self._reset_all_global_hotkeys())

    def _sync_global_hk_visibility(self, layout: bool = True) -> None:
        show = bool(self.global_hk_cb.GetValue())
        self.global_hk_panel.Enable(show)
        self.global_hk_panel.Show(show)
        if layout:
            self._hotkeys_page.Layout()

    def _refresh_hk_table(
        self,
        list_ctrl: wx.ListCtrl,
        order: tuple[str, ...],
        draft: dict[str, dict[str, Any]],
        defaults: dict[str, dict[str, Any]],
        select_idx: int = -1,
    ) -> None:
        list_ctrl.DeleteAllItems()
        for idx, action in enumerate(order):
            entry = draft.get(action, defaults[action])
            shortcut = str(entry.get("shortcut") or "")
            enabled = bool(entry.get("enabled", True)) and bool(shortcut)
            row = list_ctrl.InsertItem(idx, _(f"action.{action}"))
            disp_sc = format_shortcut_display(shortcut) if shortcut else _("settings.hk_empty_text")
            list_ctrl.SetItem(row, 1, disp_sc)
            list_ctrl.SetItem(row, 2, _("common.enabled") if enabled else _("common.disabled"))
        if 0 <= select_idx < len(order):
            list_ctrl.Select(select_idx)
            list_ctrl.Focus(select_idx)

    def _refresh_hotkeys_list(self, select_idx: int = -1) -> None:
        self._refresh_hk_table(self.hk_list, ACTION_ORDER, self._hotkeys_draft, DEFAULT_HOTKEYS, select_idx)

    def _refresh_global_hotkeys_list(self, select_idx: int = -1) -> None:
        self._refresh_hk_table(self.global_hk_list, GLOBAL_HOTKEY_ORDER, self._global_hotkeys_draft, DEFAULT_GLOBAL_HOTKEYS, select_idx)

    def _edit_selected_global_hotkey(self) -> None:
        idx = self.global_hk_list.GetFirstSelected()
        if not (0 <= idx < len(GLOBAL_HOTKEY_ORDER)):
            return
        action = GLOBAL_HOTKEY_ORDER[idx]
        cur = str(self._global_hotkeys_draft.get(action, {}).get("shortcut", ""))
        with HotkeyCaptureDialog(self, _(f"action.{action}"), cur) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                new_sc = dlg.shortcut
                self._global_hotkeys_draft[action] = {"shortcut": new_sc, "enabled": bool(new_sc)}
                self._refresh_global_hotkeys_list(idx)

    def _toggle_selected_global_hotkey(self) -> None:
        idx = self.global_hk_list.GetFirstSelected()
        if not (0 <= idx < len(GLOBAL_HOTKEY_ORDER)):
            return
        action = GLOBAL_HOTKEY_ORDER[idx]
        entry = self._global_hotkeys_draft.setdefault(action, copy.deepcopy(DEFAULT_GLOBAL_HOTKEYS[action]))
        if not entry.get("shortcut"):
            return
        entry["enabled"] = not bool(entry.get("enabled", True))
        self._refresh_global_hotkeys_list(idx)

    def _reset_all_global_hotkeys(self) -> None:
        self._global_hotkeys_draft = copy.deepcopy(DEFAULT_GLOBAL_HOTKEYS)
        self._refresh_global_hotkeys_list(0)

    def _selected_hk_action(self) -> tuple[int, str] | None:
        idx = self.hk_list.GetFirstSelected()
        if 0 <= idx < len(ACTION_ORDER):
            return idx, ACTION_ORDER[idx]
        return None

    def _edit_selected_hotkey(self) -> None:
        sel = self._selected_hk_action()
        if not sel:
            return
        idx, action = sel
        cur = str(self._hotkeys_draft.get(action, {}).get("shortcut", ""))
        with HotkeyCaptureDialog(self, _(f"action.{action}"), cur) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                new_sc = dlg.shortcut
                self._hotkeys_draft[action] = {"shortcut": new_sc, "enabled": bool(new_sc)}
                self._refresh_hotkeys_list(idx)

    def _toggle_selected_hotkey(self) -> None:
        sel = self._selected_hk_action()
        if not sel:
            return
        idx, action = sel
        entry = self._hotkeys_draft.setdefault(action, copy.deepcopy(DEFAULT_HOTKEYS[action]))
        if not entry.get("shortcut"):
            return
        entry["enabled"] = not bool(entry.get("enabled", True))
        self._refresh_hotkeys_list(idx)

    def _clear_selected_hotkey(self) -> None:
        sel = self._selected_hk_action()
        if not sel:
            return
        idx, action = sel
        self._hotkeys_draft[action] = {"shortcut": "", "enabled": False}
        self._refresh_hotkeys_list(idx)

    def _reset_one_hotkey(self) -> None:
        sel = self._selected_hk_action()
        if not sel:
            return
        idx, action = sel
        self._hotkeys_draft[action] = copy.deepcopy(DEFAULT_HOTKEYS[action])
        self._refresh_hotkeys_list(idx)

    def _reset_all_hotkeys(self) -> None:
        self._hotkeys_draft = copy.deepcopy(DEFAULT_HOTKEYS)
        self._refresh_hotkeys_list(0)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------

    def _on_save(self, _event: wx.CommandEvent | None = None) -> None:
        old_lang = self.config.get("language", default="system")
        sel_lang_idx = self.lang_choice.GetSelection()
        if 0 <= sel_lang_idx < len(self._lang_choices):
            new_lang = self._lang_choices[sel_lang_idx][0]
        else:
            new_lang = "system"
        self.language_changed = old_lang != new_lang

        self.config.data["language"] = new_lang
        new_theme = THEME_MODES[self.theme_choice.GetSelection()][0]
        self.config.data["theme"] = new_theme
        set_active_theme_mode(new_theme)
        self.config.data["speech_announcements"] = self.speech_cb.GetValue()
        self.config.data["speech_categories"] = {
            cat: cb.GetValue() for cat, cb in self.speech_cat_cbs.items()
        }
        self.config.data["search_limit"] = SEARCH_LIMIT_CHOICES[self.search_limit_choice.GetSelection()][0]
        self.config.data["comments_limit"] = self.comments_limit_spin.GetValue()
        self.config.data["minimize_to_tray"] = self.minimize_tray_cb.GetValue()
        self.config.data["ytm_countries"] = list(self._ytm_countries_draft)
        notif_cfg = self.config.data.setdefault("notifications", {})
        notif_cfg["check_on_start"] = self.notif_startup_cb.GetValue()
        notif_cfg["show_popup"] = self.notif_popup_cb.GetValue()
        log_cfg = self.config.data.setdefault("logging", {})
        log_cfg["error_log_enabled"] = self.error_log_cb.GetValue()

        px = self.config.data.setdefault("proxy", {})
        px["enabled"] = bool(self.proxy_enable_cb.GetValue())
        px["use_system_proxy"] = bool(self.net_sys_proxy_cb.GetValue())
        px["scheme"] = self._proxy_schemes[max(0, self.proxy_scheme_choice.GetSelection())]
        px["host"] = self.proxy_host_txt.GetValue().strip()
        px["port"] = self.proxy_port_txt.GetValue().strip()
        px["username"] = self.proxy_user_txt.GetValue().strip()
        px["password"] = self.proxy_pass_txt.GetValue()

        net = self.config.data.setdefault("network", {})
        net["force_ipv4"] = bool(self.net_force_ipv4_cb.GetValue())
        net["resilient_retries"] = bool(self.net_retries_cb.GetValue())

        lc = self.config.data.setdefault("live_chat", {})
        lc["speak_new"] = bool(self.lc_speak_cb.GetValue())

        sb = self.config.data.setdefault("sponsorblock", {})
        sb["enabled"] = bool(self.sb_enable_cb.GetValue())
        sb["remove_on_download"] = bool(self.sb_download_cb.GetValue())
        sb["announce_skip"] = bool(self.sb_announce_cb.GetValue())
        sb["categories"] = {k: bool(cb.GetValue()) for k, cb in self.sb_cat_cbs.items()}

        dl = self.config.data.setdefault("download", {})
        chosen_folder = self.dl_folder_txt.GetValue().strip()
        default_resolved = str(resolve_download_folder("downloads").resolve())
        if not chosen_folder or chosen_folder.lower() == "downloads" or (
            os.path.normcase(os.path.abspath(chosen_folder)) == os.path.normcase(default_resolved)
        ):
            dl["folder"] = "downloads"
        else:
            dl["folder"] = chosen_folder
        dl["audio_format"] = AUDIO_FORMATS[self.audio_fmt_choice.GetSelection()]
        dl["mp3_bitrate"] = MP3_BITRATES[self.bitrate_choice.GetSelection()]
        dl["video_format"] = VIDEO_FORMATS[self.video_fmt_choice.GetSelection()]
        dl["video_quality"] = VIDEO_QUALITIES[self.video_quality_choice.GetSelection()]
        num_idx = self.pl_numbering_choice.GetSelection()
        dl["playlist_numbering"] = (
            PLAYLIST_NUMBERING_MODES[num_idx][0] if 0 <= num_idx < len(PLAYLIST_NUMBERING_MODES) else "none"
        )
        dl["download_subtitles"] = self.dl_subtitles_cb.GetValue()
        dl["subtitle_langs"] = self.dl_sub_langs_txt.GetValue().strip() or "ru,en,tr,az"
        dl["embed_metadata_thumbnail"] = self.dl_embed_meta_cb.GetValue()
        dl["skip_downloaded"] = self.dl_skip_downloaded_cb.GetValue()

        pb = self.config.data.setdefault("playback", {})
        pb["audio_only_default"] = self.pb_audio_only_cb.GetValue()
        pb["show_video_panel"] = self.pb_show_video_cb.GetValue()
        boost = self.pb_vol_boost_cb.GetValue()
        pb["volume_boost"] = boost
        pb["volume"] = max(0, min(120 if boost else 100, self.pb_vol_spin.GetValue()))
        pb["seek_step"] = self.pb_seek_spin.GetValue()
        pb["seek_step_big"] = self.pb_seek_big_spin.GetValue()
        pb["speed_step"] = float(SPEED_STEPS[self.speed_step_choice.GetSelection()])
        pb["max_video_height"] = int(STREAM_HEIGHTS[self.stream_height_choice.GetSelection()])
        pb["hwdec"] = HWDEC_MODES[self.hwdec_choice.GetSelection()]
        pb["repeat_mode"] = REPEAT_MODES[self.repeat_choice.GetSelection()][0]
        pb["audio_track_pref"] = AUDIO_TRACK_PREFS[self.audio_pref_choice.GetSelection()][0]
        pb["audio_track_lang"] = self.audio_lang_txt.GetValue().strip()
        pb["remember_audio_track"] = self.pb_remember_track_cb.GetValue()
        pb["sync_watch_history"] = self.pb_sync_history_cb.GetValue()
        pb["ytm_autoplay_radio"] = self.pb_ytm_autoplay_cb.GetValue()
        dev_sel = self.audio_device_choice.GetSelection()
        pb["audio_device"] = (
            self._audio_devices[dev_sel][0]
            if 0 <= dev_sel < len(self._audio_devices)
            else "auto"
        )
        pb["shuffle"] = self.pb_shuffle_cb.GetValue()
        pb["remember_position"] = self.pb_remember_pos_cb.GetValue()
        pb["remember_speed"] = self.pb_remember_speed_cb.GetValue()
        pb["eq_preset"] = self._eq_preset_draft
        pb["eq_bands"] = list(self._eq_bands_draft)
        pb["normalize_audio"] = self._eq_norm_draft

        tts_d = self.config.data.setdefault("tts_dub", {})
        tts_d["auto_enable"] = self.tts_auto_enable_cb.GetValue()
        tts_d["show_status_window"] = self.tts_show_status_cb.GetValue()
        lang_sel = self.tts_lang_choice.GetSelection()
        tts_d["target_lang"] = (
            TTS_TRANSLATION_LANGUAGES[lang_sel][0]
            if 0 <= lang_sel < len(TTS_TRANSLATION_LANGUAGES)
            else "az"
        )
        tts_d["engine_filter"] = self._current_tts_engine_filter()
        vl_sel = self.tts_voice_lang_choice.GetSelection()
        if 0 <= vl_sel < len(self._tts_voice_lang_codes):
            tts_d["voice_lang"] = self._tts_voice_lang_codes[vl_sel][0]
        v_sel = self.tts_voice_choice.GetSelection()
        if 0 <= v_sel < len(self._tts_voices):
            tts_d["voice_id"] = self._tts_voices[v_sel].id
        tts_d["rate"] = self.tts_rate_spin.GetValue()
        tts_d["volume"] = self.tts_vol_spin.GetValue()
        tts_d["duck_volume"] = self.tts_duck_spin.GetValue()
        tts_d["auto_fit"] = self.tts_auto_fit_cb.GetValue()

        eng = self.config.data.setdefault("engine", {})
        eng["js_runtime"] = JS_ENGINES[self.js_engine_choice.GetSelection()][0]
        eng["js_runtime_path"] = self.js_path_txt.GetValue().strip()
        eng["ytdlp_channel"] = self._selected_channel()
        eng["check_updates_on_start"] = self.upd_startup_cb.GetValue()
        eng["auto_update_ytdlp_on_start"] = self.upd_auto_install_cb.GetValue()
        eng["check_engines_on_start"] = self.engines_check_cb.GetValue()
        eng["auto_update_engines_on_start"] = self.engines_auto_cb.GetValue()
        eng["app_channel"] = "stable"
        eng["check_app_updates_on_start"] = self.app_upd_startup_cb.GetValue()

        self.config.data["hotkeys"] = copy.deepcopy(self._hotkeys_draft)
        self.config.data["global_hotkeys_enabled"] = self.global_hk_cb.GetValue()
        self.config.data["global_hotkeys"] = copy.deepcopy(self._global_hotkeys_draft)
        self.config.save()
        apply_proxy_environment(self.config)
        self.EndModal(wx.ID_OK)
