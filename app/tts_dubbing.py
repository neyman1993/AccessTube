"""Synchronized TTS subtitle dubbing engine (Microsoft Edge Neural & Windows SAPI5/OneCore)."""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.config import build_proxy_url
from app.paths import DATA_DIR, find_binary

TTS_VOICES_CACHE_FILE = DATA_DIR / "tts_edge_voices.json"

# Strictly prioritized top 3 languages in requested order:
# 1) Azerbaijani, 2) Turkish, 3) Russian, followed by all remaining translation languages.
TTS_TRANSLATION_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("az", "Azərbaycan — Azerbaijani"),
    ("tr", "Türkçe — Turkish"),
    ("ru", "Русский — Russian"),
    ("af", "Afrikaans"),
    ("sq", "Shqip — Albanian"),
    ("am", "አማርኛ — Amharic"),
    ("ar", "العربية — Arabic"),
    ("hy", "Հայերեն — Armenian"),
    ("as", "অসমীয়া — Assamese"),
    ("ay", "Aymar aru — Aymara"),
    ("bm", "Bamanankan — Bambara"),
    ("eu", "Euskara — Basque"),
    ("be", "Беларуская — Belarusian"),
    ("bn", "বাংলা — Bengali"),
    ("bho", "भोजपुरी — Bhojpuri"),
    ("bs", "Bosanski — Bosnian"),
    ("bg", "Български — Bulgarian"),
    ("my", "မြန်မာ — Burmese"),
    ("ca", "Català — Catalan"),
    ("ceb", "Cebuano"),
    ("ny", "Chichewa"),
    ("zh-CN", "中文(简体) — Chinese (Simplified)"),
    ("zh-TW", "中文(繁體) — Chinese (Traditional)"),
    ("co", "Corsu — Corsican"),
    ("hr", "Hrvatski — Croatian"),
    ("cs", "Čeština — Czech"),
    ("da", "Dansk — Danish"),
    ("dv", "ދިވެހި — Dhivehi"),
    ("doi", "डोगरी — Dogri"),
    ("nl", "Nederlands — Dutch"),
    ("en", "English"),
    ("eo", "Esperanto"),
    ("et", "Eesti — Estonian"),
    ("ee", "Eʋegbe — Ewe"),
    ("tl", "Filipino"),
    ("fi", "Suomi — Finnish"),
    ("fr", "Français — French"),
    ("fy", "Frysk — Frisian"),
    ("gl", "Galego — Galician"),
    ("ka", "ქართული — Georgian"),
    ("de", "Deutsch — German"),
    ("el", "Ελληνικά — Greek"),
    ("gn", "Avañe'ẽ — Guarani"),
    ("gu", "ગુજરાતી — Gujarati"),
    ("ht", "Kreyòl ayisyen — Haitian Creole"),
    ("ha", "Hausa"),
    ("haw", "ʻŌlelo Hawaiʻi — Hawaiian"),
    ("iw", "עברית — Hebrew"),
    ("hi", "हिन्दी — Hindi"),
    ("hmn", "Hmoob — Hmong"),
    ("hu", "Magyar — Hungarian"),
    ("is", "Íslenska — Icelandic"),
    ("ig", "Igbo"),
    ("ilo", "Iloko — Ilocano"),
    ("id", "Bahasa Indonesia — Indonesian"),
    ("ga", "Gaeilge — Irish"),
    ("it", "Italiano — Italian"),
    ("ja", "日本語 — Japanese"),
    ("jw", "Basa Jawa — Javanese"),
    ("kn", "ಕನ್ನಡ — Kannada"),
    ("kk", "Қазақша — Kazakh"),
    ("km", "ខ្មែរ — Khmer"),
    ("rw", "Kinyarwanda"),
    ("gom", "कोंकणी — Konkani"),
    ("ko", "한국어 — Korean"),
    ("kri", "Krio"),
    ("ku", "Kurdî (Kurmancî) — Kurdish"),
    ("ckb", "کوردیی ناوەندی — Kurdish (Sorani)"),
    ("ky", "Кыргызча — Kyrgyz"),
    ("lo", "ລາວ — Lao"),
    ("la", "Latina — Latin"),
    ("lv", "Latviešu — Latvian"),
    ("ln", "Lingála — Lingala"),
    ("lt", "Lietuvių — Lithuanian"),
    ("lg", "Luganda"),
    ("lb", "Lëtzebuergesch — Luxembourgish"),
    ("mk", "Македонски — Macedonian"),
    ("mai", "मैथिली — Maithili"),
    ("mg", "Malagasy"),
    ("ms", "Bahasa Melayu — Malay"),
    ("ml", "മലയാളം — Malayalam"),
    ("mt", "Malti — Maltese"),
    ("mi", "Māori — Maori"),
    ("mr", "मराठी — Marathi"),
    ("mni-Mtei", "ꯃꯩꯇꯩꯂꯣꯟ — Meiteilon"),
    ("lus", "Mizo ṭawng — Mizo"),
    ("mn", "Монгол — Mongolian"),
    ("ne", "नेपाली — Nepali"),
    ("no", "Norsk — Norwegian"),
    ("or", "ଓଡ଼ିଆ — Odia"),
    ("om", "Afaan Oromoo — Oromo"),
    ("ps", "پښتو — Pashto"),
    ("fa", "فارسی — Persian"),
    ("pl", "Polski — Polish"),
    ("pt", "Português — Portuguese"),
    ("pa", "ਪੰਜਾਬੀ — Punjabi"),
    ("qu", "Runa Simi — Quechua"),
    ("ro", "Română — Romanian"),
    ("sm", "Gagana Sāmoa — Samoan"),
    ("sa", "संस्कृतम् — Sanskrit"),
    ("gd", "Gàidhlig — Scots Gaelic"),
    ("nso", "Sepedi"),
    ("sr", "Српски — Serbian"),
    ("st", "Sesotho"),
    ("sn", "chiShona — Shona"),
    ("sd", "سنڌي — Sindhi"),
    ("si", "සිංහල — Sinhala"),
    ("sk", "Slovenčina — Slovak"),
    ("sl", "Slovenščina — Slovenian"),
    ("so", "Soomaali — Somali"),
    ("es", "Español — Spanish"),
    ("su", "Basa Sunda — Sundanese"),
    ("sw", "Kiswahili — Swahili"),
    ("sv", "Svenska — Swedish"),
    ("tg", "Тоҷикӣ — Tajik"),
    ("ta", "தமிழ் — Tamil"),
    ("tt", "Татарча — Tatar"),
    ("te", "తెలుగు — Telugu"),
    ("th", "ไทย — Thai"),
    ("ti", "ትግርኛ — Tigrinya"),
    ("ts", "Xitsonga — Tsonga"),
    ("tk", "Türkmençe — Turkmen"),
    ("ak", "Twi"),
    ("uk", "Українська — Ukrainian"),
    ("ur", "اردو — Urdu"),
    ("ug", "ئۇيغۇرچە — Uyghur"),
    ("uz", "Oʻzbekcha — Uzbek"),
    ("vi", "Tiếng Việt — Vietnamese"),
    ("cy", "Cymraeg — Welsh"),
    ("xh", "isiXhosa — Xhosa"),
    ("yi", "ייִדיש — Yiddish"),
    ("yo", "Yorùbá — Yoruba"),
    ("zu", "isiZulu — Zulu"),
)

_LANG_NAMES_MAP: dict[str, str] = {
    code.lower(): name for code, name in TTS_TRANSLATION_LANGUAGES
}
_LANG_NAMES_MAP.update(
    {
        "zh": "中文 — Chinese",
        "he": "עברית — Hebrew",
        "nb": "Norsk — Norwegian",
        "nn": "Norsk nynorsk — Norwegian",
        "fil": "Filipino",
    }
)

_LCID_TO_LANG: dict[str, str] = {
    "42c": "az",
    "82c": "az",
    "41f": "tr",
    "419": "ru",
    "409": "en",
    "809": "en",
    "c09": "en",
    "1009": "en",
    "422": "uk",
    "407": "de",
    "40c": "fr",
    "c0a": "es",
    "410": "it",
    "416": "pt",
    "816": "pt",
    "401": "ar",
    "429": "fa",
    "43f": "kk",
    "440": "ky",
    "443": "uz",
    "444": "tt",
    "423": "be",
    "437": "ka",
    "42b": "hy",
    "428": "tg",
    "415": "pl",
    "411": "ja",
    "412": "ko",
    "804": "zh",
    "404": "zh",
}

_FALLBACK_EDGE_VOICES: list[dict[str, str]] = [
    {"ShortName": "en-US-AvaMultilingualNeural", "Locale": "en-US", "Gender": "Female", "FriendlyName": "Microsoft Ava Multilingual Online (Natural)"},
    {"ShortName": "en-US-AndrewMultilingualNeural", "Locale": "en-US", "Gender": "Male", "FriendlyName": "Microsoft Andrew Multilingual Online (Natural)"},
    {"ShortName": "en-US-EmmaMultilingualNeural", "Locale": "en-US", "Gender": "Female", "FriendlyName": "Microsoft Emma Multilingual Online (Natural)"},
    {"ShortName": "en-US-BrianMultilingualNeural", "Locale": "en-US", "Gender": "Male", "FriendlyName": "Microsoft Brian Multilingual Online (Natural)"},
    {"ShortName": "en-AU-WilliamMultilingualNeural", "Locale": "en-AU", "Gender": "Male", "FriendlyName": "Microsoft William Multilingual Online (Natural)"},
    {"ShortName": "de-DE-SeraphinaMultilingualNeural", "Locale": "de-DE", "Gender": "Female", "FriendlyName": "Microsoft Seraphina Multilingual Online (Natural)"},
    {"ShortName": "de-DE-FlorianMultilingualNeural", "Locale": "de-DE", "Gender": "Male", "FriendlyName": "Microsoft Florian Multilingual Online (Natural)"},
    {"ShortName": "fr-FR-VivienneMultilingualNeural", "Locale": "fr-FR", "Gender": "Female", "FriendlyName": "Microsoft Vivienne Multilingual Online (Natural)"},
    {"ShortName": "fr-FR-RemyMultilingualNeural", "Locale": "fr-FR", "Gender": "Male", "FriendlyName": "Microsoft Remy Multilingual Online (Natural)"},
    {"ShortName": "it-IT-GiuseppeMultilingualNeural", "Locale": "it-IT", "Gender": "Male", "FriendlyName": "Microsoft Giuseppe Multilingual Online (Natural)"},
    {"ShortName": "ko-KR-HyunsuMultilingualNeural", "Locale": "ko-KR", "Gender": "Male", "FriendlyName": "Microsoft Hyunsu Multilingual Online (Natural)"},
    {"ShortName": "pt-BR-ThalitaMultilingualNeural", "Locale": "pt-BR", "Gender": "Female", "FriendlyName": "Microsoft Thalita Multilingual Online (Natural)"},
    {"ShortName": "az-AZ-BabekNeural", "Locale": "az-AZ", "Gender": "Male", "FriendlyName": "Microsoft Babek Online (Natural) - Azerbaijani"},
    {"ShortName": "az-AZ-BanuNeural", "Locale": "az-AZ", "Gender": "Female", "FriendlyName": "Microsoft Banu Online (Natural) - Azerbaijani"},
    {"ShortName": "tr-TR-AhmetNeural", "Locale": "tr-TR", "Gender": "Male", "FriendlyName": "Microsoft Ahmet Online (Natural) - Turkish"},
    {"ShortName": "tr-TR-EmelNeural", "Locale": "tr-TR", "Gender": "Female", "FriendlyName": "Microsoft Emel Online (Natural) - Turkish"},
    {"ShortName": "ru-RU-DmitryNeural", "Locale": "ru-RU", "Gender": "Male", "FriendlyName": "Microsoft Dmitry Online (Natural) - Russian"},
    {"ShortName": "ru-RU-SvetlanaNeural", "Locale": "ru-RU", "Gender": "Female", "FriendlyName": "Microsoft Svetlana Online (Natural) - Russian"},
    {"ShortName": "en-US-JennyNeural", "Locale": "en-US", "Gender": "Female", "FriendlyName": "Microsoft Jenny Online (Natural) - English (United States)"},
    {"ShortName": "en-US-GuyNeural", "Locale": "en-US", "Gender": "Male", "FriendlyName": "Microsoft Guy Online (Natural) - English (United States)"},
]

_LANG_PRIORITY = {"az": 0, "tr": 1, "ru": 2}
_EDGE_CACHE_LOCK = threading.Lock()
_EDGE_SSML_HOOK_LOCK = threading.Lock()
_EDGE_SSML_HOOK_INSTALLED = False
_SSML_TL = threading.local()

_TARGET_LANG_TO_BCP47: dict[str, str] = {
    "az": "az-AZ",
    "tr": "tr-TR",
    "ru": "ru-RU",
    "en": "en-US",
    "de": "de-DE",
    "fr": "fr-FR",
    "es": "es-ES",
    "it": "it-IT",
    "pt": "pt-BR",
    "uk": "uk-UA",
    "ar": "ar-SA",
    "fa": "fa-IR",
    "hi": "hi-IN",
    "ja": "ja-JP",
    "ko": "ko-KR",
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-tw": "zh-TW",
    "pl": "pl-PL",
    "nl": "nl-NL",
    "kk": "kk-KZ",
    "uz": "uz-UZ",
    "ka": "ka-GE",
    "hy": "hy-AM",
}


def _target_lang_bcp47(target_lang: str) -> str:
    lc = (target_lang or "").strip().lower()
    if not lc:
        return ""
    if lc in _TARGET_LANG_TO_BCP47:
        return _TARGET_LANG_TO_BCP47[lc]
    base = lc.split("-")[0]
    if base in _TARGET_LANG_TO_BCP47:
        return _TARGET_LANG_TO_BCP47[base]
    if "-" in lc and len(base) == 2:
        return f"{base}-{lc.split('-', 1)[1].upper()}"
    return ""


def _ensure_edge_ssml_hook() -> None:
    """Ensure edge_tts uses per-thread xml:lang matching target translation language."""
    global _EDGE_SSML_HOOK_INSTALLED
    if _EDGE_SSML_HOOK_INSTALLED:
        return
    with _EDGE_SSML_HOOK_LOCK:
        if _EDGE_SSML_HOOK_INSTALLED:
            return
        import edge_tts.communicate as _et_comm

        orig_mkssml = _et_comm.mkssml

        def _wrapped_mkssml(tc: Any, escaped_text: Any) -> str:
            ssml = orig_mkssml(tc, escaped_text)
            xml_lang = getattr(_SSML_TL, "xml_lang", "") or ""
            if xml_lang and "xml:lang='en-US'" in ssml:
                ssml = ssml.replace("xml:lang='en-US'", f"xml:lang='{xml_lang}'", 1)
            return ssml

        _et_comm.mkssml = _wrapped_mkssml
        _EDGE_SSML_HOOK_INSTALLED = True


@dataclass(frozen=True)
class TtsVoice:
    id: str  # e.g. "edge:en-US-AvaMultilingualNeural", "sapi5:<token_id>", "onecore:<token_id>"
    engine: str  # "edge" | "onecore" | "sapi5"
    raw_id: str
    name: str
    locale: str
    lang_code: str
    gender: str
    is_multilingual: bool


@dataclass
class SubtitleCue:
    start: float
    end: float
    text: str
    translated: bool = True


class EmptySubtitleSpeech(ValueError):
    """Raised when a subtitle cue contains no speakable characters."""


def format_voice_label(voice: TtsVoice, multilingual_tag: str = "Multilingual") -> str:
    """Build clean concise label for the selected voice."""
    if voice.engine in ("onecore", "sapi5", "sapi32"):
        eng_map = {"onecore": "OneCore", "sapi5": "SAPI5", "sapi32": "SAPI5 32-bit"}
        return f"{voice.name} ({eng_map[voice.engine]})"
    parts = [voice.name]
    extra: list[str] = []
    if voice.locale:
        extra.append(voice.locale)
    if voice.gender:
        extra.append(voice.gender)
    if extra:
        parts.append(f"({', '.join(extra)})")
    return " ".join(parts)


def get_sample_text_for_voice(voice: TtsVoice | None, target_lang: str) -> str:
    """Choose a preview phrase matching the voice's spoken language (or target_lang if multilingual)."""
    samples = {
        "az": "Salam, bu AccessTube proqramında səs yoxlamasıdır.",
        "tr": "Merhaba, bu AccessTube sesli altyazı denemesidir.",
        "ru": "Привет, это проверка голоса для озвучки субтитров в AccessTube.",
        "en": "Hello, this is a voice preview for AccessTube subtitle voiceover.",
        "de": "Hallo, dies ist eine Stimmprobe für die Untertitel-Sprachausgabe in AccessTube.",
        "fr": "Bonjour, ceci est un aperçu vocal pour AccessTube.",
        "es": "Hola, esta es una prueba de voz para subtítulos en AccessTube.",
        "uk": "Привіт, це перевірка голосу для озвучення субтитрів в AccessTube.",
        "ar": "مرحباً، هذه تجربة صوتية لترجمة الفيديو في AccessTube.",
    }
    if voice is not None:
        if voice.is_multilingual:
            lc = (target_lang or "en").split("-")[0].lower()
            return samples.get(lc, samples["en"])
        vlc = (voice.lang_code or "").split("-")[0].lower()
        if vlc in samples:
            return samples[vlc]
    tl = (target_lang or "en").split("-")[0].lower()
    return samples.get(tl, samples["en"])


def group_voices_by_language(
    voices: list[TtsVoice],
    multilingual_label: str = "Multilingual",
) -> tuple[list[tuple[str, str]], dict[str, list[TtsVoice]]]:
    """Group voices by voice-language code cleanly.

    - If multilingual voices exist, "multilingual" is placed FIRST and contains ONLY multilingual voices.
    - Next come az -> tr -> ru, followed by all remaining languages alphabetically.
    """
    grouped: dict[str, list[TtsVoice]] = {}
    for v in voices:
        key = "multilingual" if v.is_multilingual else (v.lang_code or "other").lower()
        grouped.setdefault(key, []).append(v)

    lang_choices: list[tuple[str, str]] = []
    if "multilingual" in grouped:
        lang_choices.append(("multilingual", multilingual_label))

    other_codes = [k for k in grouped if k != "multilingual"]

    def _lang_sort(code: str) -> tuple[int, str]:
        return (_LANG_PRIORITY.get(code, 3), _LANG_NAMES_MAP.get(code, code).lower())

    for code in sorted(other_codes, key=_lang_sort):
        disp = _LANG_NAMES_MAP.get(code, code.upper())
        lang_choices.append((code, disp))

    return lang_choices, grouped


def _edge_short_display_name(short_name: str, friendly: str = "") -> str:
    core = short_name.split("-")[-1]
    core = re.sub(r"MultilingualNeural$", "", core)
    core = re.sub(r"Neural$", "", core)
    return core or friendly or short_name


def _voice_sort_key(v: TtsVoice) -> tuple[int, int, str, int, str]:
    multi_rank = 0 if v.is_multilingual else 1
    lang_rank = _LANG_PRIORITY.get(v.lang_code, 3) if not v.is_multilingual else 0
    eng_rank = {"edge": 0, "onecore": 1, "sapi5": 2, "sapi32": 3}.get(v.engine, 4)
    return (multi_rank, lang_rank, v.lang_code or "zzz", eng_rank, v.name.lower())


def _load_cached_edge_dicts() -> list[dict[str, Any]]:
    if TTS_VOICES_CACHE_FILE.is_file():
        try:
            raw = json.loads(TTS_VOICES_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, list) and raw:
                return [x for x in raw if isinstance(x, dict) and x.get("ShortName")]
        except Exception:
            pass
    return []


def _merge_extra_edge_voices(voices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = {str(v.get("ShortName") or "").strip().lower() for v in voices if v.get("ShortName")}
    merged = list(voices)
    for extra in _FALLBACK_EDGE_VOICES:
        sn = str(extra.get("ShortName") or "").strip().lower()
        if sn and sn not in seen:
            seen.add(sn)
            merged.append(dict(extra))
    return merged


def fetch_and_cache_edge_voices(force_refresh: bool = False) -> list[dict[str, Any]]:
    """Fetch Microsoft Edge Neural voices asynchronously and cache them locally."""
    with _EDGE_CACHE_LOCK:
        if not force_refresh:
            cached = _load_cached_edge_dicts()
            if cached:
                return _merge_extra_edge_voices(cached)
        try:
            import edge_tts

            async def _get() -> list[dict[str, Any]]:
                return await edge_tts.list_voices()

            voices = asyncio.run(_get())
            if isinstance(voices, list) and voices:
                merged = _merge_extra_edge_voices(voices)
                TTS_VOICES_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                TTS_VOICES_CACHE_FILE.write_text(
                    json.dumps(merged, ensure_ascii=False),
                    encoding="utf-8",
                )
                return merged
        except Exception:
            pass
        return _merge_extra_edge_voices(_load_cached_edge_dicts() or list(_FALLBACK_EDGE_VOICES))


def _infer_sapi_lang_code(desc: str, lcid: str) -> tuple[str, str]:
    lang_code = _LCID_TO_LANG.get((lcid or "").strip().lower().lstrip("0"), "")
    if not lang_code:
        dl = (desc or "").lower()
        for kw, lc in (
            ("azerbaijani", "az"),
            ("azərbaycan", "az"),
            ("turkish", "tr"),
            ("türk", "tr"),
            ("russian", "ru"),
            ("рус", "ru"),
            ("english", "en"),
            ("ukrainian", "uk"),
            ("german", "de"),
            ("french", "fr"),
            ("spanish", "es"),
            ("arabic", "ar"),
            ("kazakh", "kk"),
            ("uzbek", "uz"),
            ("tatar", "tt"),
            ("belarusian", "be"),
            ("georgian", "ka"),
            ("armenian", "hy"),
            ("kyrgyz", "ky"),
            ("tajik", "tg"),
            ("bashkir", "other"),
        ):
            if kw in dl:
                lang_code = lc
                break
    if not lang_code:
        lang_code = "other"
    locale = lang_code if lang_code != "other" else (lcid or "local")
    return lang_code, locale


_SAPI32_ENUM_JS = r'''
var args = WScript.Arguments;
var outPath = args(0);
var sp = new ActiveXObject("SAPI.SpVoice");
var toks = sp.GetVoices();
var lines = [];
for (var i = 0; i < toks.Count; i++) {
    var t = toks.Item(i);
    var lang = "", gender = "";
    try { lang = t.GetAttribute("Language"); } catch (e) {}
    try { gender = t.GetAttribute("Gender"); } catch (e) {}
    lines.push(String(t.Id) + "\t" + String(t.GetDescription()) + "\t" + String(lang) + "\t" + String(gender));
}
var stm = new ActiveXObject("ADODB.Stream");
stm.Type = 2;
stm.Charset = "utf-8";
stm.Open();
stm.WriteText(lines.join("\n"));
stm.SaveToFile(outPath, 2);
stm.Close();
'''


def _discover_sapi32_voices_com(seen_ids_lower: set[str], seen_key_tails: set[str]) -> list[TtsVoice]:
    """Enumerate all 32-bit SAPI5 voices (including TokenEnums like RHVoice / ElnurTTS) via SysWOW64 COM."""
    if sys.platform != "win32":
        return []
    cscript32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "SysWOW64" / "cscript.exe"
    if not cscript32.is_file():
        return []
    out: list[TtsVoice] = []
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        with tempfile.TemporaryDirectory(prefix="ytc_sapi32_") as td:
            tdp = Path(td)
            jsp = tdp / "enum32.js"
            outp = tdp / "voices32.txt"
            jsp.write_text(_SAPI32_ENUM_JS, encoding="utf-8")
            subprocess.run(
                [str(cscript32), "//Nologo", "//E:JScript", str(jsp), str(outp)],
                check=True,
                capture_output=True,
                timeout=12,
                creationflags=flags,
            )
            if not outp.is_file():
                return []
            for raw_ln in outp.read_text(encoding="utf-8-sig").splitlines():
                parts = raw_ln.split("\t")
                if not parts or not parts[0].strip():
                    continue
                tok_id = parts[0].strip()
                desc = (parts[1] if len(parts) > 1 else tok_id).strip() or tok_id
                lcid = (parts[2] if len(parts) > 2 else "").strip().lower()
                gender = (parts[3] if len(parts) > 3 else "").strip()
                tl = tok_id.lower()
                if tl in seen_ids_lower:
                    continue
                seen_ids_lower.add(tl)
                seen_key_tails.add(tok_id.rsplit("\\", 1)[-1].lower())
                lang_code, locale = _infer_sapi_lang_code(desc, lcid)
                out.append(
                    TtsVoice(
                        id=f"sapi32:{tok_id}",
                        engine="sapi32",
                        raw_id=tok_id,
                        name=desc,
                        locale=locale,
                        lang_code=lang_code,
                        gender=gender,
                        is_multilingual=False,
                    )
                )
    except Exception:
        pass
    return out


def discover_sapi_voices() -> list[TtsVoice]:
    """Enumerate installed Windows SAPI5 (64-bit & 32-bit) and Windows OneCore voices safely."""
    out: list[TtsVoice] = []
    seen_ids: set[str] = set()
    seen_ids_lower: set[str] = set()
    seen_key_tails: set[str] = set()
    com_inited = False
    try:
        import pythoncom  # type: ignore

        pythoncom.CoInitialize()
        com_inited = True
    except Exception:
        pass

    try:
        import win32com.client  # type: ignore

        def _read_tokens(tokens: Any, engine: str) -> None:
            cnt = int(getattr(tokens, "Count", 0) or 0)
            for i in range(cnt):
                try:
                    tok = tokens.Item(i)
                    tok_id = str(getattr(tok, "Id", "") or "").strip()
                    if not tok_id or tok_id in seen_ids:
                        continue
                    seen_ids.add(tok_id)
                    seen_ids_lower.add(tok_id.lower())
                    seen_key_tails.add(tok_id.rsplit("\\", 1)[-1].lower())
                    desc = str(tok.GetDescription() or tok_id).strip()
                    lcid = ""
                    gender = ""
                    try:
                        lcid = str(tok.GetAttribute("Language") or "").strip().lower()
                    except Exception:
                        pass
                    try:
                        gender = str(tok.GetAttribute("Gender") or "").strip()
                    except Exception:
                        pass
                    lang_code, locale = _infer_sapi_lang_code(desc, lcid)
                    out.append(
                        TtsVoice(
                            id=f"{engine}:{tok_id}",
                            engine=engine,
                            raw_id=tok_id,
                            name=desc,
                            locale=locale,
                            lang_code=lang_code,
                            gender=gender,
                            is_multilingual=False,
                        )
                    )
                except Exception:
                    continue

        try:
            sp = win32com.client.Dispatch("SAPI.SpVoice")
            _read_tokens(sp.GetVoices(), "sapi5")
        except Exception:
            pass

        try:
            cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
            cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
            _read_tokens(cat.EnumerateTokens(), "onecore")
        except Exception:
            pass
    except Exception:
        pass
    finally:
        if com_inited:
            try:
                import pythoncom  # type: ignore

                pythoncom.CoUninitialize()
            except Exception:
                pass

    # Discover all 32-bit-only SAPI5 voices (Tokens + TokenEnums such as RHVoice / ElnurTTS).
    if sys.platform == "win32":
        out.extend(_discover_sapi32_voices_com(seen_ids_lower, seen_key_tails))
        try:
            import winreg

            for hive, hive_prefix in (
                (winreg.HKEY_LOCAL_MACHINE, "HKEY_LOCAL_MACHINE"),
                (winreg.HKEY_CURRENT_USER, "HKEY_CURRENT_USER"),
            ):
                try:
                    with winreg.OpenKey(
                        hive,
                        r"SOFTWARE\Microsoft\Speech\Voices\Tokens",
                        0,
                        winreg.KEY_READ | winreg.KEY_WOW64_32KEY,
                    ) as root_k:
                        cnt = winreg.QueryInfoKey(root_k)[0]
                        for i in range(cnt):
                            sub = winreg.EnumKey(root_k, i)
                            tok_id = f"{hive_prefix}\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\{sub}"
                            if sub.lower() in seen_key_tails or tok_id.lower() in seen_ids_lower:
                                continue
                            with winreg.OpenKey(root_k, sub) as sk:
                                try:
                                    desc, _ = winreg.QueryValueEx(sk, "")
                                except OSError:
                                    desc = sub
                                lcid = ""
                                gender = ""
                                try:
                                    with winreg.OpenKey(sk, "Attributes") as ak:
                                        try:
                                            name_attr, _ = winreg.QueryValueEx(ak, "Name")
                                            if name_attr and not desc:
                                                desc = str(name_attr)
                                        except OSError:
                                            pass
                                        try:
                                            lcid_val, _ = winreg.QueryValueEx(ak, "Language")
                                            lcid = str(lcid_val or "").strip().lower()
                                        except OSError:
                                            pass
                                        try:
                                            gen_val, _ = winreg.QueryValueEx(ak, "Gender")
                                            gender = str(gen_val or "").strip()
                                        except OSError:
                                            pass
                                except OSError:
                                    pass
                                tok_id = f"{hive_prefix}\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\{sub}"
                                seen_ids_lower.add(tok_id.lower())
                                seen_key_tails.add(sub.lower())
                                desc_str = str(desc or sub).strip()
                                lang_code, locale = _infer_sapi_lang_code(desc_str, lcid)
                                out.append(
                                    TtsVoice(
                                        id=f"sapi32:{tok_id}",
                                        engine="sapi32",
                                        raw_id=tok_id,
                                        name=desc_str,
                                        locale=locale,
                                        lang_code=lang_code,
                                        gender=gender,
                                        is_multilingual=False,
                                    )
                                )
                except OSError:
                    continue
        except Exception:
            pass
    return out


def discover_voices(engine_filter: str = "edge", force_refresh_edge: bool = False) -> list[TtsVoice]:
    """Return sorted voice list for the selected engine ('edge' or 'sapi', or 'all' for tests)."""
    flt = (engine_filter or "edge").lower()
    voices: list[TtsVoice] = []

    if flt in ("edge", "all"):
        raw_edge = fetch_and_cache_edge_voices(force_refresh=force_refresh_edge)
        for item in raw_edge:
            short = str(item.get("ShortName") or "").strip()
            if not short:
                continue
            locale = str(item.get("Locale") or "").strip()
            lang_code = locale.split("-")[0].lower() if locale else ""
            gender = str(item.get("Gender") or "").strip()
            friendly = str(item.get("FriendlyName") or short).strip()
            is_multi = "multilingual" in short.lower() or "multilingual" in friendly.lower()
            voices.append(
                TtsVoice(
                    id=f"edge:{short}",
                    engine="edge",
                    raw_id=short,
                    name=_edge_short_display_name(short, friendly),
                    locale=locale or "en-US",
                    lang_code=lang_code,
                    gender=gender,
                    is_multilingual=is_multi,
                )
            )

    if flt in ("sapi", "sapi5", "sapi32", "onecore", "all"):
        voices.extend(discover_sapi_voices())

    voices.sort(key=_voice_sort_key)
    return voices


def get_audio_duration_seconds(path: Path, fallback_text: str = "") -> float:
    """Estimate duration of WAV or MP3 audio file in seconds without external binaries."""
    try:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 22050
                return max(0.25, frames / float(rate))
        data = path.read_bytes()
        if len(data) >= 128:
            dur = _estimate_mp3_duration(data)
            if dur > 0.1:
                return dur
    except Exception:
        pass
    return max(0.8, len(fallback_text) * 0.065)


def _estimate_mp3_duration(data: bytes) -> float:
    offset = 0
    if len(data) >= 10 and data[:3] == b"ID3":
        size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        offset = 10 + size

    mpeg1_br = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
    mpeg2_br = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)
    sr_v1 = (44100, 48000, 32000, 0)
    sr_v2 = (22050, 24000, 16000, 0)
    sr_v25 = (11025, 12000, 8000, 0)

    total_sec = 0.0
    n = len(data)
    pos = offset
    frames = 0
    while pos + 4 <= n:
        b0, b1, b2 = data[pos], data[pos + 1], data[pos + 2]
        if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
            pos += 1
            continue
        ver_id = (b1 >> 3) & 0x03
        layer = (b1 >> 1) & 0x03
        br_idx = (b2 >> 4) & 0x0F
        sr_idx = (b2 >> 2) & 0x03
        pad = (b2 >> 1) & 0x01
        if ver_id == 1 or layer != 1 or br_idx in (0, 15) or sr_idx == 3:
            pos += 1
            continue
        if ver_id == 3:
            br = mpeg1_br[br_idx] * 1000
            sr = sr_v1[sr_idx]
            samples = 1152
            fl = int(144 * br / sr) + pad
        else:
            br = mpeg2_br[br_idx] * 1000
            sr = sr_v2[sr_idx] if ver_id == 2 else sr_v25[sr_idx]
            samples = 576
            fl = int(72 * br / sr) + pad
        if fl < 4:
            pos += 1
            continue
        total_sec += samples / float(sr)
        frames += 1
        pos += fl
    return total_sec if frames >= 2 else (max(0.25, len(data) / 6000.0))


def _clean_speakable_text(text: str) -> str:
    txt = re.sub(r"\[(?:music|музыка|müzik|applause|аплодисменты|laughter|♪♪♪|[^\]]{1,25})\]", " ", text or "", flags=re.I)
    txt = re.sub(r"[♪♫]+", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if not any(ch.isalnum() for ch in txt):
        return ""
    return txt


def synthesize_cue_to_file(
    text: str,
    voice_id: str,
    out_dir: Path,
    stem: str,
    rate_pct: int = 0,
    target_lang: str = "",
    proxy_url: str = "",
) -> Path:
    """Synthesize text using selected Microsoft Neural or SAPI5/OneCore voice to an audio file."""
    clean = _clean_speakable_text(text)
    if not clean:
        raise EmptySubtitleSpeech("No speakable text")

    vid = (voice_id or "").strip() or "edge:en-US-AvaMultilingualNeural"
    if ":" in vid:
        engine, raw_id = vid.split(":", 1)
    else:
        engine, raw_id = "edge", vid

    rate_clamped = max(-50, min(100, int(rate_pct)))

    if engine == "edge":
        import edge_tts

        _ensure_edge_ssml_hook()
        out_path = out_dir / f"{stem}.mp3"
        rate_str = f"{rate_clamped:+d}%"
        bcp47 = _target_lang_bcp47(target_lang)
        eff_proxy = (proxy_url or "").strip() or None

        async def _run(use_voice: str) -> None:
            kw = {"proxy": eff_proxy} if eff_proxy else {}
            comm = edge_tts.Communicate(clean, use_voice, rate=rate_str, **kw)
            await comm.save(str(out_path))

        attempts: list[tuple[str, str]] = [(raw_id, bcp47)]
        if bcp47:
            attempts.append((raw_id, ""))
        if "multilingual" in raw_id.lower() and raw_id != "en-US-AvaMultilingualNeural":
            attempts.append(("en-US-AvaMultilingualNeural", bcp47 or ""))

        last_exc: Exception | None = None
        for idx_att, (cand_voice, cand_lang) in enumerate(attempts):
            try:
                _SSML_TL.xml_lang = cand_lang
                asyncio.run(_run(cand_voice))
                if out_path.is_file() and out_path.stat().st_size >= 64:
                    return out_path
            except Exception as exc:
                last_exc = exc
                if idx_att + 1 < len(attempts):
                    time.sleep(0.2)
            finally:
                _SSML_TL.xml_lang = ""

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Empty audio received from Microsoft Neural")

    if engine == "sapi32":
        out_path = out_dir / f"{stem}.wav"
        sapi_rate = max(-10, round(rate_clamped / 5)) if rate_clamped < 0 else min(10, round(rate_clamped / 10))
        _synthesize_sapi32_wav(clean, raw_id, out_path, sapi_rate=int(sapi_rate))
        return out_path

    # Windows SAPI5 (64-bit) or OneCore offline synthesis to WAV via SpFileStream
    out_path = out_dir / f"{stem}.wav"
    com_inited = False
    try:
        import pythoncom  # type: ignore

        pythoncom.CoInitialize()
        com_inited = True
    except Exception:
        pass

    fs = None
    try:
        import win32com.client  # type: ignore

        sp = win32com.client.Dispatch("SAPI.SpVoice")
        selected_tok = None
        if engine == "onecore":
            cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
            cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
            toks = cat.EnumerateTokens()
            for i in range(int(toks.Count)):
                t = toks.Item(i)
                if str(t.Id) == raw_id:
                    selected_tok = t
                    break
        else:
            toks = sp.GetVoices()
            for i in range(int(toks.Count)):
                t = toks.Item(i)
                if str(t.Id) == raw_id:
                    selected_tok = t
                    break
        if selected_tok is not None:
            sp.Voice = selected_tok

        if rate_clamped < 0:
            sapi_rate = max(-10, round(rate_clamped / 5))
        else:
            sapi_rate = min(10, round(rate_clamped / 10))
        sp.Rate = int(sapi_rate)
        sp.Volume = 100

        fs = win32com.client.Dispatch("SAPI.SpFileStream")
        fs.Open(str(out_path), 3, False)
        sp.AudioOutputStream = fs
        sp.Speak(clean)
        fs.Close()
        fs = None
        if not out_path.is_file() or out_path.stat().st_size < 64:
            raise RuntimeError("Empty WAV produced by SAPI5/OneCore")
        return out_path
    finally:
        if fs is not None:
            try:
                fs.Close()
            except Exception:
                pass
        if com_inited:
            try:
                import pythoncom  # type: ignore

                pythoncom.CoUninitialize()
            except Exception:
                pass


_SAPI32_JS = r'''
var args = WScript.Arguments;
var tokenId = args(0);
var rateVal = parseInt(args(1), 10);
var txtPath = args(2);
var wavPath = args(3);

var stm = new ActiveXObject("ADODB.Stream");
stm.Type = 2;
stm.Charset = "utf-8";
stm.Open();
stm.LoadFromFile(txtPath);
var text = stm.ReadText();
stm.Close();

var sp = new ActiveXObject("SAPI.SpVoice");
var toks = sp.GetVoices();
var picked = null;
var want = tokenId.toLowerCase();
for (var i = 0; i < toks.Count; i++) {
    var t = toks.Item(i);
    if (String(t.Id).toLowerCase() === want) {
        picked = t;
        break;
    }
}
if (picked === null) {
    var tail = want.split("\\").pop();
    for (var j = 0; j < toks.Count; j++) {
        var t2 = toks.Item(j);
        if (String(t2.Id).toLowerCase().slice(-tail.length) === tail) {
            picked = t2;
            break;
        }
    }
}
if (picked !== null) sp.Voice = picked;
sp.Rate = rateVal;
sp.Volume = 100;

var fs = new ActiveXObject("SAPI.SpFileStream");
fs.Open(wavPath, 3, false);
sp.AudioOutputStream = fs;
sp.Speak(text, 0);
fs.Close();
'''


def _synthesize_sapi32_wav(text: str, raw_id: str, out_wav: Path, sapi_rate: int = 0) -> None:
    """Synthesize a 32-bit-only SAPI5 voice via Windows SysWOW64 32-bit cscript host."""
    cscript32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "SysWOW64" / "cscript.exe"
    if not cscript32.is_file():
        raise RuntimeError("32-bit Windows Script Host (SysWOW64/cscript.exe) not found.")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    js_path = out_wav.parent / "_sapi32_helper.js"
    if not js_path.is_file():
        js_path.write_text(_SAPI32_JS, encoding="utf-8")
    txt_path = out_wav.with_suffix(".txt")
    txt_path.write_text(text, encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            [str(cscript32), "//Nologo", "//E:JScript", str(js_path), raw_id, str(sapi_rate), str(txt_path), str(out_wav)],
            check=True,
            capture_output=True,
            timeout=20,
            creationflags=flags,
        )
        if not out_wav.is_file() or out_wav.stat().st_size < 64:
            raise RuntimeError("Empty WAV produced by 32-bit SAPI5 voice.")
    finally:
        txt_path.unlink(missing_ok=True)


def _mci_send(cmd: str) -> str:
    winmm = ctypes.windll.winmm
    buf = ctypes.create_unicode_buffer(512)
    err = winmm.mciSendStringW(cmd, buf, 512, 0)
    if err:
        ebuf = ctypes.create_unicode_buffer(256)
        winmm.mciGetErrorStringW(err, ebuf, 256)
        raise RuntimeError(f"MCI {err}: {ebuf.value}")
    return buf.value.strip()


def play_audio_clip_blocking(path: Path, volume: int = 100) -> None:
    """Play a synthesized MP3 or WAV clip reliably on Windows using winmm MCI (winsound fallback)."""
    vol = max(0, min(1000, int(volume) * 10))
    if sys.platform == "win32":
        alias = f"ytc_prev_{uuid.uuid4().hex[:8]}"
        try:
            _mci_send(f'open "{path}" type mpegvideo alias {alias}')
            try:
                _mci_send(f"setaudio {alias} volume to {vol}")
            except Exception:
                pass
            _mci_send(f"play {alias} wait")
            return
        except Exception:
            if path.suffix.lower() == ".wav":
                import winsound

                winsound.PlaySound(str(path), winsound.SND_FILENAME)
                return
            raise
        finally:
            try:
                _mci_send(f"close {alias}")
            except Exception:
                pass


def _stretch_clip_preserve_pitch(clip_path: Path, speed: float) -> Path | None:
    """Time-stretch clip with FFmpeg atempo so speed increases keep natural adult pitch."""
    eff = max(0.50, min(1.55, float(speed)))
    if abs(eff - 1.0) <= 0.04:
        return None
    ffmpeg_bin = find_binary("ffmpeg")
    if not ffmpeg_bin:
        return None
    out_wav = clip_path.with_name(f"{clip_path.stem}_spd{int(round(eff * 100))}.wav")
    if out_wav.is_file() and out_wav.stat().st_size > 128:
        return out_wav
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            [
                str(ffmpeg_bin),
                "-y",
                "-i",
                str(clip_path),
                "-vn",
                "-filter:a",
                f"atempo={eff:.3f}",
                "-acodec",
                "pcm_s16le",
                str(out_wav),
            ],
            check=True,
            capture_output=True,
            timeout=6,
            creationflags=flags,
        )
        if out_wav.is_file() and out_wav.stat().st_size > 128:
            return out_wav
    except Exception:
        try:
            out_wav.unlink(missing_ok=True)
        except Exception:
            pass
    return None


class WinMciClipPlayer:
    """Single-thread Windows Multimedia (winmm MCI) clip player for MP3 and WAV."""

    def __init__(self) -> None:
        self._alias: str | None = None
        self._paused: bool = False

    def close(self) -> None:
        if self._alias:
            try:
                _mci_send(f"stop {self._alias}")
            except Exception:
                pass
            try:
                _mci_send(f"close {self._alias}")
            except Exception:
                pass
            self._alias = None
        self._paused = False

    def stop(self) -> None:
        self.close()

    def play(self, path: Path, volume: int = 100, speed: float = 1.0) -> None:
        self.close()
        alias = f"ytc_tts_{uuid.uuid4().hex[:8]}"
        _mci_send(f'open "{path}" type mpegvideo alias {alias}')
        self._alias = alias
        self._paused = False
        vol_mci = max(0, min(1000, int(volume) * 10))
        try:
            _mci_send(f"setaudio {alias} volume to {vol_mci}")
        except Exception:
            pass
        # Never use MCI 'set speed' because Windows resamples without pitch preservation (child voice).
        _ = speed
        _mci_send(f"play {alias}")

    def is_playing(self) -> bool:
        if not self._alias:
            return False
        try:
            mode = _mci_send(f"status {self._alias} mode").lower()
            if mode == "stopped":
                self.close()
                return False
            return mode in ("playing", "paused")
        except Exception:
            self.close()
            return False

    def pause(self) -> None:
        if self._alias and not self._paused:
            try:
                _mci_send(f"pause {self._alias}")
                self._paused = True
            except Exception:
                pass

    def resume(self) -> None:
        if self._alias and self._paused:
            try:
                _mci_send(f"resume {self._alias}")
                self._paused = False
            except Exception:
                pass


class SubtitleDubController:
    """Real-time synchronized TTS dubbing playback controller with mpv audio ducking and live status."""

    def __init__(
        self,
        config,
        player,
        yt_service,
        on_status: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        self.config = config
        self.player = player
        self.yt = yt_service
        self.on_status = on_status
        self.on_error = on_error
        self.on_finished = on_finished

        self._lock = threading.RLock()
        self._active = False
        self._session_id = 0
        self._stop_event = threading.Event()
        self._tts_mpv = None
        self._cues: list[SubtitleCue] = []
        self._synth_cache: dict[int, tuple[Path, float]] = {}
        self._synth_errors: set[int] = set()
        self._in_flight: set[int] = set()
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._cache_by_video: dict[tuple[str, str], list[SubtitleCue]] = {}
        self._restore_volume: int | None = None
        self._applied_duck_target: int | None = None
        self._is_ducked = False
        self._tts_paused = False
        self._video_ended = False
        self._manual_pause = False
        self._scheduler_thread: threading.Thread | None = None
        self._target_cue_idx = 0

        # Live playback & monitor state
        self._stage = "idle"
        self._video_title = ""
        self._last_error = ""
        self._current_spoken_idx = -1
        self._spoken_count = 0
        self._clip_busy = False
        self._clip_started_at = 0.0
        self._clip_deadline = 0.0
        self._log_lines: list[str] = []

    def is_active(self) -> bool:
        with self._lock:
            return self._active

    def is_finishing_after_video(self) -> bool:
        with self._lock:
            return self._active and self._video_ended

    def notify_video_ended(self) -> bool:
        """Keep reading remaining translated phrases after video ends when auto_fit is disabled."""
        with self._lock:
            if not self._active:
                return False
            auto_fit = bool(self._get_tts_cfg().get("auto_fit", True))
            if auto_fit:
                return False
            self._video_ended = True
            self._manual_pause = False
        self._append_log("Video ended; continuing remaining translation...")
        return True

    def toggle_manual_pause(self) -> bool | None:
        """Pause or resume standalone TTS playback after the video has already ended."""
        with self._lock:
            if not self._active:
                return None
            self._manual_pause = not self._manual_pause
            return self._manual_pause

    def _append_log(self, line: str) -> None:
        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self._log_lines.append(f"[{ts}] {line}")
            if len(self._log_lines) > 80:
                self._log_lines = self._log_lines[-80:]

    def get_status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            cfg = self._get_tts_cfg()
            cues = self._cues
            cur_i = self._current_spoken_idx
            tgt_i = self._target_cue_idx
            show_i = cur_i if 0 <= cur_i < len(cues) else (tgt_i if 0 <= tgt_i < len(cues) else -1)
            cur_txt = cues[show_i].text if 0 <= show_i < len(cues) else ""
            nxt_txt = cues[show_i + 1].text if 0 <= show_i + 1 < len(cues) else ""
            return {
                "active": self._active,
                "stage": self._stage,
                "video_title": self._video_title,
                "target_lang": str(cfg.get("target_lang") or "az"),
                "voice_id": str(cfg.get("voice_id") or ""),
                "total_cues": len(cues),
                "current_cue_idx": (show_i + 1) if show_i >= 0 else 0,
                "spoken_count": self._spoken_count,
                "cached_count": len(self._synth_cache),
                "error_count": len(self._synth_errors),
                "last_error": self._last_error,
                "ducked": self._is_ducked,
                "current_cue_text": cur_txt,
                "next_cue_text": nxt_txt,
                "log_lines": list(self._log_lines[-20:]),
            }

    def _ensure_tts_mpv(self):
        with self._lock:
            if self._tts_mpv is None:
                import mpv

                dev = str(self.config.get("playback", "audio_device", default="auto") or "auto")
                kwargs: dict[str, Any] = {
                    "vid": "no",
                    "ytdl": False,
                    "input_default_bindings": False,
                    "input_vo_keyboard": False,
                    "osc": False,
                    "keep_open": "no",
                    "volume": self._get_tts_volume(),
                    "volume-max": 150,
                    "force_window": "no",
                }
                if dev and dev != "auto":
                    kwargs["audio-device"] = dev
                try:
                    m = mpv.MPV(**kwargs)
                except Exception:
                    kwargs.pop("audio-device", None)
                    m = mpv.MPV(**kwargs)

                @m.event_callback("end-file")
                def _on_clip_end(_ev) -> None:
                    with self._lock:
                        self._clip_busy = False

                self._tts_mpv = m
            return self._tts_mpv

    def _get_tts_cfg(self) -> dict[str, Any]:
        return dict(self.config.get("tts_dub", default={}) or {})

    def _get_tts_volume(self) -> int:
        return max(10, min(150, int(self._get_tts_cfg().get("volume", 100) or 100)))

    def _apply_ducking(self, duck: bool) -> None:
        """Apply a steady video background volume once for the TTS session (never pulsing per phrase)."""
        with self._lock:
            if not self.player:
                return
            if duck:
                if not self._is_ducked:
                    orig = self.player.get_volume()
                    self._restore_volume = orig
                    self._is_ducked = True
                    raw_duck = self._get_tts_cfg().get("duck_volume", 30)
                    target = max(0, min(100, int(30 if raw_duck is None else raw_duck)))
                    if target < orig:
                        self._applied_duck_target = target
                        self.player.set_volume(target)
                    else:
                        self._applied_duck_target = None
            else:
                if self._is_ducked:
                    orig = self._restore_volume
                    applied = self._applied_duck_target
                    self._is_ducked = False
                    self._restore_volume = None
                    self._applied_duck_target = None
                    if orig is not None and applied is not None:
                        # Restore original volume only if user did not adjust volume manually during TTS
                        if self.player.get_volume() == applied:
                            self.player.set_volume(orig)

    def stop(self) -> None:
        with self._lock:
            self._session_id += 1
            was_active = self._active
            self._active = False
            self._stage = "idle"
            self._stop_event.set()
            self._cues = []
            self._synth_cache.clear()
            self._synth_errors.clear()
            self._in_flight.clear()
            self._tts_paused = False
            self._video_ended = False
            self._manual_pause = False
            self._clip_busy = False
            if self._tts_mpv is not None:
                try:
                    self._tts_mpv.command("stop")
                except Exception:
                    pass
            td = self._temp_dir
            self._temp_dir = None
        self._apply_ducking(False)
        if td is not None:
            try:
                td.cleanup()
            except Exception:
                pass
        if was_active:
            self._append_log("Stopped.")
            if self.on_status:
                self.on_status("stopped")

    def shutdown(self) -> None:
        self.stop()
        with self._lock:
            m = self._tts_mpv
            self._tts_mpv = None
        if m is not None:
            try:
                m.terminate()
            except Exception:
                pass

    def start(self, video_url: str, video_id: str = "", video_title: str = "") -> None:
        """Start loading translated subtitles and synchronized TTS dubbing for a video."""
        with self._lock:
            self.stop()
            self._session_id += 1
            sess = self._session_id
            self._active = True
            self._stage = "loading_subtitles"
            self._video_title = video_title or video_url
            self._last_error = ""
            self._current_spoken_idx = -1
            self._spoken_count = 0
            self._target_cue_idx = 0
            self._video_ended = False
            self._manual_pause = False
            self._stop_event = threading.Event()
            self._temp_dir = tempfile.TemporaryDirectory(prefix="ytc_tts_")
            self._log_lines = []

        cfg = self._get_tts_cfg()
        target_lang = str(cfg.get("target_lang") or "az").strip() or "az"
        voice_id = str(cfg.get("voice_id") or "edge:en-US-AvaMultilingualNeural")
        self._append_log(f"Started: lang={target_lang}, voice={voice_id}")
        if self.on_status:
            self.on_status("loading_subtitles")

        def _load_worker() -> None:
            try:
                cache_key = (video_id or video_url, target_lang)
                cached_cues = self._cache_by_video.get(cache_key)
                needs_tr = False
                tgt = target_lang
                if cached_cues is not None and all(c.translated for c in cached_cues):
                    cues = [SubtitleCue(c.start, c.end, c.text, True) for c in cached_cues]
                else:
                    def _on_yt_stage(st: str) -> None:
                        with self._lock:
                            if self._session_id != sess or not self._active or self._stage == st:
                                return
                            self._stage = st
                        self._append_log(f"Stage: {st}")
                        if self.on_status:
                            self.on_status(st)

                    raw_cues, needs_tr, tgt = self.yt.fetch_raw_timed_subtitles(
                        video_url,
                        target_lang,
                        on_stage=_on_yt_stage,
                    )
                    cues = [
                        SubtitleCue(float(c["start"]), float(c["end"]), str(c["text"]), not needs_tr)
                        for c in raw_cues
                        if _clean_speakable_text(str(c.get("text") or ""))
                    ]
                if not cues:
                    with self._lock:
                        if self._session_id != sess or not self._active:
                            return
                        self._active = False
                        self._stage = "no_subtitles"
                    self._append_log("No subtitles available for this video.")
                    if self.on_status:
                        self.on_status("no_subtitles")
                    return

                with self._lock:
                    if self._session_id != sess or not self._active:
                        return
                    self._cues = cues
                    cur_pos = self.player.get_position() if self.player else 0.0
                    first_idx = next((i for i, c in enumerate(cues) if c.end > cur_pos), 0)
                    self._target_cue_idx = first_idx
                    out_dir = Path(self._temp_dir.name) if self._temp_dir else None

                # Fast startup translation: translate ONLY first ~5 cues around current position immediately!
                if needs_tr:
                    with self._lock:
                        self._stage = "translating"
                    self._append_log(f"Loaded {len(cues)} subtitles; translating starting at #{first_idx + 1}...")
                    if self.on_status:
                        self.on_status("translating")
                    w_end = min(len(cues), first_idx + 5)
                    tr_texts = self.yt.translate_cue_texts([c.text for c in cues[first_idx:w_end]], tgt)
                    with self._lock:
                        if self._session_id != sess or not self._active:
                            return
                        for off, txt in enumerate(tr_texts):
                            cues[first_idx + off].text = txt
                            cues[first_idx + off].translated = True

                    def _bg_translate() -> None:
                        stop_ev = self._stop_event
                        order = list(range(w_end, len(cues), 20)) + list(range(0, first_idx, 20))
                        for b_start in order:
                            if stop_ev.is_set():
                                return
                            b_end = min(len(cues) if b_start >= w_end else first_idx, b_start + 20)
                            if b_start >= b_end:
                                continue
                            src_batch = [c.text for c in cues[b_start:b_end] if not c.translated]
                            if not src_batch:
                                continue
                            try:
                                tr_batch = self.yt.translate_cue_texts(src_batch, tgt)
                            except Exception:
                                tr_batch = src_batch
                            with self._lock:
                                if self._session_id != sess or not self._active:
                                    return
                                bi = 0
                                for idx_i in range(b_start, b_end):
                                    if not cues[idx_i].translated:
                                        if bi < len(tr_batch) and tr_batch[bi]:
                                            cues[idx_i].text = tr_batch[bi]
                                        cues[idx_i].translated = True
                                        bi += 1
                        with self._lock:
                            if self._session_id == sess and cues and all(c.translated for c in cues):
                                self._cache_by_video[cache_key] = [SubtitleCue(c.start, c.end, c.text, True) for c in cues]

                    threading.Thread(target=_bg_translate, daemon=True).start()
                elif all(c.translated for c in cues):
                    self._cache_by_video[cache_key] = [SubtitleCue(c.start, c.end, c.text, True) for c in cues]

                with self._lock:
                    if self._session_id != sess or not self._active:
                        return
                    self._stage = "synthesizing"
                    cur_pos = self.player.get_position() if self.player else 0.0
                    first_idx = next((i for i, c in enumerate(cues) if c.end > cur_pos and c.translated), first_idx)
                    self._target_cue_idx = first_idx

                self._append_log(f"Synthesizing cue #{first_idx + 1} of {len(cues)}...")
                if self.on_status:
                    self.on_status("synthesizing")

                if out_dir is not None and cues[first_idx].translated:
                    rate_pct = int(cfg.get("rate", 10) or 0)

                    def _prep_idx(ci: int) -> None:
                        if not (0 <= ci < len(cues)) or not cues[ci].translated:
                            return
                        try:
                            p = synthesize_cue_to_file(
                                cues[ci].text,
                                voice_id=voice_id,
                                out_dir=out_dir,
                                stem=f"cue_{sess}_{ci}",
                                rate_pct=rate_pct,
                                target_lang=tgt,
                                proxy_url=build_proxy_url(self.config),
                            )
                            dur = get_audio_duration_seconds(p, cues[ci].text)
                            with self._lock:
                                if self._session_id == sess and self._active:
                                    self._synth_cache[ci] = (p, dur)
                        except EmptySubtitleSpeech:
                            with self._lock:
                                self._synth_errors.add(ci)
                        except Exception as exc:
                            with self._lock:
                                self._synth_errors.add(ci)
                                self._last_error = str(exc)
                            self._append_log(f"Cue #{ci + 1} synth warning: {exc}")

                    prep_threads = [
                        threading.Thread(target=_prep_idx, args=(ci,), daemon=True)
                        for ci in range(first_idx, min(len(cues), first_idx + 2))
                        if cues[ci].translated
                    ]
                    for th in prep_threads:
                        th.start()
                    for th in prep_threads:
                        th.join(timeout=12.0)

                with self._lock:
                    if self._session_id != sess or not self._active:
                        return
                    self._stage = "playing"
                self._append_log("Synchronized voiceover active.")
                if self.on_status:
                    self.on_status("ready")
                self._launch_playback_workers(sess)
            except Exception as exc:
                with self._lock:
                    if self._session_id != sess or not self._active:
                        return
                    self._active = False
                    self._stage = "error"
                    self._last_error = str(exc)
                self._append_log(f"Error: {exc}")
                if self.on_error:
                    self.on_error(str(exc))

        threading.Thread(target=_load_worker, daemon=True).start()

    def _synthesize_one_index(self, sess: int, idx: int) -> None:
        with self._lock:
            if (
                self._session_id != sess
                or not self._active
                or self._temp_dir is None
                or idx in self._synth_cache
                or idx in self._synth_errors
                or idx in self._in_flight
                or not (0 <= idx < len(self._cues))
            ):
                return
            self._in_flight.add(idx)
            cue = self._cues[idx]
            out_dir = Path(self._temp_dir.name)
            cfg = self._get_tts_cfg()
            voice_id = str(cfg.get("voice_id") or "edge:en-US-AvaMultilingualNeural")
            target_lang = str(cfg.get("target_lang") or "az").strip() or "az"
            rate_pct = int(cfg.get("rate", 10) or 0)

        try:
            p = synthesize_cue_to_file(
                cue.text,
                voice_id=voice_id,
                out_dir=out_dir,
                stem=f"cue_{sess}_{idx}",
                rate_pct=rate_pct,
                target_lang=target_lang,
                proxy_url=build_proxy_url(self.config),
            )
            dur = get_audio_duration_seconds(p, cue.text)
            with self._lock:
                if self._session_id == sess and self._active:
                    self._synth_cache[idx] = (p, dur)
        except EmptySubtitleSpeech:
            with self._lock:
                self._synth_errors.add(idx)
        except Exception as exc:
            with self._lock:
                self._synth_errors.add(idx)
                self._last_error = str(exc)
            self._append_log(f"Cue #{idx + 1} error: {exc}")
        finally:
            with self._lock:
                self._in_flight.discard(idx)

    def _is_clip_currently_playing(self, m) -> bool:
        with self._lock:
            if not self._clip_busy:
                return False
            now = time.monotonic()
            if now >= self._clip_deadline:
                self._clip_busy = False
                return False
            # Allow 0.35s startup window after m.play() before inspecting core_idle
            if now - self._clip_started_at < 0.35:
                return True
        try:
            if bool(getattr(m, "core_idle", False)):
                with self._lock:
                    self._clip_busy = False
                return False
        except Exception:
            pass
        return True

    def _launch_playback_workers(self, sess: int) -> None:
        stop_ev = self._stop_event

        def _prefetch_loop() -> None:
            while not stop_ev.is_set():
                with self._lock:
                    if self._session_id != sess or not self._active or self._temp_dir is None:
                        return
                    cues = self._cues
                    cur_idx = max(0, self._target_cue_idx)
                    eng = str(self._get_tts_cfg().get("voice_id") or "")
                    need = [
                        i
                        for i in range(cur_idx, min(len(cues), cur_idx + 8))
                        if cues[i].translated
                        and i not in self._synth_cache
                        and i not in self._synth_errors
                        and i not in self._in_flight
                    ]
                if not need:
                    stop_ev.wait(0.1)
                    continue
                if eng.startswith("edge:") and len(need) > 1:
                    threads = [
                        threading.Thread(target=self._synthesize_one_index, args=(sess, i), daemon=True)
                        for i in need[:2]
                    ]
                    for th in threads:
                        th.start()
                    for th in threads:
                        th.join(timeout=12.0)
                else:
                    self._synthesize_one_index(sess, need[0])

        def _scheduler_loop() -> None:
            spoken: set[int] = set()
            prev_pos = self.player.get_position() if self.player else 0.0
            mci_player = WinMciClipPlayer()
            finished_cleanly = False
            try:
                if self.player and self.player.has_media():
                    self._apply_ducking(True)
                while not stop_ev.is_set():
                    with self._lock:
                        if self._session_id != sess or not self._active:
                            break
                        cues = self._cues
                        video_ended = self._video_ended
                        manual_pause = self._manual_pause
                        synth_errs = set(self._synth_errors)

                    has_media = bool(self.player and self.player.has_media())
                    if not cues or (not has_media and not video_ended):
                        stop_ev.wait(0.1)
                        continue

                    if has_media and not self._is_ducked:
                        self._apply_ducking(True)

                    paused = self.player.is_paused() if has_media else manual_pause
                    if paused != self._tts_paused:
                        self._tts_paused = paused
                        if paused:
                            mci_player.pause()
                        else:
                            mci_player.resume()

                    if paused:
                        stop_ev.wait(0.08)
                        continue

                    auto_fit = bool(self._get_tts_cfg().get("auto_fit", True))
                    pos = self.player.get_position() if has_media else (cues[-1].end + 1.0)
                    if has_media and not video_ended:
                        # Detect explicit user seeking forward or backward
                        if abs(pos - prev_pos) > 1.8 or pos + 0.5 < prev_pos:
                            mci_player.stop()
                            with self._lock:
                                self._clip_busy = False
                            spoken = {i for i, c in enumerate(cues) if c.end <= pos}
                            self._append_log(f"Seek -> {pos:.1f}s")
                        prev_pos = pos

                    clip_active = mci_player.is_playing()
                    if not clip_active:
                        with self._lock:
                            self._clip_busy = False

                    play_idx = None
                    if auto_fit:
                        first_future_idx = next((i for i, c in enumerate(cues) if c.end > pos and i not in spoken), len(cues))
                        with self._lock:
                            self._target_cue_idx = first_future_idx
                        if not clip_active:
                            for i in range(max(0, first_future_idx - 1), len(cues)):
                                c = cues[i]
                                if i in spoken:
                                    continue
                                if c.start <= pos + 0.15 and pos <= max(c.end, c.start + 1.5):
                                    play_idx = i
                                    break
                                if c.start > pos + 0.15:
                                    break
                    else:
                        # Unhurried LingvoTube mode: read every cue sequentially without skipping,
                        # and finish remaining phrases even after the video has ended.
                        for err_i in synth_errs:
                            spoken.add(err_i)
                        first_unspoken = next((i for i in range(len(cues)) if i not in spoken), len(cues))
                        with self._lock:
                            self._target_cue_idx = first_unspoken
                        if video_ended:
                            if first_unspoken >= len(cues):
                                if not clip_active:
                                    finished_cleanly = True
                                    break
                            elif not clip_active:
                                play_idx = first_unspoken
                        elif not clip_active and first_unspoken < len(cues):
                            if cues[first_unspoken].start <= pos + 0.15:
                                play_idx = first_unspoken

                    if play_idx is not None:
                        with self._lock:
                            self._target_cue_idx = play_idx
                        ready = self._synth_cache.get(play_idx)
                        if ready is not None:
                            clip_path, clip_dur = ready
                            spoken.add(play_idx)
                            cfg = self._get_tts_cfg()
                            next_start = cues[play_idx + 1].start if (play_idx + 1 < len(cues)) else cues[play_idx].end + 3.0
                            avail = max(0.6, next_start - pos)
                            main_speed = self.player.get_speed() if (self.player and has_media) else float(self.config.get("playback", "speed", default=1.0) or 1.0)
                            eff_speed = main_speed
                            if auto_fit and clip_dur > avail:
                                eff_speed = min(1.50, max(main_speed, clip_dur / avail))
                            play_path = clip_path
                            if abs(eff_speed - 1.0) > 0.04:
                                stretched = _stretch_clip_preserve_pitch(clip_path, eff_speed)
                                if stretched is not None:
                                    play_path = stretched
                                else:
                                    eff_speed = 1.0
                            try:
                                with self._lock:
                                    self._clip_busy = True
                                    self._clip_started_at = time.monotonic()
                                    self._clip_deadline = self._clip_started_at + max(0.8, (clip_dur / eff_speed) + 0.6)
                                    self._current_spoken_idx = play_idx
                                    self._spoken_count += 1
                                mci_player.play(play_path, volume=self._get_tts_volume())
                            except Exception as exc:
                                with self._lock:
                                    self._clip_busy = False
                                    self._last_error = str(exc)
                                self._append_log(f"Play error: {exc}")
                    stop_ev.wait(0.05)
            finally:
                mci_player.close()
                self._apply_ducking(False)

            if finished_cleanly:
                with self._lock:
                    if self._session_id == sess and self._active:
                        self._active = False
                        self._stage = "idle"
                        self._video_ended = False
                        self._manual_pause = False
                        self._stop_event.set()
                        td = self._temp_dir
                        self._temp_dir = None
                    else:
                        td = None
                if td is not None:
                    try:
                        td.cleanup()
                    except Exception:
                        pass
                self._append_log("Finished all translated phrases.")
                if self.on_status:
                    self.on_status("stopped")
                if self.on_finished:
                    self.on_finished()

        threading.Thread(target=_prefetch_loop, daemon=True).start()
        self._scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
        self._scheduler_thread.start()
