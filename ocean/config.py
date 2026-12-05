"""OCEAN settings + paths. Everything runtime lives in %USERPROFILE%\\.ocean (outside OneDrive)."""
import json
import os
import sys
import threading
from pathlib import Path

HOME = Path.home()
DATA_DIR = HOME / ".ocean"
_OLD_DIR = HOME / ".friday"                # renamed from FRIDAY: move the old settings/memories/face data once
if _OLD_DIR.exists() and not DATA_DIR.exists():
    try:
        _OLD_DIR.rename(DATA_DIR)
    except OSError:
        import shutil as _sh
        _sh.copytree(_OLD_DIR, DATA_DIR)
DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "models3d").mkdir(exist_ok=True)
(DATA_DIR / "face").mkdir(exist_ok=True)
(DATA_DIR / "mp").mkdir(exist_ok=True)
(DATA_DIR / "logs").mkdir(exist_ok=True)

CONFIG_PATH = DATA_DIR / "config.json"
MEMORY_PATH = DATA_DIR / "memory.json"
INDEX_DB = DATA_DIR / "files.db"


def resource_dir() -> Path:
    """Folder that holds ui/ (works for source runs and PyInstaller builds)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


DEFAULTS = {
    # no key in the source any more (5 Dec 2026 hardening): it lives encrypted in ~/.ocean/config.json
    "api_key": "",
    "user_name": "Boss",
    "owner_name": "",          # real name for email/letter sign-offs
    "owner_profile": "",       # one line about the owner (skills, channels) for proposals / gigs
    # Gemini Live native-audio voices: Charon (deep, calm), Orus, Fenrir, Puck, Kore, Aoede...
    "voice": "Kore",          # OCEAN is female: Kore / Aoede / Leda / Zephyr / Despina / Callirrhoe
    "live_model": "",          # empty = auto-pick best native-audio model from the account
    "text_model": "gemini-3.8-flash",
    "code_model": "gemini-3.8-flash",   # hooks / scripts (quality over speed)
    "vision_model": "gemini-3.8-flash",
    "fallback_tts_voice": "en-US-AvaNeural",   # free Microsoft neural voice for fallback mode
    "half_duplex": True,       # mute mic while OCEAN talks (laptop speakers = echo). Turn off with headphones.
    "mic_on_start": True,
    "security_watch": True,   # background defensive watch (security.py)
    "security_interval_min": 20,
    "wake_word": False,        # owner 5 Dec 2026: OFF - she listens all the time (wake word missed his commands)         # Alexa-style: sleep until "Ocean" / "Hey Ocean"
    "voice_id": True,          # only the enrolled owner voice wakes / talks to OCEAN
    "wake_conf": 0.80,
    "noise_cancel": True,      # light noise gate + auto gain on the mic (audio.Denoiser)
    "wake_window": 0,          # 0 = after "Ocean" she keeps listening (owner removed the 2-minute limit)
    "language_hint": "Hinglish (Hindi + English mix). Reply in the language the user speaks.",
    "screen_fps": 1.0,
    "index_drives": [],        # extra roots to index, e.g. ["D:\\"]; home folder is always indexed
    "youtube_channel_url": "",
    "blender_path": "",
    "vlc_path": "",
    "hotkey": "ctrl+alt+f",
    "face_lock": False,        # turned on automatically after the first Face ID enrolment
    "face_pin": "",
    "email_address": "",
    "email_app_password": "",   # Gmail: myaccount.google.com/apppasswords (needs 2-step verification)
}

_lock = threading.Lock()

# Secrets are stored encrypted with Windows DPAPI (bound to this Windows account on this laptop): a copied / stolen
# config.json is useless on any other PC or account. (owner, 5 Dec 2026: "koi bhi hack na kar paye")
SECRET_KEYS = ("api_key", "email_app_password", "telegram_token", "remote_devices", "remote_relay", "face_pin",
               "face_pin_hash")
_ENC = "dpapi:"


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(dst)):   # 0x1 = UI_FORBIDDEN
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)


def _seal(v):
    import base64
    if v in ("", None, {}, []) or os.name != "nt":
        return v
    try:
        return _ENC + base64.b64encode(_dpapi(json.dumps(v).encode("utf-8"), True)).decode()
    except Exception:
        return v


def _open(v):
    import base64
    if isinstance(v, str) and v.startswith(_ENC):
        try:
            return json.loads(_dpapi(base64.b64decode(v[len(_ENC):]), False).decode("utf-8"))
        except Exception:
            return ""                       # sealed on another PC / account: unusable here
    return v


def load() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            cfg.update({k: _open(v) for k, v in json.loads(CONFIG_PATH.read_text(encoding="utf-8")).items()})
        except Exception:
            pass
    for old in ("jarvis_voice", "jarvis_wake_conf", "persona", "wake_strict", "wake_max_listen", "wake_window"):
        cfg.pop(old, None)                         # JARVIS removed (4 Dec 2026) + old one-command wake mode
    sd = cfg.get("source_dir") or ""               # project folder renamed FRIDAY -> OCEAN
    if sd and not Path(sd).exists() and Path(sd.replace(r"\FRIDAY", r"\OCEAN")).exists():
        cfg["source_dir"] = sd.replace(r"\FRIDAY", r"\OCEAN")
    if not cfg["api_key"]:
        cfg["api_key"] = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    return cfg


CFG = load()


def save(**changes):
    with _lock:
        CFG.update(changes)
        out = {k: (_seal(v) if k in SECRET_KEYS else v) for k, v in CFG.items()}
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_PATH)                    # atomic: a crash never leaves a half-written config


def find_blender() -> str:
    if CFG.get("blender_path") and Path(CFG["blender_path"]).exists():
        return CFG["blender_path"]
    base = Path(r"C:\Program Files\Blender Foundation")
    if base.exists():
        for d in sorted(base.iterdir(), reverse=True):
            exe = d / "blender.exe"
            if exe.exists():
                return str(exe)
    return ""


def find_vlc() -> str:
    for p in [CFG.get("vlc_path"), r"C:\Program Files\VideoLAN\VLC\vlc.exe",
              r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"]:
        if p and Path(p).exists():
            return p
    return ""


# first run after the 5 Dec 2026 hardening: seal plain-text secrets
if os.name == "nt":
    try:
        _raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
        if any(k in _raw and _raw[k] and not str(_raw[k]).startswith(_ENC) for k in SECRET_KEYS):
            save()                                      # first run after the update: seal plain-text secrets
    except Exception:
        pass
