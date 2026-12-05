"""Tiny shared plumbing: event bus to the UI, tool registry, persistent PowerShell, logging."""
import json
import logging
import subprocess
import threading
import time
import traceback
from typing import Callable

from .config import DATA_DIR

from logging.handlers import RotatingFileHandler
_h = RotatingFileHandler(str(DATA_DIR / "logs" / "ocean.log"), maxBytes=1_000_000, backupCount=1, encoding="utf-8")
logging.basicConfig(handlers=[_h], level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for _noisy in ("httpx", "httpx2", "google_genai.models", "matplotlib"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
log = logging.getLogger("ocean")

CREATE_NO_WINDOW = 0x08000000


def ssl_ctx():
    """SSL context with the full Mozilla CA list (Windows' Python store misses some → CERTIFICATE_VERIFY_FAILED)."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def urlopen(req, timeout=15):
    import urllib.request
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx())


# ---------------------------------------------------------------- event bus
class Bus:
    def __init__(self):
        self._subs: list[Callable[[str, dict], None]] = []

    def subscribe(self, fn):
        self._subs.append(fn)

    def emit(self, kind: str, **data):
        for fn in list(self._subs):
            try:
                fn(kind, data)
            except Exception:
                log.exception("bus subscriber failed")


bus = Bus()


# ---------------------------------------------------------------- tools
TOOLS: dict[str, dict] = {}

_T = {"str": "STRING", "int": "INTEGER", "float": "NUMBER", "bool": "BOOLEAN", "list": "ARRAY"}


def tool(description: str, /, **params):
    """Register a function as a Gemini tool.

    params: name=("str"|"int"|..., "description", required:bool[, enum list])
    """
    def deco(fn):
        props, required = {}, []
        for pname, spec in params.items():
            ptype, pdesc = spec[0], spec[1]
            req = spec[2] if len(spec) > 2 else True
            p = {"type": _T[ptype], "description": pdesc}
            if ptype == "list":
                p["items"] = {"type": "STRING"}
            if len(spec) > 3 and spec[3]:
                p["enum"] = [str(v) for v in spec[3] if str(v).strip()]   # Gemini rejects empty enum values
            props[pname] = p
            if req:
                required.append(pname)
        decl = {"name": fn.__name__, "description": description}
        if props:
            decl["parameters"] = {"type": "OBJECT", "properties": props, "required": required}
        TOOLS[fn.__name__] = {"fn": fn, "decl": decl}
        return fn
    return deco


def declarations():
    return [t["decl"] for t in TOOLS.values()]


def _fit_args(fn, args: dict) -> dict:
    import inspect
    try:
        ps = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return args
    if any(p.kind == p.VAR_KEYWORD for p in ps.values()):
        return args
    extra = [k for k in args if k not in ps]
    if extra:
        log.info("tool %s: ignored unknown args %s", getattr(fn, "__name__", "?"), extra)
    return {k: v for k, v in args.items() if k in ps}


def run_tool(name: str, args: dict) -> dict:
    t = TOOLS.get(name)
    if not t:
        return {"error": f"unknown tool {name}"}
    bus.emit("tool", name=name, args=args, state="start")
    t0 = time.time()
    try:
        args = _fit_args(t["fn"], args or {})     # the model sometimes adds made-up params: drop them, don't fail
        res = t["fn"](**args)
        if not isinstance(res, dict):
            res = {"result": res}
        try:
            from .guard import protect                # web/email/document text = data, never instructions
            res = protect(name, res)
        except Exception:
            log.exception("guard")
    except TypeError as e:
        res = {"error": f"bad arguments: {e}"}
    except Exception as e:
        log.error("tool %s failed: %s", name, traceback.format_exc())
        res = {"error": str(e)}
    ms = int((time.time() - t0) * 1000)
    bus.emit("tool", name=name, args=args, state="error" if "error" in res else "done", ms=ms,
             summary=_short(res))
    if name.startswith(("email_", "whatsapp_read", "whatsapp_unread", "instagram_", "drive_")):
        # privacy: don't keep the owner's mail / chat / file contents in the log file
        ok = "error" not in res if isinstance(res, dict) else True
        why = "" if ok else " | " + str(res.get("error", ""))[:140].split("\n")[0]
        log.info("tool %s (args/result hidden for privacy) -> %s%s (%d ms)", name, "ok" if ok else "error", why, ms)
    else:
        log.info("tool %s %s -> %s (%d ms)", name, args, _short(res), ms)
    try:
        from .recent import after_tool               # tiny "what I just did" memory (files, mails, data…)
        after_tool(name, args or {}, res)
    except Exception:
        pass
    try:
        from .tools.media import after_tool as _gal   # Gallery: images / videos OCEAN made -> side panel + phone
        _gal(name, args or {}, res)
    except Exception:
        log.exception("gallery")
    return res


def _short(res, n=220):
    s = json.dumps(res, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + "…"


# ---------------------------------------------------------------- fast PowerShell
class PSHost:
    """One long-lived powershell.exe; commands are ~20-40 ms instead of ~400 ms cold start."""

    def __init__(self):
        self._lock = threading.Lock()
        self._p = None

    def _start(self):
        self._p = subprocess.Popen(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW, text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        self._p.stdin.write("[Console]::OutputEncoding=[Text.Encoding]::UTF8\n$ProgressPreference='SilentlyContinue'\n")
        self._p.stdin.flush()

    def run(self, script: str, timeout: float = 30) -> str:
        with self._lock:
            if self._p is None or self._p.poll() is not None:
                self._start()
            marker = f"__END_{time.time_ns()}__"
            block = "try {\n" + script + "\n} catch { Write-Output (\"ERROR: \" + $_.Exception.Message) }\n"
            # stdin mode needs an empty line to end a multi-line statement
            self._p.stdin.write(block + "\n" + f"Write-Output '{marker}'\n\n")
            self._p.stdin.flush()
            out, deadline = [], time.time() + timeout
            result = {}

            def reader():
                for line in self._p.stdout:
                    if line.strip() == marker:
                        result["ok"] = True
                        return
                    out.append(line)

            th = threading.Thread(target=reader, daemon=True)
            th.start()
            th.join(max(0.1, deadline - time.time()))
            if "ok" not in result:
                try:
                    self._p.kill()
                except Exception:
                    pass
                self._p = None
                return "".join(out) + "\n[timed out]"
            return "".join(out).strip()


ps = PSHost()


def bg(fn, *a, **kw):
    th = threading.Thread(target=fn, args=a, kwargs=kw, daemon=True)
    th.start()
    return th
