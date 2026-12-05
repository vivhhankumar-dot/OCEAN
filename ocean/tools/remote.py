"""OCEAN Remote Control — drive the laptop from your phone's browser on the same Wi-Fi.

Phone opens http://<laptop-ip>:8790 → enters the 6-digit PIN OCEAN shows → sees the live screen,
tap = click, long-press = right-click, swipe = scroll, a keyboard box, quick keys, and a box to give OCEAN a command.

Safety: a paired device token is needed for everything (the phone app also unlocks with the owner's fingerprint);
pairing needs a one-time 6-digit PIN that OCEAN says aloud + sends to the owner's Telegram; max 3 pairing PINs per
30 min and 8 wrong PINs per hour lock pairing for an hour. From anywhere via tunnel.py (Cloudflare quick tunnel).
"""
import base64
import html
import io
import json
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from ..core import tool, bus, log

PORT = 8790
ST = {"server": None, "pin": "", "token": "", "last": 0.0, "fails": 0, "url": "", "pairs": [], "bad": [], "lock": 0.0,
      "mon": 1, "seen": {}}
UPLOAD_MAX = 60 * 2**20                                   # phone -> laptop file send limit
IDLE_OFF = 30 * 60


def _ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def _private(addr):
    a = addr.split(".")
    return addr.startswith(("10.", "192.168.", "127.")) or (a[0] == "172" and 16 <= int(a[1]) <= 31)


def _mon():
    """The monitor the remote is driving (ST['mon'], 1-based) + how many monitors there are. No screenshot."""
    import mss
    with mss.mss() as m:
        mons = m.monitors
    i = ST["mon"] if 0 < ST["mon"] < len(mons) else 1
    return mons[i], len(mons) - 1


def _frame(width=1280, q=60, cursor=True):
    import mss
    from PIL import Image
    with mss.mss() as m:
        mons = m.monitors
        mon = mons[ST["mon"] if 0 < ST["mon"] < len(mons) else 1]
        shot = m.grab(mon)
    im = Image.frombytes("RGB", shot.size, shot.rgb)
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)))
    if cursor:                                            # draw the mouse pointer (screenshots don't include it)
        try:
            import pyautogui
            from PIL import ImageDraw
            cx, cy = pyautogui.position()
            s = im.width / mon["width"]
            x, y = (cx - mon["left"]) * s, (cy - mon["top"]) * s
            if 0 <= x < im.width and 0 <= y < im.height:
                d = ImageDraw.Draw(im)
                d.polygon([(x, y), (x, y + 17), (x + 4.5, y + 13), (x + 8, y + 20), (x + 10.5, y + 19), (x + 7.5, y + 12),
                           (x + 13, y + 12)], fill=(255, 255, 255), outline=(20, 20, 20))
        except Exception:
            pass
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue(), mon


# keys the phone may press: named keys, single letters/digits, F1-F12, combined with ctrl/alt/shift/win
MODS = {"ctrl", "alt", "shift", "win"}
KEYS = {"enter", "backspace", "esc", "space", "tab", "up", "down", "left", "right", "pageup", "pagedown", "home", "end",
        "delete", "insert", "printscreen", "volumeup", "volumedown", "volumemute", "playpause", "nexttrack", "prevtrack",
        "capslock", "apps"} | {f"f{i}" for i in range(1, 13)} | set("abcdefghijklmnopqrstuvwxyz0123456789") \
       | set("`-=[]\\;',./")


def _press(k):
    parts = [p.strip().lower() for p in str(k).split("+") if p.strip()]
    if not parts or len(parts) > 4 or parts[-1] not in KEYS | MODS or any(p not in MODS for p in parts[:-1]):
        return False
    import pyautogui
    if len(parts) == 1:
        pyautogui.press(parts[0])
    else:
        pyautogui.hotkey(*parts)
    return True


def _type(text, enter=False):
    import pyautogui
    text = str(text)[:2000]
    if text.isascii():
        pyautogui.write(text, interval=0.008)
    else:                                                # Hindi / emoji: pyautogui can't type them -> paste
        from .system import clipboard
        old = clipboard().get("clipboard", "")
        clipboard(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        if old:
            clipboard(old)
    if enter:
        pyautogui.press("enter")


def _dev_id(tok):
    import hashlib
    return hashlib.sha256(tok.encode()).hexdigest()[:10]


def _devices(me=""):
    from ..config import CFG
    out = []
    for t, info in (CFG.get("remote_devices") or {}).items():
        out.append({"id": _dev_id(t), "name": info.get("name", "Phone"), "added": info.get("added", ""),
                    "seen": ST["seen"].get(_dev_id(t), 0), "me": bool(me) and secrets.compare_digest(t, me)})
    return out


def _remove_device(dev_id="", name=""):
    from ..config import CFG, save as cfg_save
    devs = dict(CFG.get("remote_devices") or {})
    gone = [t for t, i in devs.items() if (dev_id and _dev_id(t) == dev_id)
            or (name and name.lower() in str(i.get("name", "")).lower())]
    for t in gone:
        devs.pop(t, None)
    if gone:
        cfg_save(remote_devices=devs)
    return len(gone)


PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name=theme-color content="#060a14"><title>OCEAN Remote</title><style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
:root{--bg:#060a14;--card:rgba(20,32,56,.55);--line:rgba(127,216,255,.16);--acc:#4fd1ff;--acc2:#7b5cff;--tx:#e8f2ff;--mut:#8aa0bf;--ok:#3ee8a0;--bad:#ff5d73}
html,body{margin:0;min-height:100%;background:radial-gradient(120% 60% at 50% -10%,#14254a 0%,var(--bg) 60%) fixed;color:var(--tx);font:15px/1.4 system-ui,-apple-system,Segoe UI,sans-serif}
button,input{font:inherit;color:var(--tx)}
button{cursor:pointer;border:1px solid var(--line);background:var(--card);border-radius:14px;padding:12px 10px;transition:transform .08s,background .2s}
button:active{transform:scale(.94);background:rgba(79,209,255,.18)}
.p{background:linear-gradient(135deg,var(--acc),var(--acc2));border:0;color:#04101f;font-weight:700}
input{flex:1;min-width:0;background:rgba(6,12,26,.8);border:1px solid var(--line);border-radius:14px;padding:12px 14px;outline:none}
input:focus{border-color:var(--acc);box-shadow:0 0 0 3px rgba(79,209,255,.15)}
.glass{background:var(--card);border:1px solid var(--line);border-radius:20px;backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
/* PIN screen */
#pin{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px;text-align:center}
.orb{width:110px;height:110px;border-radius:50%;margin-bottom:22px;background:radial-gradient(circle at 35% 30%,#bff2ff,#4fd1ff 30%,#3a3fd8 70%,#0b1230);
box-shadow:0 0 40px rgba(79,209,255,.55),0 0 90px rgba(123,92,255,.35);animation:br 3s ease-in-out infinite}
@keyframes br{50%{transform:scale(1.06);box-shadow:0 0 60px rgba(79,209,255,.8),0 0 120px rgba(123,92,255,.5)}}
.brand{letter-spacing:.35em;font-weight:800;font-size:18px;background:linear-gradient(90deg,var(--acc),#b9a8ff);-webkit-background-clip:text;background-clip:text;color:transparent}
#pin .glass{width:100%;max-width:340px;padding:22px;margin-top:18px}
#pv{width:100%;text-align:center;font-size:32px;letter-spacing:.5em;padding:14px 0 14px .5em;font-weight:700}
#pin .p{width:100%;margin-top:14px;padding:14px}
#pe{color:var(--bad);min-height:20px;margin:12px 0 0;font-size:14px}
.mut{color:var(--mut);font-size:13px}
/* App */
#app{max-width:760px;margin:0 auto;padding:0 12px calc(16px + env(safe-area-inset-bottom))}
header{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:10px;padding:12px 2px;background:linear-gradient(var(--bg) 70%,transparent)}
header .brand{font-size:15px;letter-spacing:.25em;flex:1}
.pill{display:flex;align-items:center;gap:6px;font-size:12px;padding:5px 10px;border-radius:99px;border:1px solid var(--line);background:var(--card);color:var(--mut)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--ok);box-shadow:0 0 8px var(--ok);animation:pu 1.6s infinite}
.off .dot{background:var(--bad);box-shadow:0 0 8px var(--bad);animation:none}
@keyframes pu{50%{opacity:.35}}
.ib{padding:7px 10px;border-radius:12px;font-size:16px;line-height:1}
#wrap{position:relative;overflow:hidden;border-radius:18px;border:1px solid var(--line);box-shadow:0 10px 40px rgba(0,0,0,.5),0 0 30px rgba(79,209,255,.08);background:#000;min-height:120px}
#s{width:100%;display:block;touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
#load{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--mut);font-size:13px}
.rip{position:absolute;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:2px solid var(--acc);pointer-events:none;animation:rp .5s ease-out forwards}
.rip.r{border-color:#b9a8ff}
@keyframes rp{from{transform:scale(.3);opacity:1}to{transform:scale(1.6);opacity:0}}
.hints{display:flex;gap:6px;justify-content:center;flex-wrap:wrap;margin:10px 0 12px}
.hints span{font-size:11.5px;color:var(--mut);padding:4px 9px;border-radius:99px;background:rgba(127,216,255,.07);border:1px solid var(--line)}
.tabs{display:flex;gap:4px;padding:4px;border-radius:16px}
.tabs button{flex:1;border:0;background:transparent;padding:10px 4px;font-size:13.5px;color:var(--mut);border-radius:12px}
.tabs button.on{background:linear-gradient(135deg,rgba(79,209,255,.25),rgba(123,92,255,.25));color:var(--tx);font-weight:600}
.pane{display:none;padding:14px;margin-top:10px}.pane.on{display:block}
.row{display:flex;gap:8px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px}
.grid button{display:flex;flex-direction:column;align-items:center;gap:3px;font-size:20px;padding:12px 4px}
.grid button small{font-size:10.5px;color:var(--mut)}
.chips{display:flex;gap:6px;overflow-x:auto;margin-top:10px;padding-bottom:2px}
.chips button{white-space:nowrap;font-size:12.5px;padding:8px 12px;border-radius:99px}
#log{margin-top:10px;font-size:13px;color:var(--mut);max-height:90px;overflow:auto}
#log div{padding:4px 0;border-bottom:1px dashed var(--line)}
#toast{position:fixed;left:50%;bottom:calc(22px + env(safe-area-inset-bottom));transform:translate(-50%,30px);opacity:0;transition:.25s;
padding:10px 16px;border-radius:99px;background:rgba(10,20,40,.95);border:1px solid var(--line);font-size:13.5px;z-index:9;pointer-events:none}
#toast.show{opacity:1;transform:translate(-50%,0)}
</style></head><body>

<div id=pin>
  <div class=orb></div>
  <div class=brand>O.C.E.A.N.</div>
  <div class=mut style="margin-top:6px">Remote Control</div>
  <div class=glass>
    <div class=mut style="margin-bottom:12px">Laptop par dikh raha 6-digit PIN daalo</div>
    <input id=pv inputmode=numeric maxlength=6 autocomplete=one-time-code placeholder="••••••" autofocus>
    <button class=p onclick=login()>Connect &rarr;</button>
    <p id=pe></p>
  </div>
  <div class=mut style="margin-top:16px">🔒 Sirf same Wi-Fi par &middot; 30 min idle par auto-off</div>
</div>

<div id=app style=display:none>
  <header>
    <div class=brand>OCEAN</div>
    <div class=pill id=pl><span class=dot></span><span id=st>Live</span></div>
    <button class=ib onclick=fs() title="Fullscreen">⛶</button>
    <button class=ib onclick=out() title="Disconnect">⏻</button>
  </header>
  <div id=wrap><div id=load>Screen load ho rahi hai…</div><img id=s alt=""></div>
  <div class=hints><span>👆 Tap = click</span><span>✋ Hold = right-click</span><span>↕ Swipe = scroll</span></div>

  <div class="tabs glass">
    <button class=on data-t=ask>🤖 OCEAN</button>
    <button data-t=kb>⌨️ Keyboard</button>
    <button data-t=md>🎵 Media</button>
  </div>

  <div class="pane glass on" id=ask>
    <div class=row><input id=cmd placeholder="OCEAN ko bolo… e.g. YouTube pe gaana chalao" enterkeyhint=send><button class=p onclick=ask()>Send</button></div>
    <div class=chips>
      <button onclick="q('Chrome kholo')">🌐 Chrome kholo</button>
      <button onclick="q('YouTube pe gaana chalao')">▶️ Gaana chalao</button>
      <button onclick="q('Screen lock kar do')">🔒 Lock</button>
      <button onclick="q('Battery kitni hai?')">🔋 Battery</button>
      <button onclick="q('Aaj ka weather batao')">⛅ Weather</button>
    </div>
    <div id=log></div>
  </div>

  <div class="pane glass" id=kb>
    <div class=row><input id=tx placeholder="Laptop par type karo…" enterkeyhint=done><button class=p onclick=typ()>Type</button></div>
    <div class=grid>
      <button onclick="key('enter')">↵<small>Enter</small></button>
      <button onclick="key('backspace')">⌫<small>Back</small></button>
      <button onclick="key('space')">␣<small>Space</small></button>
      <button onclick="key('tab')">⇥<small>Tab</small></button>
      <button onclick="key('esc')">⎋<small>Esc</small></button>
      <button onclick="key('win')">⊞<small>Win</small></button>
      <button onclick="key('alt+tab')">⧉<small>Alt+Tab</small></button>
      <button onclick="key('up')">▲<small>Up</small></button>
      <button onclick="key('left')">◀<small>Left</small></button>
      <button onclick="key('down')">▼<small>Down</small></button>
      <button onclick="key('right')">▶<small>Right</small></button>
      <button onclick="sc(-5)">⇞<small>Scroll up</small></button>
    </div>
    <div class=grid>
      <button onclick="key('ctrl+c')">⧉<small>Copy</small></button>
      <button onclick="key('ctrl+v')">📋<small>Paste</small></button>
      <button onclick="key('ctrl+z')">↶<small>Undo</small></button>
      <button onclick="key('ctrl+a')">▣<small>Select all</small></button>
      <button onclick="key('win+d')">🖥<small>Desktop</small></button>
      <button onclick="key('alt+f4')">✕<small>Close app</small></button>
      <button onclick="key('f5')">⟳<small>Refresh</small></button>
      <button onclick="sc(5)">⇟<small>Scroll dn</small></button>
    </div>
  </div>

  <div class="pane glass" id=md>
    <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px"><span>🔊</span>
      <button onclick="vs(-5)" style="width:40px;height:40px;border-radius:50%">−</button>
      <input type=range id=vr min=0 max=100 style="flex:1;accent-color:#d66bff">
      <button onclick="vs(5)" style="width:40px;height:40px;border-radius:50%">+</button><b id=vv style="width:48px;text-align:right">--%</b></div>
    <div style="display:flex;gap:6px;margin-bottom:10px"><button onclick="vset(0)">0%</button><button onclick="vset(25)">25%</button>
      <button onclick="vset(50)">50%</button><button onclick="vset(75)">75%</button><button onclick="vset(100)">100%</button>
      <input id=vin placeholder="Set %" inputmode=numeric style="width:70px"><button onclick="vset($('vin').value)">Set</button></div>
    <div class=grid>
      <button onclick="key('volumedown')">🔉<small>Vol −</small></button>
      <button onclick="key('playpause')">⏯<small>Play</small></button>
      <button onclick="key('volumeup')">🔊<small>Vol +</small></button>
      <button onclick="key('volumemute')">🔇<small>Mute</small></button>
      <button onclick="key('prevtrack')">⏮<small>Prev</small></button>
      <button onclick="key('nexttrack')">⏭<small>Next</small></button>
      <button onclick="sc(-5)">⇞<small>Scroll up</small></button>
      <button onclick="sc(5)">⇟<small>Scroll dn</small></button>
    </div>
  </div>
</div>
<div id=toast></div>

<script>
let T=localStorage.getItem('ft')||'';const $=i=>document.getElementById(i);
const buzz=n=>{try{navigator.vibrate&&navigator.vibrate(n||12)}catch(e){}};
let tt;function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');clearTimeout(tt);tt=setTimeout(()=>t.classList.remove('show'),1600)}
async function api(p,b){try{const r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Token':T},body:JSON.stringify(b||{})});
 if(r.status==401&&p!='/login'){out();return{error:'auth'}}return r.json()}catch(e){toast('⚠️ Laptop se connection nahi');return{error:'net'}}}
async function login(){const v=$('pv').value.trim();if(v.length<6){$('pe').textContent='6 digit poore daalo';return}
 $('pe').textContent='';const r=await api('/login',{pin:v});
 if(r.token){T=r.token;localStorage.setItem('ft',T);buzz(30);start()}else{$('pe').textContent=r.error||'Galat PIN';$('pv').value='';buzz([40,60,40])}}
$('pv').addEventListener('input',e=>{e.target.value=e.target.value.replace(/\\D/g,'');if(e.target.value.length==6)login()});
$('pv').addEventListener('keydown',e=>{if(e.key=='Enter')login()});
let live=false;
function start(){$('pin').style.display='none';$('app').style.display='';vget();if(!live){live=true;loop()}}
function out(){T='';localStorage.removeItem('ft');live=false;$('app').style.display='none';$('pin').style.display='';$('pv').value=''}
function stat(ok){$('pl').classList.toggle('off',!ok);$('st').textContent=ok?'Live':'Offline'}
function loop(){if(!live)return;const img=new Image();
 img.onload=()=>{$('s').src=img.src;$('load').style.display='none';stat(true);setTimeout(loop,350)};
 img.onerror=()=>{stat(false);setTimeout(loop,2000)};img.src='/frame.jpg?k='+encodeURIComponent(T)+'&t='+Date.now()}
function fs(){const d=document.documentElement;if(document.fullscreenElement)document.exitFullscreen();else if(d.requestFullscreen)d.requestFullscreen().catch(()=>{})}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{buzz(8);
 document.querySelectorAll('.tabs button,.pane').forEach(x=>x.classList.remove('on'));b.classList.add('on');$(b.dataset.t).classList.add('on')});
let sy=0,lp=null;const S=$('s'),W=$('wrap');
function rel(e){const r=S.getBoundingClientRect(),p=e.changedTouches?e.changedTouches[0]:e;return[(p.clientX-r.left)/r.width,(p.clientY-r.top)/r.height,p.clientY]}
function rip(x,y,right){const d=document.createElement('div');d.className='rip'+(right?' r':'');d.style.left=(x*100)+'%';d.style.top=(y*100)+'%';W.appendChild(d);setTimeout(()=>d.remove(),550)}
S.addEventListener('touchstart',e=>{const[x,y,cy]=rel(e);sy=cy;lp=setTimeout(()=>{api('/tap',{x,y,right:true});rip(x,y,1);buzz(35);lp=null},650)},{passive:true});
S.addEventListener('touchmove',e=>{const[, ,cy]=rel(e);if(lp&&Math.abs(cy-sy)>12){clearTimeout(lp);lp='mv'}},{passive:true});
S.addEventListener('touchend',e=>{const[x,y,cy]=rel(e);if(!lp)return;if(lp!=='mv')clearTimeout(lp);lp=null;const dy=cy-sy;
 if(Math.abs(dy)>30)api('/scroll',{dy:dy>0?5:-5});else{api('/tap',{x,y});rip(x,y);buzz()}});
S.addEventListener('click',e=>{if('ontouchstart' in window)return;const[x,y]=rel(e);api('/tap',{x,y});rip(x,y)});
S.addEventListener('contextmenu',e=>{e.preventDefault();if('ontouchstart' in window)return;const[x,y]=rel(e);api('/tap',{x,y,right:true});rip(x,y,1)});
function typ(){const v=$('tx').value;if(!v)return;api('/type',{text:v});$('tx').value='';toast('⌨️ Type ho gaya')}
function key(k){buzz();api('/key',{k});if(k.startsWith('volume'))setTimeout(vget,400)}
async function vget(){const r=await api('/sys',{a:'levels'});if(r.volume!=null){$('vr').value=r.volume;$('vv').textContent=r.muted?'Muted':r.volume+'%'}}
async function vset(v){v=parseInt(v,10);if(isNaN(v))return;$('vin').value='';const r=await api('/sys',{a:'volume',v:Math.max(0,Math.min(100,v))});
 if(r.volume!=null){$('vr').value=r.volume;$('vv').textContent=r.volume+'%';toast('🔊 Volume '+r.volume+'%')}}
async function vs(d){buzz();const r=await api('/sys',{a:'volume_step',v:d});if(r.volume!=null){$('vr').value=r.volume;$('vv').textContent=r.volume+'%'}}
$('vr').oninput=e=>$('vv').textContent=e.target.value+'%';$('vr').onchange=e=>vset(e.target.value);
function sc(d){buzz();api('/scroll',{dy:d})}
function q(t){$('cmd').value=t;ask()}
async function ask(){const v=$('cmd').value.trim();if(!v)return;$('cmd').value='';buzz();const r=await api('/ask',{text:v});
 if(r.ok){toast('✅ OCEAN ko bhej diya');const d=document.createElement('div');d.textContent='🗣 '+v;$('log').prepend(d)}}
$('cmd').addEventListener('keydown',e=>{if(e.key=='Enter')ask()});
$('tx').addEventListener('keydown',e=>{if(e.key=='Enter')typ()});
if(T)fetch('/ping',{headers:{'X-Token':T}}).then(r=>r.ok?start():out()).catch(()=>0);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _ok(self, body, ctype="application/json", code=200):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token, X-Name")
        # hardening (owner, 5 Dec 2026): no framing / sniffing / referrer leaks of the token
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _media(self, mid, q):
        from . import media
        it = media.get(mid)
        if not it:
            return self._ok({"error": "gone"}, code=404)
        if q.get("thumb"):
            b = media.thumb(it, 360)
            return self._ok(b, "image/jpeg") if b else self._ok({"error": "no thumb"}, code=404)
        f = Path(it["path"])
        size = f.stat().st_size
        ctype = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".png": "image/png",
                 ".gif": "image/gif", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav",
                 ".m4a": "audio/mp4", ".pdf": "application/pdf"}.get(f.suffix.lower(), "image/jpeg")
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
            else:
                start = max(0, size - int(m.group(2)))
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(end - start + 1))
        if q.get("dl"):
            self.send_header("Content-Disposition", f'attachment; filename="{f.name}"')
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _from_internet(self):
        """True when the request came through the Cloudflare tunnel (internet), not the home Wi-Fi."""
        if any(self.headers.get(h) for h in ("Cf-Connecting-IP", "CF-Ray", "X-Forwarded-For")):
            return True
        ip = self.client_address[0]
        return not (ip.startswith(("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.2", "172.30.",
                                   "172.31.", "169.254.", "fe80")) or ip in ("127.0.0.1", "::1"))

    def _authed(self, q=None):
        tok = self.headers.get("X-Token") or (q or {}).get("k", [""])[0]
        ok = bool(ST["token"]) and secrets.compare_digest(tok or "", ST["token"])
        if not ok and tok:
            from ..config import CFG
            ok = any(secrets.compare_digest(tok, t) for t in (CFG.get("remote_devices") or {}))
            if ok:
                ST["seen"][_dev_id(tok)] = time.time()
        if ok:
            ST["last"] = time.time()
            self.tok = tok
        return ok

    def do_OPTIONS(self):
        self._ok({"ok": True})

    def do_GET(self):
        if not _private(self.client_address[0]):
            return self._ok({"error": "LAN only"}, code=403)
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            return self._ok(PAGE.encode(), "text/html; charset=utf-8")
        if u.path == "/hello":                        # the phone app scans the Wi-Fi for this
            return self._ok({"ocean": True, "host": socket.gethostname(), "v": 4,
                             "features": ["touchpad", "drag", "hotkeys", "clipboard", "upload", "monitors", "power",
                                          "volume", "devices", "gallery", "apps", "voice"]})
        if u.path == "/api/status":
            if not self._authed():
                return self._ok({"error": "auth"}, code=401)
            from .system import snapshot
            from . import tunnel
            try:
                monitors = _mon()[1]
            except Exception:
                monitors = 1
            return self._ok({"state": LIVE["state"], "stats": snapshot(), "msgs": LIVE["msgs"][-20:],
                             "host": socket.gethostname(), "relay": tunnel.code(), "mon": ST["mon"],
                             "monitors": monitors, "v": 5, "vol": _vol_cached(),
                             "gal": _gal_sig()})
        if u.path == "/api/devices":
            if not self._authed():
                return self._ok({"error": "auth"}, code=401)
            return self._ok({"devices": _devices(getattr(self, "tok", ""))})
        if u.path == "/ping":
            return self._ok({"ok": True}) if self._authed() else self._ok({"error": "auth"}, code=401)
        if u.path == "/api/media":
            if not self._authed():
                return self._ok({"error": "auth"}, code=401)
            from . import media
            return self._ok({"items": [{k: x[k] for k in ("id", "kind", "title", "mb", "t")} for x in media.items(60)]})
        if u.path.startswith("/media/"):
            if not self._authed(q):
                return self._ok({"error": "auth"}, code=401)
            return self._media(u.path.split("/")[2], q)
        if u.path == "/frame.jpg":
            if not self._authed(q):
                return self._ok({"error": "auth"}, code=401)
            try:
                w = max(320, min(1920, int(q.get("w", ["1280"])[0])))
                qq = max(25, min(85, int(q.get("q", ["60"])[0])))
            except ValueError:
                w, qq = 1280, 60
            jpg, _ = _frame(w, qq)
            return self._ok(jpg, "image/jpeg")
        self._ok({"error": "not found"}, code=404)

    def do_POST(self):
        if not _private(self.client_address[0]):
            return self._ok({"error": "LAN only"}, code=403)
        n = int(self.headers.get("Content-Length") or 0)
        p = urlparse(self.path).path
        if p == "/upload":                               # phone -> laptop file (raw body, name in X-Name)
            if not self._authed():
                return self._ok({"error": "auth"}, code=401)
            if n <= 0 or n > UPLOAD_MAX:
                return self._ok({"error": f"File must be under {UPLOAD_MAX // 2**20} MB"})
            from pathlib import Path
            from urllib.parse import unquote
            name = Path(unquote(self.headers.get("X-Name") or "phone-file")).name
            name = "".join(c for c in name if c not in '<>:"/\\|?*').strip(" .")[:120] or "phone-file"
            folder = Path.home() / "Downloads" / "OCEAN Phone"
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / name
            k = 1
            while dest.exists():
                dest = folder / f"{Path(name).stem} ({k}){Path(name).suffix}"
                k += 1
            left = n
            with open(dest, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left > 0:
                dest.unlink(missing_ok=True)
                return self._ok({"error": "Upload interrupted"})
            bus.emit("toast", text=f"📥 Phone se file aayi: {dest.name}")
            return self._ok({"ok": True, "saved": str(dest), "name": dest.name})
        try:
            d = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
        except Exception:
            d = {}
        now = time.time()
        ST["pairs"] = [t for t in ST["pairs"] if now - t < 1800]
        ST["bad"] = [t for t in ST["bad"] if now - t < 3600]
        if p in ("/pair/start", "/login") and now < ST["lock"]:
            return self._ok({"error": "Pairing is locked for a while after too many wrong PINs."})
        if p in ("/pair/start", "/login") and self._from_internet():
            # pairing a NEW phone only on the same Wi-Fi: over the internet tunnel nobody can even try a PIN
            log.warning("remote: pairing attempt over the internet refused (%s)", self.headers.get("Cf-Connecting-IP"))
            return self._ok({"error": "New phones can pair only on the same Wi-Fi as the laptop."})
        if p == "/pair/start":
            if now - ST.get("pair_t", 0) < 8 and ST["pin"]:
                return self._ok({"ok": True})
            if len(ST["pairs"]) >= 3:
                return self._ok({"error": "Too many pairing requests. Try again in 30 minutes."})
            ST["pairs"].append(now)
            ST.update(pin=f"{secrets.randbelow(10**6):06d}", fails=0, pair_t=now)
            bus.emit("toast", text=f"📱 Phone pairing PIN: {ST['pin']}")
            try:
                from . import phone
                phone.send(f"📱 OCEAN phone pairing PIN: {ST['pin']} (only if you are pairing the OCEAN app right now)")
            except Exception:
                pass
            bus.emit("system_say", text=f"(System: a phone wants to pair with OCEAN. Tell the user the pairing PIN digit by digit: {' '.join(ST['pin'])}. Say it only once.)")
            return self._ok({"ok": True})
        if p == "/login":
            if ST["fails"] >= 5:
                return self._ok({"error": "Locked after too many incorrect PINs. Ask OCEAN for a new pairing PIN."})
            if ST["pin"] and secrets.compare_digest(str(d.get("pin", "")), ST["pin"]):
                ST["last"] = time.time()
                if d.get("device"):                      # OCEAN phone app: permanent pairing
                    from ..config import CFG, save as cfg_save
                    tok = secrets.token_urlsafe(32)
                    dname = str(d["device"])[:40]       # re-pairing the same phone replaces its old token
                    devs = {t: i for t, i in (CFG.get("remote_devices") or {}).items() if i.get("name") != dname}
                    devs[tok] ={"name": str(d["device"])[:40], "added": time.strftime("%Y-%m-%d %H:%M")}
                    cfg_save(remote_devices=devs)
                    ST["pin"] = ""
                    bus.emit("toast", text=f"📱 {d['device']} paired with OCEAN")
                    try:
                        from .security import _alert
                        _alert(f"New phone paired with OCEAN Remote: {dname}. If this was not you, say "
                               "'remote devices sab hata do'.")
                    except Exception:
                        pass
                    from . import tunnel
                    return self._ok({"token": tok, "host": socket.gethostname(), "relay": tunnel.code()})
                ST["token"] = ST["token"] or secrets.token_urlsafe(24)
                bus.emit("toast", text=f"📱 Phone connected to OCEAN Remote ({self.headers.get('Cf-Connecting-IP') or self.client_address[0]})")
                return self._ok({"token": ST["token"]})
            ST["fails"] += 1
            ST["bad"].append(now)
            if len(ST["bad"]) >= 8:
                ST.update(lock=now + 3600, pin="")
                bus.emit("toast", text="⚠️ Many wrong OCEAN Remote PINs — pairing locked for 1 hour")
            return self._ok({"error": f"Incorrect PIN ({5 - ST['fails']} attempts left)"})
        if not self._authed():
            return self._ok({"error": "auth"}, code=401)
        try:
            return self._ok(self._act(p, d))
        except Exception as e:
            log.warning("remote %s: %s", p, str(e)[:160])
            return self._ok({"error": str(e)[:160]})

    def _act(self, p, d):
        import pyautogui
        pyautogui.FAILSAFE = False

        def pt(kx, ky):
            mon = _mon()[0]
            return (mon["left"] + max(0.0, min(1.0, float(d.get(kx, 0)))) * (mon["width"] - 1),
                    mon["top"] + max(0.0, min(1.0, float(d.get(ky, 0)))) * (mon["height"] - 1))

        if p == "/tap":                                   # direct touch: tap / double / right click at a point
            x, y = pt("x", "y")
            pyautogui.click(x, y, clicks=2 if d.get("double") else 1, interval=0.06,
                            button="right" if d.get("right") else "left")
        elif p == "/drag":                                # hold + move on the screen image = drag & drop
            x1, y1 = pt("x1", "y1")
            x2, y2 = pt("x2", "y2")
            pyautogui.moveTo(x1, y1)
            pyautogui.mouseDown()
            pyautogui.moveTo(x2, y2, duration=0.25)
            pyautogui.mouseUp()
        elif p == "/move":                                # touchpad mode: relative pointer move
            dx = max(-800, min(800, float(d.get("dx", 0))))
            dy = max(-800, min(800, float(d.get("dy", 0))))
            pyautogui.moveRel(dx, dy, _pause=False)
        elif p == "/mouse":                               # touchpad buttons at the current pointer
            a = str(d.get("a", "click"))
            if a == "down":
                pyautogui.mouseDown()
            elif a == "up":
                pyautogui.mouseUp()
            elif a in ("click", "double", "right", "middle"):
                pyautogui.click(clicks=2 if a == "double" else 1, interval=0.06,
                                button=a if a in ("right", "middle") else "left")
        elif p == "/scroll":
            dy = max(-30, min(30, int(d.get("dy", 0))))
            dx = max(-30, min(30, int(d.get("dx", 0))))
            if dy:
                pyautogui.scroll(dy * -120)
            if dx:
                pyautogui.hscroll(dx * 120)
        elif p == "/type":
            _type(d.get("text", ""), bool(d.get("enter")))
        elif p == "/key":
            if not _press(d.get("k", "")):
                return {"error": "key not allowed"}
        elif p == "/clip":                                # get / set the laptop clipboard
            from .system import clipboard
            if "text" in d:
                return clipboard(str(d["text"])[:20000])
            return clipboard()
        elif p == "/monitor":
            n = _mon()[1]
            ST["mon"] = int(d.get("m", 1)) if 1 <= int(d.get("m", 1)) <= n else 1
            return {"mon": ST["mon"], "monitors": n}
        elif p == "/sys":                                 # quick laptop controls from the phone's Controls tab
            from . import system
            a = str(d.get("a", ""))
            if a == "levels":
                out = {}
                try:
                    out.update(_com(system.set_volume))
                except Exception:
                    pass
                try:
                    import screen_brightness_control as sbc
                    out["brightness"] = sbc.get_brightness()[0]
                except Exception:
                    pass
                return out
            if a.startswith("volume") or a == "mute":
                _VC["t"] = 0
            if a == "volume":
                return _com(system.set_volume, level=max(0, min(100, int(d.get("v", 50)))))
            if a == "volume_step":
                return _com(system.set_volume, change=int(d.get("v", 5)))
            if a == "brightness_step":
                return _com(system.set_brightness, change=int(d.get("v", 10)))
            if a == "windows":
                return {"windows": _windows()}
            if a in ("focus", "close_win", "min_win", "max_win"):
                return _win_act(a, int(d.get("v", 0)))
            if a == "mute":
                return _com(system.set_volume, mute=bool(d.get("v", True)))
            if a == "brightness":
                return _com(system.set_brightness, level=int(d.get("v", 70)))
            if a == "screen_off":
                import ctypes
                ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
                return {"done": a}
            if a in ("lock", "sleep", "restart", "shutdown", "cancel_shutdown"):
                return system.power(a, confirmed=True)    # the app asks "are you sure?" before restart/shutdown
            return {"error": "unknown action"}
        elif p == "/media":                               # gallery actions from the phone
            from . import media
            return media.act(str(d.get("id", "")), str(d.get("a", "")))
        elif p == "/devices/remove":
            return {"removed": _remove_device(str(d.get("id", "")))}
        elif p == "/ask":
            bus.emit("phone_ask", text=f"(Message from the owner's phone via OCEAN Remote): {str(d.get('text', ''))[:500]}")
        else:
            return {"error": "not found"}
        return {"ok": True}


_VC = {"t": 0, "v": None}
_COM = None


def _com(fn, *a, **k):
    """Run Windows audio/brightness (COM) calls on ONE thread: COM objects made on short-lived HTTP threads
    are released on the wrong thread later ("Win32 exception releasing IUnknown")."""
    global _COM
    if _COM is None:
        from concurrent.futures import ThreadPoolExecutor
        _COM = ThreadPoolExecutor(1, thread_name_prefix="remote-com")
    return _COM.submit(fn, *a, **k).result(10)


def _vol_cached():
    if time.time() - _VC["t"] > 3:
        _VC["t"] = time.time()
        try:
            from .system import set_volume
            _VC["v"] = _com(set_volume)
        except Exception:
            _VC["v"] = None
    return _VC["v"]


def _gal_sig():
    try:
        from .media import ITEMS
        return f"{len(ITEMS)}:{ITEMS[0]['id'] if ITEMS else ''}"
    except Exception:
        return ""


def _windows():
    """Visible top-level app windows (title, exe) for the phone's Apps list."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    out = []
    try:
        import psutil
    except Exception:
        psutil = None
    fg = u.GetForegroundWindow()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if not u.IsWindowVisible(h) or u.GetWindow(h, 4):           # skip hidden + owned (dialogs/tool windows)
            return True
        n = u.GetWindowTextLengthW(h)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        t = buf.value.strip()
        if not t:
            return True
        ex = ctypes.c_long(u.GetWindowLongW(h, -20)).value
        if ex & 0x80:                                                  # WS_EX_TOOLWINDOW
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        exe = ""
        if psutil:
            try:
                exe = psutil.Process(pid.value).name().replace(".exe", "")
            except Exception:
                pass
        if exe.lower() in ("textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost"):
            return True
        if t == "Program Manager" or exe.lower() in ("textinputhost", "applicationframehost") and not t:
            return True
        out.append({"h": int(h), "title": t[:90], "app": exe, "active": h == fg, "min": bool(u.IsIconic(h))})
        return True
    u.EnumWindows(cb, 0)
    return out[:30]


def _win_act(a, h):
    import ctypes
    u = ctypes.windll.user32
    if not h or not u.IsWindow(h):
        return {"error": "window gone"}
    if a == "close_win":
        u.PostMessageW(h, 0x0010, 0, 0)                               # WM_CLOSE — app can still ask to save
    elif a == "min_win":
        u.ShowWindow(h, 6)
    elif a == "max_win":
        u.ShowWindow(h, 3)
    else:
        u.ShowWindow(h, 9 if u.IsIconic(h) else 5)
        u.keybd_event(0x12, 0, 0, 0)                                  # Alt tap lets SetForegroundWindow work
        u.SetForegroundWindow(h)
        u.keybd_event(0x12, 0, 2, 0)
    return {"ok": True}


LIVE = {"state": "idle", "msgs": [], "cur": None}


def _feed(kind, d):
    if kind == "state":
        LIVE["state"] = d.get("state", LIVE["state"])
    elif kind in ("ai_text", "user_text", "user_typed"):
        who = "ocean" if kind == "ai_text" else "you"
        txt = d.get("text", "")
        if not txt:
            return
        cur = LIVE["cur"]
        if d.get("stream") and cur and cur["who"] == who:
            cur["text"] += txt
        else:
            LIVE["cur"] = {"who": who, "text": txt, "t": time.time()}
            LIVE["msgs"].append(LIVE["cur"])
            LIVE["msgs"] = LIVE["msgs"][-40:]
    elif kind == "turn_end":
        if LIVE["cur"]:
            LIVE["cur"]["done"] = True
        for m in LIVE["msgs"][-4:]:
            m["done"] = True
        LIVE["cur"] = None


def start_service():
    """Called when OCEAN starts: keep the server up for paired phone apps (LAN only, token required)."""
    bus.subscribe(_feed)
    from ..config import CFG
    if CFG.get("remote_devices") or CFG.get("remote_app", True):
        r = remote_control(True, _notify=False, _quiet=True)
        log.info("remote service: %s", r.get("url") or r.get("error"))


@tool("List the phones paired with OCEAN Remote, or remove (un-pair) one, e.g. a lost or old phone. A removed "
      "phone must pair again with a new PIN.",
      action=("str", "list or remove", False, ["list", "remove"]),
      name=("str", "For remove: part of the phone's name (e.g. 'Samsung'), or 'all'", False))
def remote_devices(action: str = "list", name: str = ""):
    name = (name or "").strip()
    if action == "remove":
        if name.lower() == "all":
            from ..config import CFG, save as cfg_save
            n = len(CFG.get("remote_devices") or {})
            cfg_save(remote_devices={})
            return {"removed": n}
        if not name:
            return {"error": "Which phone? Give part of its name, or 'all'."}
        return {"removed": _remove_device(name=name), "devices": remote_devices()["devices"]}
    out = []
    for dv in _devices():
        seen = time.strftime("%d %b %H:%M", time.localtime(dv["seen"])) if dv["seen"] else "not since OCEAN started"
        out.append({"name": dv["name"], "paired": dv["added"], "last_used": seen})
    return {"devices": out}


def _watch():
    while ST["server"]:
        time.sleep(30)
        from ..config import CFG
        if CFG.get("remote_devices"):
            continue
        if ST["last"] and time.time() - ST["last"] > IDLE_OFF:
            log.info("remote control idle -> off")
            remote_control(False)
            bus.emit("toast", text="📱 Remote control auto-off (30 min idle)")


@tool("REMOTE CONTROL: let the owner control this laptop and OCEAN from their phone — on the same Wi-Fi OR from "
      "anywhere over the internet (OCEAN phone app): live screen with pointer, tap/double-tap/drag, touchpad mode, "
      "shortcuts, Hindi typing, clipboard sync, send files phone->laptop (Downloads/OCEAN Phone), volume/brightness, "
      "lock/screen-off/sleep, multi-monitor, OCEAN commands. Returns the 'OCEAN code' the app uses to connect from "
      "outside (tell it when asked) and a pairing PIN.",
      on=("bool", "true = start, false = stop", False))
def remote_control(on: bool = True, _notify: bool = True, _quiet: bool = False):
    from . import tunnel
    if not on:
        tunnel.stop()
        srv = ST["server"]
        ST.update(server=None, pin="", token="", fails=0, url="")
        if srv:
            threading.Thread(target=srv.shutdown, daemon=True).start()
        return {"remote_control": False}
    if ST["server"]:
        net = tunnel.start(PORT)
        return {"remote_control": True, "url": ST["url"], "pin": ST["pin"], "ocean_code": tunnel.code(), "internet": net}
    ST.update(pin="" if _quiet else f"{secrets.randbelow(10**6):06d}", token="", fails=0, last=time.time())
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    except OSError as e:
        return {"error": f"port {PORT} busy: {e}"}
    ST["server"] = srv
    ST["url"] = f"http://{_ip()}:{PORT}"
    threading.Thread(target=srv.serve_forever, daemon=True, name="remote").start()
    threading.Thread(target=_watch, daemon=True).start()
    net = tunnel.start(PORT)
    if _quiet:
        return {"remote_control": True, "url": ST["url"], "internet": net}
    bus.emit("toast", text=f"📱 Remote: {ST['url']}  PIN {ST['pin']}")
    try:
        from . import phone
        if _notify:
            phone.send(f"📱 OCEAN Remote ON\nPhone (same Wi-Fi) par kholo: {ST['url']}\nPIN: {ST['pin']}\n(30 min idle par band)")
    except Exception:
        pass
    return {"remote_control": True, "url": ST["url"], "pin": ST["pin"], "ocean_code": tunnel.code(), "internet": net,
            "say": "Tell the user the PIN (also sent to Telegram). In the OCEAN phone app they can connect on the same "
                   "Wi-Fi, or from anywhere by typing the OCEAN code."}
