"""Google account link for Gmail + Drive (free Google APIs, the owner's own Google Cloud desktop client).
One-time sign-in in the browser (the owner clicks Allow); the token is kept in ~/.ocean/google_token.json and refreshed
automatically. No passwords are ever typed by OCEAN."""
import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

from ..config import DATA_DIR
from ..core import tool, log, bus

SCOPES = ["https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/drive", "openid", "email"]
TOKEN = Path(DATA_DIR) / "google_token.json"
SECRET_CANDIDATES = [Path(DATA_DIR) / "google_client_secret.json"]
_LOCK = threading.Lock()
_FLOW = {"running": False}


def _client():
    for p in SECRET_CANDIDATES:
        if p.exists():
            c = json.loads(p.read_text(encoding="utf-8"))
            return c.get("installed") or c.get("web")
    raise RuntimeError("Google client file missing (put client_secret.json in ~/.ocean as google_client_secret.json)")


def connected():
    return TOKEN.exists()


def _save(tok):
    TOKEN.write_text(json.dumps(tok), encoding="utf-8")


def access_token():
    if not TOKEN.exists():
        raise RuntimeError("Google isn't connected yet. Say 'connect my Google account' and click Allow in the browser.")
    with _LOCK:
        tok = json.loads(TOKEN.read_text(encoding="utf-8"))
        if tok.get("expires_at", 0) - 60 > time.time():
            return tok["access_token"]
        c = _client()
        r = requests.post(c["token_uri"], data={"client_id": c["client_id"], "client_secret": c["client_secret"],
                                                 "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"},
                          timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"Google sign-in expired — say 'connect my Google account' again ({r.status_code}).")
        j = r.json()
        tok.update(access_token=j["access_token"], expires_at=time.time() + j.get("expires_in", 3600))
        _save(tok)
        return tok["access_token"]


def call(method, url, **kw):
    """Authorised Google API request -> JSON (or raw bytes when raw=True)."""
    raw = kw.pop("raw", False)
    h = kw.pop("headers", {}) or {}
    h["Authorization"] = "Bearer " + access_token()
    r = requests.request(method, url, headers=h, timeout=kw.pop("timeout", 60), **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Google API {r.status_code}: {r.text[:300]}")
    if raw:
        return r.content
    return r.json() if r.content else {}


def _flow():
    res = oauth(SCOPES)
    if not res:
        return
    c, j = res
    _save({"access_token": j["access_token"], "refresh_token": j["refresh_token"],
           "expires_at": time.time() + j.get("expires_in", 3600), "scope": j.get("scope", "")})
    try:
        me = call("GET", "https://gmail.googleapis.com/gmail/v1/users/me/profile")
        bus.emit("toast", text=f"✅ Gmail + Drive connected: {me.get('emailAddress')}")
    except Exception:
        bus.emit("toast", text="✅ Google connected")


def oauth(scopes):
    """Browser sign-in (PKCE, loopback). The user clicks Allow; returns (client, token json) or None."""
    c = _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                got.update(code=q.get("code", [""])[0], error=q.get("error", [""])[0])
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = bool(got.get("code"))
            self.wfile.write(("<html><body style='background:#07102a;color:#cfe;font:20px Segoe UI;text-align:center;"
                              f"padding-top:20vh'><h1>{'🌊 OCEAN is connected' if ok else 'Not connected'}</h1>"
                              "<p>You can close this tab.</p></body></html>").encode())

    srv = HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = c["auth_uri"] + "?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": " ".join(scopes),
        "access_type": "offline", "prompt": "consent", "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256"})
    webbrowser.open(url)
    srv.timeout = 1
    end = time.time() + 300
    while time.time() < end and not got:
        srv.handle_request()
    srv.server_close()
    if not got.get("code"):
        bus.emit("toast", text="Google sign-in was not completed")
        return None
    r = requests.post(c["token_uri"], data={"client_id": c["client_id"], "client_secret": c["client_secret"],
                                             "code": got["code"], "code_verifier": verifier,
                                             "grant_type": "authorization_code", "redirect_uri": redirect}, timeout=20)
    j = r.json()
    if "refresh_token" not in j:
        bus.emit("toast", text="Google sign-in failed")
        log.warning("google oauth: %s", str(j)[:200])
        return None
    return c, j


@tool("Connect (or reconnect) the owner's Google account so OCEAN can manage Gmail and Google Drive. Opens the "
      "Google sign-in page in the browser; the owner picks the account and clicks Allow themselves.")
def google_connect():
    if _FLOW["running"]:
        return {"waiting": "The sign-in page is already open — finish it in the browser."}

    def run():
        _FLOW["running"] = True
        try:
            _flow()
        except Exception as e:
            log.exception("google connect")
            bus.emit("toast", text=f"Google connect failed: {str(e)[:80]}")
        finally:
            _FLOW["running"] = False
    threading.Thread(target=run, daemon=True).start()
    return {"opened": "Google sign-in page", "say": "Ask the user to choose their account and click Allow in the browser."}
