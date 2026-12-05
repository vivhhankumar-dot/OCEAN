"""Music awareness like Alexa: know when another app (YouTube in Chrome, Spotify, VLC…) is playing sound, and
'duck' it (lower its volume) while OCEAN listens or talks, then bring it back. Uses Windows' own audio-session
volume controls (pycaw) — free, local, nothing leaves the laptop."""
import os
import threading
import time

from .core import log

_lock = threading.Lock()
_ducked = {}            # session key -> original volume
_state = {"until": 0.0, "playing": False, "checked": 0.0}
ME = os.getpid()


def _sessions():
    import comtypes
    try:
        comtypes.CoInitialize()
    except Exception:
        pass
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetAllSessions()


def _peak(s):
    try:
        from pycaw.pycaw import IAudioMeterInformation
        return s._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue()
    except Exception:
        return 0.0


def media_playing(cache=0.4):
    """True when some other app is making sound right now (music / video)."""
    now = time.time()
    if now - _state["checked"] < cache:
        return _state["playing"]
    playing = False
    try:
        for s in _sessions():
            p = s.Process
            if p is None or p.pid == ME:
                continue
            if _peak(s) > 0.015:
                playing = True
                break
    except Exception as e:
        log.debug("media check: %s", e)
    _state.update(playing=playing, checked=now)
    return playing


def duck(level=0.18, secs=10):
    """Lower every other app's volume to `level` for at least `secs` (extended by calling again)."""
    with _lock:
        _state["until"] = max(_state["until"], time.time() + secs)
        try:
            for s in _sessions():
                p = s.Process
                if p is None or p.pid == ME:
                    continue
                key = (p.pid, p.name())
                vol = s.SimpleAudioVolume
                if key not in _ducked:
                    cur = vol.GetMasterVolume()
                    if cur > level:
                        _ducked[key] = cur
                        vol.SetMasterVolume(level, None)
        except Exception as e:
            log.debug("duck: %s", e)
    if not _state.get("watch"):
        _state["watch"] = True
        threading.Thread(target=_watch, daemon=True, name="unduck").start()


def restore():
    with _lock:
        if not _ducked:
            return
        try:
            for s in _sessions():
                p = s.Process
                if p is None:
                    continue
                key = (p.pid, p.name())
                if key in _ducked:
                    s.SimpleAudioVolume.SetMasterVolume(_ducked[key], None)
        except Exception as e:
            log.debug("unduck: %s", e)
        _ducked.clear()


def _watch():
    try:
        while True:
            time.sleep(0.5)
            if _ducked and time.time() > _state["until"]:
                restore()
    finally:
        _state["watch"] = False
