"""OCEAN Shield — OCEAN's own defence for THIS laptop (and for OCEAN herself). Defensive only.

Engine = what is already on the laptop and free: Microsoft Defender (MpCmdRun / Defender PowerShell), Windows
Firewall, Windows Update, winget. Nothing here scans, probes or attacks other devices.

- security_status   : quick health card (Defender, firewall, signatures, scans, threats, OCEAN integrity) + score
- security_audit    : weak points of this laptop with the fix key for each
- security_harden   : apply fixes (one Windows admin prompt — the owner clicks Yes)
- security_scan     : quick / full / file / folder scan with Defender (runs in the background)
- security_threats  : what Defender found; remove them
- security_update   : Defender signatures, Windows Update, app updates (winget)
- security_tool_install : official Microsoft Sysinternals defence tools only
- security_watch    : background guard — new downloads are scanned the moment they land, Defender / firewall
                      switched off, new listening ports, new startup programs, new threats, OCEAN's own safety
                      files edited outside a commit -> toast + Telegram alert.
"""
import base64
import hashlib
import json
import os
import subprocess
import threading
import time
from pathlib import Path

from ..config import CFG, DATA_DIR, save as cfg_save
from ..core import bus, log, tool, bg, CREATE_NO_WINDOW

STATE_PATH = DATA_DIR / "security_state.json"
MPCMD = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
RISKY = {".exe", ".msi", ".msix", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".scr",
         ".com", ".pif", ".lnk", ".jar", ".dll", ".zip", ".rar", ".7z", ".iso", ".img", ".cab", ".docm", ".xlsm",
         ".pptm", ".apk"}
PROTECTED = ("ocean/guard.py", "ocean/tools/security.py", "ocean/tools/selfdev.py", "DEVELOPER_GUIDE.md", "ocean/config.py",
             "ocean/tools/remote.py", "ocean/tools/tunnel.py", "ocean/browser_host.py")
_LOCK = threading.Lock()
WATCH = {"on": False, "thread": None, "dl_thread": None, "last": 0.0}


# ---------------------------------------------------------------- helpers
def _ps(script: str, timeout: float = 60) -> str:
    """Own powershell process (Defender calls can be slow — never block OCEAN's shared PSHost)."""
    enc = base64.b64encode(("$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                            + script).encode("utf-16-le")).decode()
    try:
        r = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                            "Bypass", "-EncodedCommand", enc], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return (r.stdout or "").strip()
    except subprocess.TimeoutExpired:
        return ""


def _psj(script: str, timeout: float = 60):
    out = _ps(script + " | ConvertTo-Json -Depth 4 -Compress", timeout)
    try:
        return json.loads(out) if out else None
    except Exception:
        log.warning("shield json: %s", out[:200])
        return None


def _elevated(script: str, timeout: float = 600) -> bool:
    """Run as admin: Windows shows its own UAC prompt, the owner clicks Yes. Returns False if refused."""
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    outer = ("try { $p = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -Wait -PassThru "
             f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{enc}'; "
             "Write-Output ('EXIT ' + $p.ExitCode) } catch { Write-Output 'REFUSED' }")
    out = _ps(outer, timeout)
    return out.startswith("EXIT")


def _state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(st: dict):
    with _LOCK:
        STATE_PATH.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _event(st: dict, text: str):
    st.setdefault("events", []).append({"t": time.strftime("%Y-%m-%d %H:%M"), "text": text})
    st["events"] = st["events"][-60:]


def _alert(text: str, speak: bool = False):
    """Toast in the HUD + Telegram to the owner (+ OCEAN says it if speak)."""
    log.warning("SHIELD: %s", text)
    bus.emit("toast", text="🛡️ " + text)
    if not os.environ.get("OCEAN_DEMO"):
        try:
            from . import phone
            phone.send("🛡️ OCEAN Shield: " + text)
        except Exception:
            pass
    if speak:
        bus.emit("system_say", text=f"(System: OCEAN Shield alert — tell the owner briefly in one line: {text})")


# ---------------------------------------------------------------- readings
def _defender() -> dict:
    d = _psj("Get-MpComputerStatus | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,"
             "IsTamperProtected,AntivirusSignatureAge,AntivirusSignatureVersion,QuickScanAge,FullScanAge,"
             "AMRunningMode,BehaviorMonitorEnabled,IoavProtectionEnabled", 40) or {}
    p = _psj("Get-MpPreference | Select-Object PUAProtection,EnableNetworkProtection,"
             "EnableControlledFolderAccess,DisableRealtimeMonitoring", 40) or {}
    d.update({"PUAProtection": p.get("PUAProtection"), "NetworkProtection": p.get("EnableNetworkProtection"),
              "ControlledFolderAccess": p.get("EnableControlledFolderAccess")})
    av = _ps("(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct).displayName", 20)
    d["antivirus_products"] = [x for x in av.splitlines() if x.strip()]
    return d


def _firewall() -> dict:
    rows = _psj("Get-NetFirewallProfile | Select-Object Name,Enabled", 30) or []
    rows = rows if isinstance(rows, list) else [rows]
    return {r.get("Name"): bool(r.get("Enabled")) for r in rows}


def _reg(path: str, name: str):
    out = _ps(f"(Get-ItemProperty -Path '{path}' -Name '{name}' -ErrorAction SilentlyContinue).'{name}'", 15)
    return out.strip() or None


def _ports() -> dict:
    rows = _psj("Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | ForEach-Object { "
                "$n = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName; "
                "[pscustomobject]@{a=$_.LocalAddress;p=$_.LocalPort;n=$n} }", 40) or []
    rows = rows if isinstance(rows, list) else [rows]
    out = {}
    for r in rows:
        if str(r.get("a")) in ("127.0.0.1", "::1"):
            continue                                   # only this laptop can reach those
        out[f"{r.get('p')}/{r.get('n') or '?'}"] = str(r.get("a"))
    return out


def _startup() -> dict:
    rows = _psj("$o=@(); foreach($k in 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run',"
                "'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run',"
                "'HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Run'){ "
                "$i=Get-ItemProperty $k -ErrorAction SilentlyContinue; if($i){ $i.PSObject.Properties | "
                "Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { $o+=[pscustomobject]@{n=$_.Name;v=[string]$_.Value} } } }; "
                "foreach($d in [Environment]::GetFolderPath('Startup'),[Environment]::GetFolderPath('CommonStartup')){ "
                "Get-ChildItem $d -ErrorAction SilentlyContinue | ForEach-Object { $o+=[pscustomobject]@{n=$_.Name;v=$_.FullName} } }; $o", 30) or []
    rows = rows if isinstance(rows, list) else [rows]
    return {str(r.get("n")): str(r.get("v"))[:200] for r in rows if r}


# ---------------------------------------------------------------- threat hunting (owner, 5 Dec 2026)
REMOTE_TOOLS = ("anydesk", "teamviewer", "rustdesk", "ultraviewer", "ammyy", "supremo", "screenconnect",
                "connectwisecontrol", "splashtop", "ngrok", "chisel", "frpc", "plink", "netcat", "nc", "ncat",
                "radmin", "remcos", "njrat", "quasar", "asyncrat", "darkcomet")
SAFE_NAMES = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "msedgewebview2", "ocean", "python",
              "pythonw", "explorer", "searchhost", "msmpeng", "mpdefendercoreservice", "cloudflared")


def _sus_processes() -> list:
    """Running programs that live in Temp / Downloads / AppData / Public and are NOT digitally signed - the classic
    place where info-stealers (cookie / password thieves) and RATs run from."""
    rows = _psj("$o=@(); Get-Process | Where-Object { $_.Path } | ForEach-Object { $p=$_.Path; "
                "if ($p -match '\\\\(Temp|Downloads|AppData\\\\Roaming|Users\\\\Public|ProgramData)\\\\') { "
                "$s=(Get-AuthenticodeSignature -FilePath $p -ErrorAction SilentlyContinue).Status; "
                "if ($s -ne 'Valid') { $o+=[pscustomobject]@{n=$_.ProcessName;id=$_.Id;p=$p;s=[string]$s} } } }; $o", 90) or []
    rows = rows if isinstance(rows, list) else [rows]
    seen, out = set(), []
    for r in rows:
        if not r or str(r.get("n", "")).lower() in SAFE_NAMES or r.get("p") in seen:
            continue
        seen.add(r.get("p")); out.append(r)
    return out[:15]


def _remote_tools() -> list:
    rows = _psj("Get-Process | Select-Object -ExpandProperty ProcessName -Unique", 30) or []
    rows = rows if isinstance(rows, list) else [rows]
    return sorted({str(n) for n in rows if str(n).lower() in REMOTE_TOOLS})


def _hosts_hash() -> str:
    try:
        return hashlib.sha256((Path(os.environ.get("SystemRoot", "C:\\Windows")) / "System32" / "drivers" / "etc"
                               / "hosts").read_bytes()).hexdigest()
    except Exception:
        return ""


def _tasks() -> dict:
    """Scheduled tasks that are NOT Microsoft's own - malware loves to hide its restart here."""
    rows = _psj("Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskPath -notlike '\\Microsoft\\*' "
                "-and $_.State -ne 'Disabled' } | ForEach-Object { [pscustomobject]@{n=$_.TaskPath+$_.TaskName; "
                "a=(($_.Actions | ForEach-Object { [string]$_.Execute + ' ' + [string]$_.Arguments }) -join '; ')} }", 60) or []
    rows = rows if isinstance(rows, list) else [rows]
    return {str(r.get("n")): str(r.get("a"))[:200] for r in rows if r}


def _rdp_on() -> bool:
    v = _reg("HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server", "fDenyTSConnections")
    return str(v).strip() == "0"


def hunt(st=None) -> dict:
    """Threat hunt. With st given (the periodic check) it updates that state; alone it saves its own."""
    own = st is None
    st = _state() if own else st
    f = []
    for r in _sus_processes():
        f.append({"risk": "high", "what": f"Unsigned program running from a risky folder: {r.get('n')} ({r.get('p')})",
                  "fix": "say 'is file ko scan karo' (Defender file scan); if you don't know it, end it"})
    for n in _remote_tools():
        f.append({"risk": "high", "what": f"Remote-control / tunnel tool is running: {n}",
                  "fix": "if you did not start it, someone may be controlling the laptop - close and uninstall it"})
    h = _hosts_hash()
    if h and st.get("hosts") and h != st.get("hosts"):
        f.append({"risk": "high", "what": "The Windows hosts file was changed (it can send Google / bank sites to fake copies)",
                  "fix": "check C:\\Windows\\System32\\drivers\\etc\\hosts, then 'security watch reset'"})
    tk, base = _tasks(), st.get("tasks")
    if base is not None:
        for k, v in tk.items():
            if k not in base:
                f.append({"risk": "medium", "what": f"New scheduled task: {k} -> {v}",
                          "fix": "if you don't know it, disable it in Task Scheduler"})
    if _rdp_on():
        f.append({"risk": "medium", "what": "Remote Desktop is ON (others on the network can try to log in)",
                  "fix": "security_harden with the Remote Desktop fix"})
    d = _defender() or {}
    if d and d.get("IsTamperProtected") is False:
        f.append({"risk": "medium", "what": "Defender Tamper Protection is OFF (malware can switch Defender off)",
                  "fix": "Windows Security > Virus & threat protection settings > Tamper Protection ON"})
    if h:
        st["hosts"] = st.get("hosts") or h
    st["tasks"] = tk
    if own:
        _save_state(st)
    return {"findings": f, "checked": ["unsigned programs in Temp/Downloads/AppData", "remote-control tools",
                                       "hosts file", "scheduled tasks", "Remote Desktop", "Tamper Protection"]}


def _threats(days: int = 30) -> list:
    rows = _psj("$t=@{}; Get-MpThreat -ErrorAction SilentlyContinue | ForEach-Object { $t[[string]$_.ThreatID]=$_ }; "
                f"Get-MpThreatDetection -ErrorAction SilentlyContinue | Where-Object {{ $_.InitialDetectionTime -gt (Get-Date).AddDays(-{days}) }} | "
                "ForEach-Object { [pscustomobject]@{id=[string]$_.ThreatID; name=$t[[string]$_.ThreatID].ThreatName; "
                "sev=$t[[string]$_.ThreatID].SeverityID; when=$_.InitialDetectionTime.ToString('yyyy-MM-dd HH:mm'); "
                "files=($_.Resources -join '; '); status=[string]$_.ThreatStatusID; active=$t[[string]$_.ThreatID].IsActive } }", 40) or []
    rows = rows if isinstance(rows, list) else [rows]
    names = {0: "unknown", 1: "detected", 2: "cleaned", 3: "quarantined", 4: "removed", 5: "allowed",
             6: "blocked", 102: "quarantine failed", 103: "remove failed", 105: "block failed"}
    sev = {1: "low", 2: "moderate", 4: "high", 5: "severe"}
    for r in rows:
        try:
            r["status"] = names.get(int(r.get("status") or 0), r.get("status"))
            r["sev"] = sev.get(int(r.get("sev") or 0), "unknown")
        except Exception:
            pass
        r["files"] = (r.get("files") or "")[:300]
    return rows


def _integrity() -> dict:
    """OCEAN's own safety files must only change through a commit (self_apply). Edited outside = tampering."""
    try:
        from .selfdev import source_dir, _git
        root = source_dir()
        if not root or not (root / ".git").exists():
            return {"ok": True, "note": "source not on this laptop"}
        code, out = _git("status", "--porcelain", "--", *PROTECTED, cwd=root)
        changed = [l.split(None, 1)[-1].strip().strip('"') for l in out.splitlines() if l.strip()] if code == 0 else []
        return {"ok": not changed, "changed": changed}
    except Exception as e:
        return {"ok": True, "note": f"skipped: {e}"}


def _remote_info() -> dict:
    try:
        from . import remote
        return {"running": bool(remote.ST.get("server")), "paired_devices": len(CFG.get("remote_devices") or {})}
    except Exception:
        return {}


# ---------------------------------------------------------------- tools
@tool("OCEAN Shield health card for THIS laptop: Defender on/off, real-time protection, tamper protection, virus "
      "definitions age, last scans, firewall, recent threats, OCEAN's own integrity and a 0-100 safety score. Use for "
      "'laptop safe hai?', 'security status'.")
def security_status():
    d, fw = _defender(), _firewall()
    th = _threats(14)
    active = [t for t in th if t.get("active") or t.get("status") in ("detected", "allowed", "remove failed",
                                                                      "quarantine failed", "block failed")]
    integ = _integrity()
    score, notes = 100, []
    if not d.get("RealTimeProtectionEnabled"):
        score -= 35; notes.append("Real-time protection is OFF")
    if not d.get("IsTamperProtected"):
        score -= 10; notes.append("Tamper protection is off")
    age = d.get("AntivirusSignatureAge")
    if isinstance(age, int) and age > 3:
        score -= 10; notes.append(f"Virus definitions are {age} days old")
    qs = d.get("QuickScanAge")
    if isinstance(qs, int) and qs > 7:
        score -= 5; notes.append(f"No quick scan for {qs} days")
    off = [k for k, v in fw.items() if not v]
    if off:
        score -= 10 * len(off); notes.append("Firewall off: " + ", ".join(off))
    if active:
        score -= 30; notes.append(f"{len(active)} threat(s) still need action")
    if not integ.get("ok"):
        score -= 15; notes.append("OCEAN safety files were edited outside a commit: " + ", ".join(integ.get("changed", [])))
    fs = d.get("FullScanAge")
    return {
        "score": max(0, score), "verdict": "Safe" if score >= 85 else "Okay, needs a few fixes" if score >= 60 else "At risk",
        "issues": notes or ["None — all good"],
        "defender": {"antivirus": d.get("antivirus_products"), "real_time": d.get("RealTimeProtectionEnabled"),
                     "tamper_protection": d.get("IsTamperProtected"), "definitions_age_days": age,
                     "quick_scan_age_days": qs, "full_scan_age_days": None if fs in (None, 4294967295) else fs},
        "firewall": fw, "threats_14_days": th[:8], "ocean_integrity": integ, "ocean_remote": _remote_info(),
        "watch": {"on": WATCH["on"], "interval_min": CFG.get("security_interval_min", 20)},
        "recent_shield_events": _state().get("events", [])[-5:],
    }


FIXES = {
    "realtime": ("Turn Defender real-time protection on", "Set-MpPreference -DisableRealtimeMonitoring $false"),
    "firewall": ("Turn Windows Firewall on for all networks", "Set-NetFirewallProfile -All -Enabled True"),
    "pua": ("Block potentially unwanted apps (adware / bundled junk)", "Set-MpPreference -PUAProtection Enabled"),
    "network_protection": ("Block dangerous websites / downloads in every app",
                           "Set-MpPreference -EnableNetworkProtection Enabled"),
    "smb1": ("Turn off the old SMBv1 file-sharing protocol (WannaCry-type worms)",
             "Set-SmbServerConfiguration -EnableSMB1Protocol $false -Force"),
    "rdp": ("Turn off Remote Desktop (nobody can log in remotely)",
            "Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -Name fDenyTSConnections -Value 1"),
    "guest": ("Disable the Guest account", "Disable-LocalUser -Name Guest -ErrorAction SilentlyContinue"),
    "uac": ("Turn User Account Control on (needs a restart)",
            "Set-ItemProperty 'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\System' -Name EnableLUA -Value 1"),
    "signatures": ("Update virus definitions now", f"& '{MPCMD}' -SignatureUpdate"),
}


@tool("OCEAN Shield audit: finds weak points of THIS laptop (Defender settings, firewall, old SMBv1, Remote Desktop, "
      "Guest account, UAC, ports open to the network, startup programs, OCEAN's own safety) and gives the fix key for "
      "each. Use for 'kya weak hai', 'vulnerabilities batao', 'security check'.")
def security_audit():
    d, fw = _defender(), _firewall()
    found = []

    def add(key, risk, why):
        found.append({"fix": key, "risk": risk, "problem": why, "fix_does": FIXES.get(key, ("", ""))[0]})

    if not d.get("RealTimeProtectionEnabled"):
        add("realtime", "high", "Defender real-time protection is off — viruses aren't blocked when they arrive.")
    if [k for k, v in fw.items() if not v]:
        add("firewall", "high", "Firewall is off for: " + ", ".join(k for k, v in fw.items() if not v))
    if isinstance(d.get("AntivirusSignatureAge"), int) and d["AntivirusSignatureAge"] > 3:
        add("signatures", "medium", f"Virus definitions are {d['AntivirusSignatureAge']} days old.")
    if d.get("PUAProtection") in (0, None):
        add("pua", "medium", "Potentially-unwanted-app blocking is off (adware, bundled toolbars).")
    if d.get("NetworkProtection") in (0, 2, None):
        add("network_protection", "medium", "Network protection is off — other browsers/apps can open bad sites.")
    if _reg("HKLM:\\SYSTEM\\CurrentControlSet\\Services\\LanmanServer\\Parameters", "SMB1") == "1":
        add("smb1", "high", "Old SMBv1 sharing is on.")
    if _reg("HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server", "fDenyTSConnections") == "0":
        add("rdp", "medium", "Remote Desktop is on — someone could try to log in over the network.")
    if _ps("(Get-LocalUser -Name Guest -ErrorAction SilentlyContinue).Enabled", 15).lower() == "true":
        add("guest", "medium", "The Guest account is enabled.")
    if _reg("HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\System", "EnableLUA") == "0":
        add("uac", "high", "User Account Control is off — any program can get admin rights silently.")
    if not d.get("IsTamperProtected"):
        found.append({"fix": "", "risk": "medium", "problem": "Tamper protection is off.",
                      "fix_does": "Owner turns it on: Windows Security > Virus & threat protection > Manage settings "
                                  "> Tamper Protection (Windows doesn't allow apps to change it)."})
    ports = _ports()
    integ = _integrity()
    if not integ.get("ok"):
        found.append({"fix": "", "risk": "high", "problem": "OCEAN safety files changed outside a commit: "
                      + ", ".join(integ.get("changed", [])), "fix_does": "Check them; 'self rollback' restores."})
    return {"weak_points": found or [{"risk": "none", "problem": "No weak points found."}],
            "fix_all_with": "security_harden(fixes=['all'])" if any(f.get("fix") for f in found) else "",
            "open_to_network_ports": ports, "startup_programs": _startup(), "ocean_remote": _remote_info()}


@tool("OCEAN Shield: apply security fixes on THIS laptop (Windows shows one admin prompt — the owner clicks Yes). "
      "fixes = keys from security_audit, or ['all']. Keys: realtime, firewall, pua, network_protection, smb1, rdp, "
      "guest, uac, signatures.",
      fixes=("list", "fix keys or ['all']", True))
def security_harden(fixes: list):
    keys = list(FIXES) if not fixes or "all" in fixes else [k for k in fixes if k in FIXES]
    if "all" in (fixes or []):
        keys = [k["fix"] for k in security_audit()["weak_points"] if k.get("fix")]
    if not keys:
        return {"result": "Nothing to fix — no matching weak points."}
    script = "; ".join(f"try {{ {FIXES[k][1]} }} catch {{}}" for k in keys)
    bus.emit("toast", text="🛡️ Windows will ask for admin permission — click Yes")
    ok = _elevated(script)
    st = _state()
    _event(st, ("Applied fixes: " if ok else "Fixes refused at admin prompt: ") + ", ".join(keys))
    _save_state(st)
    if not ok:
        return {"error": "The Windows admin prompt was declined or closed, so nothing changed.", "fixes": keys}
    return {"done": [FIXES[k][0] for k in keys], "note": "Restart needed for UAC." if "uac" in keys else "",
            "check": "Run security_audit again to confirm."}


SCAN = {"running": False, "kind": "", "started": 0.0, "result": None}


def _scan_job(kind: str, path: str):
    SCAN.update(running=True, kind=kind, started=time.time(), result=None)
    t0 = time.time()
    try:
        if kind in ("quick", "full"):
            args = [str(MPCMD), "-Scan", "-ScanType", "1" if kind == "quick" else "2"]
        else:
            args = [str(MPCMD), "-Scan", "-ScanType", "3", "-File", path]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=6 * 3600, creationflags=CREATE_NO_WINDOW)
        found = r.returncode == 2                     # MpCmdRun: 0 = clean, 2 = threats found
        mins = round((time.time() - t0) / 60, 1)
        res = {"kind": kind, "path": path, "minutes": mins, "threats_found": bool(found),
               "threats": _threats(1) if found else []}
        SCAN["result"] = res
        st = _state()
        _event(st, f"{kind} scan done in {mins} min — " + ("THREATS FOUND" if found else "clean"))
        _save_state(st)
        if found:
            _alert(f"{kind} scan found threats — Defender is handling them. Say 'koi virus mila?' for details.", True)
        else:
            bus.emit("toast", text=f"🛡️ {kind.title()} scan finished — no threats ({mins} min)")
            bus.emit("system_say", text=f"(System: the {kind} virus scan finished, no threats found. Tell the owner in one short line.)")
    except Exception as e:
        SCAN["result"] = {"error": str(e)}
        log.exception("shield scan")
    finally:
        SCAN["running"] = False


@tool("OCEAN Shield virus scan with Microsoft Defender, in the background (OCEAN says when it finishes). "
      "kind: quick (~5 min), full (whole laptop, can take hours), file or folder (needs path). "
      "kind='status' tells progress / last result.",
      kind=("str", "scan type", True, ["quick", "full", "file", "folder", "status"]),
      path=("str", "file/folder path for kind file/folder", False))
def security_scan(kind: str = "quick", path: str = ""):
    if kind == "status":
        return {"running": SCAN["running"], "kind": SCAN["kind"],
                "minutes_so_far": round((time.time() - SCAN["started"]) / 60, 1) if SCAN["running"] else None,
                "last_result": SCAN["result"]}
    if not MPCMD.exists():
        return {"error": "Microsoft Defender engine (MpCmdRun.exe) not found on this laptop."}
    if SCAN["running"]:
        return {"result": f"A {SCAN['kind']} scan is already running."}
    if kind in ("file", "folder"):
        p = Path(os.path.expandvars(os.path.expanduser(path or "")))
        if not path or not p.exists():
            return {"error": f"Path not found: {path}"}
        path = str(p)
    bg(_scan_job, kind, path)
    return {"started": kind, "path": path, "note": "Running in the background; I'll tell you when it's done."}


@tool("OCEAN Shield: viruses / malware Defender found on THIS laptop (last N days) and what happened to them. "
      "action='remove' cleans every active threat (admin prompt).",
      action=("str", "list or remove", False, ["list", "remove"]), days=("int", "look back days (default 30)", False))
def security_threats(action: str = "list", days: int = 30):
    th = _threats(days or 30)
    if action == "remove":
        if not th:
            return {"result": "No threats to remove."}
        ok = _elevated("Remove-MpThreat -ErrorAction SilentlyContinue")
        st = _state(); _event(st, "Remove threats: " + ("done" if ok else "admin prompt declined")); _save_state(st)
        return {"removed": ok, "after": _threats(days or 30)[:10]} if ok else \
            {"error": "Admin prompt was declined, nothing removed."}
    return {"count": len(th), "threats": th[:15] or "No threats found in the last %d days." % (days or 30)}


@tool("OCEAN Shield security updates from official sources only: Defender virus definitions, Windows Update "
      "(opens it and starts checking), and app updates via winget (apps=true upgrades all apps silently).",
      apps=("bool", "also upgrade installed apps with winget", False))
def security_update(apps: bool = False):
    out = {}
    try:
        r = subprocess.run([str(MPCMD), "-SignatureUpdate"], capture_output=True, text=True, timeout=600,
                           creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="replace")
        out["defender_definitions"] = "updated" if r.returncode == 0 else ("needs admin / failed: " + (r.stdout or "")[-160:])
    except Exception as e:
        out["defender_definitions"] = f"failed: {e}"
    try:
        os.startfile("ms-settings:windowsupdate-action")
        out["windows_update"] = "Windows Update opened and checking"
    except Exception as e:
        out["windows_update"] = f"could not open: {e}"
    w = _ps("winget upgrade --accept-source-agreements 2>$null | Out-String", 120)
    lines = [l for l in w.splitlines() if l.strip() and not l.startswith(("-", "Name", " "))]
    out["apps_with_updates"] = max(0, len(lines) - 1) if lines else 0
    if apps:
        bg(lambda: (_ps("winget upgrade --all --silent --accept-source-agreements --accept-package-agreements", 3600),
                    bus.emit("toast", text="🛡️ App updates finished")))
        out["apps"] = "Upgrading all apps in the background"
    st = _state(); _event(st, "Security update run"); _save_state(st)
    return out


TOOLS_OK = {"autoruns": ("Microsoft.Sysinternals.Autoruns", "see every program that starts with Windows"),
            "process_explorer": ("Microsoft.Sysinternals.ProcessExplorer", "see what each running process really is"),
            "tcpview": ("Microsoft.Sysinternals.TCPView", "see every network connection live"),
            "sysmon": ("Microsoft.Sysinternals.Sysmon", "detailed system activity log")}


@tool("OCEAN Shield: install an official Microsoft (Sysinternals) defence tool via winget. name: autoruns, "
      "process_explorer, tcpview, sysmon, or 'list'.",
      name=("str", "tool name", True, ["list", *TOOLS_OK]))
def security_tool_install(name: str = "list"):
    if name not in TOOLS_OK:
        return {"available": {k: v[1] for k, v in TOOLS_OK.items()}}
    pid = TOOLS_OK[name][0]
    out = _ps(f"winget install --id {pid} -e --silent --accept-source-agreements --accept-package-agreements 2>&1 | Out-String", 900)
    ok = "successfully installed" in out.lower() or "already installed" in out.lower()
    return {"installed" if ok else "error": name if ok else out[-300:], "what_it_does": TOOLS_OK[name][1]}


# ---------------------------------------------------------------- background watch
def _check(first: bool = False):
    st = _state()
    alerts = []
    d = _defender()
    if d and not d.get("RealTimeProtectionEnabled"):
        alerts.append("Defender real-time protection got switched OFF. Say 'security fix karo' to turn it on.")
    fw = _firewall()
    if [k for k, v in fw.items() if not v]:
        alerts.append("Firewall is OFF for " + ", ".join(k for k, v in fw.items() if not v))
    ports, base_p = _ports(), st.get("ports")
    if base_p is not None:
        new = [p for p in ports if p not in base_p]
        if new:
            alerts.append("New program listening to the network: " + ", ".join(new[:5]))
    st["ports"] = ports
    sup, base_s = _startup(), st.get("startup")
    if base_s is not None:
        new = [f"{k} ({v[:80]})" for k, v in sup.items() if k not in base_s]
        if new:
            alerts.append("New program added to Windows startup: " + "; ".join(new[:4]))
    st["startup"] = sup
    seen = set(st.get("threats_seen", []))
    th = _threats(2)
    fresh = [t for t in th if f"{t.get('id')}|{t.get('when')}" not in seen]
    if fresh and not first:
        alerts.append("Defender caught: " + "; ".join(f"{t.get('name')} ({t.get('status')})" for t in fresh[:3]))
    st["threats_seen"] = sorted(seen | {f"{t.get('id')}|{t.get('when')}" for t in th})[-200:]
    try:
        known = set(st.get("hunt_seen", []))
        hf = hunt(st)["findings"]
        for x in hf:
            if x["risk"] == "high" and x["what"] not in known and not first:
                alerts.append(x["what"] + " — " + x["fix"])
        st["hunt_seen"] = sorted(known | {x["what"] for x in hf})[-200:]
    except Exception:
        log.exception("shield hunt")
    integ = _integrity()
    sig = ",".join(integ.get("changed", []))
    if not integ.get("ok") and sig != st.get("integrity_alerted"):
        alerts.append("OCEAN's own safety files were changed outside a commit: " + sig)
    st["integrity_alerted"] = sig if not integ.get("ok") else ""
    for a in alerts:
        _event(st, a)
    st["last_check"] = time.strftime("%Y-%m-%d %H:%M")
    _save_state(st)
    for a in alerts:
        _alert(a, speak=True)
    WATCH["last"] = time.time()
    return alerts


def _watch_loop():
    first = True
    while WATCH["on"]:
        try:
            _check(first)
        except Exception:
            log.exception("shield check")
        first = False
        end = time.time() + max(5, int(CFG.get("security_interval_min", 20))) * 60
        while WATCH["on"] and time.time() < end:
            time.sleep(5)


def _download_dirs():
    home = Path.home()
    return [p for p in (home / "Downloads", home / "Desktop", home / "OneDrive" / "Desktop") if p.exists()]


def _download_guard():
    """Scan every new risky file in Downloads/Desktop as soon as it finishes downloading."""
    seen = {}
    for d in _download_dirs():
        for f in d.iterdir():
            seen[str(f)] = True
    while WATCH["on"]:
        try:
            for d in _download_dirs():
                for f in d.iterdir():
                    k = str(f)
                    if k in seen or not f.is_file() or f.suffix.lower() not in RISKY:
                        seen.setdefault(k, True)
                        continue
                    if f.name.endswith((".crdownload", ".part", ".tmp")):
                        continue
                    s1 = f.stat().st_size
                    time.sleep(2)
                    if not f.exists() or f.stat().st_size != s1:
                        continue                          # still downloading
                    seen[k] = True
                    r = subprocess.run([str(MPCMD), "-Scan", "-ScanType", "3", "-File", k],
                                       capture_output=True, text=True, timeout=600,
                                       creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="replace")
                    st = _state()
                    if r.returncode == 2:
                        _event(st, f"Blocked dangerous download: {f.name}")
                        _save_state(st)
                        _alert(f"Dangerous file blocked: {f.name} — Defender removed/quarantined it.", True)
                    else:
                        _event(st, f"Scanned new download: {f.name} — clean")
                        _save_state(st)
                        bus.emit("toast", text=f"🛡️ Scanned {f.name} — clean")
        except Exception:
            log.exception("shield download guard")
        for _ in range(3):
            if not WATCH["on"]:
                break
            time.sleep(5)


def _start_threads():
    if WATCH["on"]:
        return
    WATCH["on"] = True
    WATCH["thread"] = bg(_watch_loop)
    if MPCMD.exists():
        WATCH["dl_thread"] = bg(_download_guard)


@tool("OCEAN Shield background guard: scans new downloads instantly, alerts (HUD + Telegram) when Defender or the "
      "firewall is switched off, a new program opens a network port or adds itself to startup, Defender catches "
      "something, or OCEAN's own safety files are edited. action: on, off, status, check (run now), reset (accept the "
      "current ports/startup list as normal).",
      action=("str", "what to do", True, ["on", "off", "status", "check", "reset"]),
      interval_min=("int", "minutes between checks (default 20)", False))
def security_watch(action: str = "status", interval_min: int = 0):
    if interval_min:
        cfg_save(security_interval_min=max(5, int(interval_min)))
    if action == "on":
        cfg_save(security_watch=True); _start_threads()
        return {"watch": "on", "interval_min": CFG.get("security_interval_min", 20)}
    if action == "off":
        cfg_save(security_watch=False); WATCH["on"] = False
        return {"watch": "off"}
    if action == "check":
        alerts = _check()
        return {"alerts": alerts or ["All clear"]}
    if action == "reset":
        st = _state(); st.update(ports=_ports(), startup=_startup(), hosts=_hosts_hash(), tasks=_tasks(), hunt_seen=[]); _event(st, "Baseline reset by owner"); _save_state(st)
        return {"result": "Current ports and startup programs are now treated as normal."}
    st = _state()
    return {"on": WATCH["on"], "interval_min": CFG.get("security_interval_min", 20), "last_check": st.get("last_check"),
            "download_guard": bool(WATCH.get("dl_thread")), "recent_events": st.get("events", [])[-10:]}


@tool("OCEAN Shield THREAT HUNT on this laptop right now: unsigned programs running from Temp / Downloads / AppData "
      "(where cookie & password stealers run), remote-control / tunnel tools (AnyDesk, TeamViewer, ngrok, RATs), hosts "
      "file tampering, new scheduled tasks, Remote Desktop, Defender Tamper Protection. Use for 'threats dhundo', "
      "'koi hack to nahi kar raha', 'laptop safe hai?'. Defensive only - nothing is deleted without the owner's yes.")
def security_threat_hunt():
    r = hunt()
    r["findings"].sort(key=lambda x: x["risk"] != "high")
    r["summary"] = ("All clear - no threats found." if not r["findings"] else
                    f"{len(r['findings'])} thing(s) need a look (high risk first).")
    return r


def start():
    """Called by app.py at launch."""
    if CFG.get("security_watch", True):
        _start_threads()
