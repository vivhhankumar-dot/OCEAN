"""System tools: status, 3-second speed test, volume, brightness, media keys, power, processes."""
import ctypes
import http.client
import socket
import ssl
import threading
import time

import psutil

from ..core import tool, ps, log

from ..core import ssl_ctx
_ctx = ssl_ctx()
HOST = "speed.cloudflare.com"


# ------------------------------------------------------------------ status
def snapshot() -> dict:
    """Cheap stats for the HUD (called once a second)."""
    vm = psutil.virtual_memory()
    bat = psutil.sensors_battery()
    net = psutil.net_io_counters()
    return {
        "cpu": psutil.cpu_percent(interval=None),
        "ram": vm.percent,
        "ram_used_gb": round(vm.used / 2**30, 1),
        "ram_total_gb": round(vm.total / 2**30, 1),
        "battery": round(bat.percent) if bat else None,
        "plugged": bool(bat.power_plugged) if bat else None,
        "net_rx": net.bytes_recv, "net_tx": net.bytes_sent,
        "disk": psutil.disk_usage("C:\\").percent,
        "time": time.time(),
    }


@tool("Full laptop health report: CPU, RAM, battery, disks, uptime and the top processes using memory/CPU.")
def system_status():
    psutil.cpu_percent(None)
    time.sleep(0.3)
    cpu = psutil.cpu_percent(None)
    vm = psutil.virtual_memory()
    bat = psutil.sensors_battery()
    disks = []
    for p in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(p.mountpoint)
            disks.append({"drive": p.mountpoint, "total_gb": round(u.total / 2**30, 1),
                          "free_gb": round(u.free / 2**30, 1), "used_pct": u.percent})
        except Exception:
            pass
    procs = []
    for pr in psutil.process_iter(["name", "memory_info", "cpu_percent"]):
        try:
            procs.append((pr.info["memory_info"].rss, pr.info["name"]))
        except Exception:
            pass
    procs.sort(reverse=True)
    top, seen = [], set()
    for rss, name in procs:
        if name in seen:
            continue
        seen.add(name)
        top.append({"name": name, "ram_mb": round(rss / 2**20)})
        if len(top) == 6:
            break
    return {
        "cpu_pct": cpu, "cpu_cores": psutil.cpu_count(),
        "ram_pct": vm.percent, "ram_used_gb": round(vm.used / 2**30, 1), "ram_total_gb": round(vm.total / 2**30, 1),
        "battery_pct": round(bat.percent) if bat else None, "charging": bat.power_plugged if bat else None,
        "battery_time_left_min": (bat.secsleft // 60 if bat and bat.secsleft > 0 else None),
        "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
        "disks": disks, "top_ram_apps": top,
    }


# ------------------------------------------------------------------ speed test (~3 s)
def _ping_ms() -> float | None:
    best = None
    for _ in range(3):
        try:
            t0 = time.perf_counter()
            s = socket.create_connection((HOST, 443), timeout=0.8)
            dt = (time.perf_counter() - t0) * 1000
            s.close()
            best = dt if best is None else min(best, dt)
        except Exception:
            pass
    return round(best) if best else None


def _join_all(ths, deadline):
    for t in ths:
        t.join(max(0.0, deadline - time.perf_counter()))


def _download(deadline: float, streams: int = 4) -> float:
    """Measure from each stream's first byte until the deadline, so slow TLS setup doesn't zero the result."""
    lock = threading.Lock()
    stats = {"bytes": 0, "first": None}

    def worker():
        try:
            c = http.client.HTTPSConnection(HOST, timeout=2, context=_ctx)
            c.request("GET", "/__down?bytes=25000000", headers={"User-Agent": "OCEAN"})
            r = c.getresponse()
            while time.perf_counter() < deadline:
                chunk = r.read1(65536)
                if not chunk:
                    break
                with lock:
                    if stats["first"] is None:
                        stats["first"] = time.perf_counter()
                    else:
                        stats["bytes"] += len(chunk)
            c.close()
        except Exception:
            pass

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in ths:
        t.start()
    _join_all(ths, deadline + 0.1)
    if not stats["first"]:
        return 0.0
    return stats["bytes"] * 8 / max(0.2, deadline - stats["first"]) / 1e6


def _upload(deadline: float, streams: int = 2) -> float:
    lock = threading.Lock()
    stats = {"bytes": 0, "first": None}
    payload = b"0" * 32768

    def worker():
        try:
            c = http.client.HTTPSConnection(HOST, timeout=2, context=_ctx)
            c.putrequest("POST", "/__up")
            c.putheader("Content-Length", "20000000")
            c.putheader("User-Agent", "OCEAN")
            c.endheaders()
            with lock:
                stats["first"] = stats["first"] or time.perf_counter()
            while time.perf_counter() < deadline:
                c.send(payload)
                with lock:
                    stats["bytes"] += len(payload)
            c.close()
        except Exception:
            pass

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in ths:
        t.start()
    _join_all(ths, deadline + 0.1)
    if not stats["first"]:
        return 0.0
    return stats["bytes"] * 8 / max(0.2, deadline - stats["first"]) / 1e6


@tool("Measure internet speed RIGHT NOW in about 3 seconds (download Mbps, upload Mbps, ping ms) using Cloudflare.")
def internet_speed():
    t0 = time.perf_counter()
    res = {}
    th = threading.Thread(target=lambda: res.__setitem__("ping", _ping_ms()), daemon=True)
    th.start()
    down = _download(t0 + 2.0)
    up = _upload(time.perf_counter() + 0.9)
    th.join(0.1)
    out = {"download_mbps": round(down, 1), "upload_mbps": round(up, 1), "ping_ms": res.get("ping"),
           "seconds_taken": round(time.perf_counter() - t0, 1)}
    if down < 0.05:
        out["note"] = "Connection is very weak or offline right now."
    return out


@tool("Wi-Fi / network details: connected network name, signal, local IP, whether internet works.")
def network_info():
    out = ps.run("netsh wlan show interfaces | Select-String 'SSID|Signal|State|Receive rate|Transmit rate' | "
                 "ForEach-Object { $_.Line.Trim() }")
    ip = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    return {"wifi": out.splitlines(), "local_ip": ip, "online": ip is not None}


# ------------------------------------------------------------------ audio / display
def _volume_iface():
    from comtypes import CLSCTX_ALL, CoInitialize
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    CoInitialize()
    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):
        return dev.EndpointVolume
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return ctypes.cast(iface, ctypes.POINTER(IAudioEndpointVolume))


@tool("Set, change or mute the speaker volume.",
      level=("int", "Absolute volume 0-100", False),
      change=("int", "Relative change, e.g. +10 or -20", False),
      mute=("bool", "true to mute, false to unmute", False))
def set_volume(level: int = None, change: int = None, mute: bool = None):
    v = _volume_iface()
    if mute is not None:
        v.SetMute(1 if mute else 0, None)
    cur = round(v.GetMasterVolumeLevelScalar() * 100)
    if level is not None or change is not None:
        new = level if level is not None else cur + int(change)
        new = max(0, min(100, int(new)))
        v.SetMasterVolumeLevelScalar(new / 100, None)
        if new > 0:
            v.SetMute(0, None)
        cur = new
    return {"volume": cur, "muted": bool(v.GetMute())}


@tool("Set or change screen brightness.",
      level=("int", "Absolute brightness 0-100", False),
      change=("int", "Relative change like +20 / -20", False))
def set_brightness(level: int = None, change: int = None):
    import screen_brightness_control as sbc
    cur = sbc.get_brightness()[0]
    new = level if level is not None else cur + int(change or 0)
    new = max(0, min(100, int(new)))
    sbc.set_brightness(new)
    return {"brightness": new}


VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
      "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD}


def press_vk(code: int):
    ctypes.windll.user32.keybd_event(code, 0, 0, 0)
    ctypes.windll.user32.keybd_event(code, 0, 2, 0)


@tool("Control whatever media is playing (YouTube, Spotify, VLC...) with media keys.",
      action=("str", "Media action", True, list(VK)))
def media_control(action: str):
    # YouTube in the browser: press the player's own Play/Pause/Next button (works even if another app owns the
    # media keys); everything else (Spotify, VLC...) gets the media key.
    if action in ("play_pause", "next", "previous"):
        try:
            from .apps import _yt_hwnd
            from . import uia
            h = _yt_hwnd()
            if h:
                starts = {"play_pause": ("Pause", "Play"), "next": ("Next",), "previous": ("Previous",)}[action]
                hit = uia.press_named(h, *starts)
                if hit:
                    return {"done": action, "youtube": hit}
        except Exception as e:
            log.warning("youtube media: %s", str(e)[:120])
    press_vk(VK[action])
    return {"done": action}


# ------------------------------------------------------------------ power
@tool("Lock, sleep, restart, shut down or sign out of the PC. Only call AFTER the user confirmed out loud "
      "for restart/shutdown/sign_out.",
      action=("str", "Power action", True, ["lock", "sleep", "restart", "shutdown", "sign_out", "cancel_shutdown"]),
      confirmed=("bool", "Must be true for restart/shutdown/sign_out", False))
def power(action: str, confirmed: bool = False):
    import subprocess
    if action in ("restart", "shutdown", "sign_out") and not confirmed:
        return {"needs_confirmation": f"Ask the user to confirm {action} first."}
    if action == "lock":
        ctypes.windll.user32.LockWorkStation()
    elif action == "sleep":
        ps.run("Add-Type -AssemblyName System.Windows.Forms; "
               "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)")
    elif action == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "15"])
    elif action == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "15"])
    elif action == "sign_out":
        subprocess.Popen(["shutdown", "/l"])
    elif action == "cancel_shutdown":
        subprocess.Popen(["shutdown", "/a"])
    return {"done": action, "note": "restart/shutdown happen in 15 s; say cancel to abort" if action in ("restart", "shutdown") else ""}


# ------------------------------------------------------------------ processes
@tool("List running apps/processes, optionally filtered by name, with RAM use.",
      name=("str", "Optional name filter", False))
def list_processes(name: str = ""):
    rows = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            n = p.info["name"]
            if name and name.lower() not in n.lower():
                continue
            r = rows.setdefault(n, {"name": n, "count": 0, "ram_mb": 0})
            r["count"] += 1
            r["ram_mb"] += round(p.info["memory_info"].rss / 2**20)
        except Exception:
            pass
    return {"processes": sorted(rows.values(), key=lambda r: -r["ram_mb"])[:25]}


@tool("Get or set clipboard text.", text=("str", "Text to put on the clipboard; omit to read it", False))
def clipboard(text: str = None):
    if text is None:
        return {"clipboard": ps.run("Get-Clipboard -Raw")[:4000]}
    safe = text.replace("'", "''")
    ps.run(f"Set-Clipboard -Value '{safe}'")
    return {"copied": len(text)}


@tool("Current date and time on this PC.")
def date_time():
    return {"now": time.strftime("%A, %d %B %Y, %I:%M %p")}
