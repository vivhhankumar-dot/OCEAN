"""OCEAN Remote from anywhere (college, outside, mobile data) — free, no account:
- a Cloudflare quick tunnel (cloudflared.exe in ~/.ocean/bin, the owner downloads it once) gives the remote server
  (port 8790) a public https address like https://xyz.trycloudflare.com; it changes on every start
- the current address is posted to a secret ntfy.sh topic (the "OCEAN code", random, kept in config), so the phone
  app always finds the laptop: it reads the newest address from that topic
- security stays the same: nothing works without a paired device token (or the one-time pairing PIN), wrong PINs
  lock pairing, and the phone app itself unlocks with the owner's fingerprint
"""
import json
import re
import secrets
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from ..config import CFG, DATA_DIR, save as cfg_save
from ..core import log, bus

EXE = Path(DATA_DIR) / "bin" / "cloudflared.exe"
NTFY = "https://ntfy.sh/"
T = {"proc": None, "url": "", "since": 0.0}
CREATE_NO_WINDOW = 0x08000000


def code():
    """The secret 'OCEAN code' the phone app uses to find this laptop over the internet."""
    c = CFG.get("remote_relay")
    if not c:
        c = "fri" + secrets.token_hex(8)
        cfg_save(remote_relay=c)
    return c


def available():
    return EXE.exists()


def _publish(url):
    try:
        req = urllib.request.Request(NTFY + code(), data=json.dumps({"url": url, "t": int(time.time())}).encode(),
                                     headers={"Cache": "yes", "Title": "OCEAN"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
        log.info("remote: internet address published")
    except Exception as e:
        log.warning("remote: publish failed: %s", str(e)[:120])


def _run(port):
    while T["proc"] is not False:
        try:
            p = subprocess.Popen([str(EXE), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", creationflags=CREATE_NO_WINDOW)
            T["proc"] = p
            for line in p.stdout:
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                if m and m.group(0) != T["url"]:
                    T.update(url=m.group(0), since=time.time())
                    log.info("remote: internet tunnel up")
                    _publish(T["url"])
                    bus.emit("toast", text="🌍 OCEAN Remote works from anywhere now")
            p.wait()
        except Exception as e:
            log.warning("remote tunnel: %s", str(e)[:160])
        if T["proc"] is False:
            break
        T["url"] = ""
        time.sleep(20)                                    # internet dropped / tunnel died: try again


def _republish():
    while T["proc"] is not False:                         # ntfy keeps messages ~12 h: refresh every 3 h
        time.sleep(3 * 3600)
        if T["url"]:
            _publish(T["url"])


def _kill_orphans():
    """cloudflared left over from an earlier OCEAN run (killed / crashed / rebuilt) keeps running forever and
    piles up (17 were found on 4 Dec 2026). Only OUR copy in ~/.ocean/bin is touched."""
    try:
        import psutil
        mine = str(EXE).lower()
        for pr in psutil.process_iter(["exe", "pid"]):
            if (pr.info.get("exe") or "").lower() == mine and pr.pid != getattr(T.get("proc"), "pid", -1):
                pr.kill()
    except Exception:
        log.debug("cloudflared cleanup", exc_info=True)


def start(port):
    if not available():
        return {"internet": False, "why": f"cloudflared.exe missing in {EXE.parent}"}
    if T["proc"] not in (None, False):
        return {"internet": True, "url": T["url"]}
    _kill_orphans()
    T["proc"] = None
    threading.Thread(target=_run, args=(port,), daemon=True, name="tunnel").start()
    threading.Thread(target=_republish, daemon=True).start()
    return {"internet": True, "starting": True}


import atexit  # noqa: E402
atexit.register(lambda: stop())


def stop():
    p, T["proc"] = T["proc"], False
    T["url"] = ""
    if p:
        try:
            p.kill()
        except Exception:
            pass
