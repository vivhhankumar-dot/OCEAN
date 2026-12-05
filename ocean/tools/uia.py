"""Windows UI Automation helpers (free, instant, no AI call): find links / buttons / fields on screen by their real
names, the way screen readers do, and click or invoke them. Used by click_on (before falling back to vision),
the YouTube ad-skipper and YouTube play/pause/next."""
import ctypes
import re
import threading

from ..core import log

_L = threading.local()
CT = {"button": 50000, "checkbox": 50002, "combobox": 50003, "edit": 50004, "link": 50005, "image": 50006,
      "listitem": 50007, "menuitem": 50011, "radio": 50013, "tab": 50019, "treeitem": 50024, "splitbutton": 50031, "dataitem": 50029}
CLICKABLE = [CT[k] for k in ("button", "link", "menuitem", "listitem", "tab", "checkbox", "radio", "edit",
                             "combobox", "treeitem", "splitbutton")]
STOP = {"the", "a", "an", "on", "click", "button", "link", "par", "pe", "ko", "wala", "waala", "option", "please",
        "karo", "kar", "do", "tab", "icon", "of", "to", "se", "me", "mein", "this", "that"}
ORD = {"first": 1, "1st": 1, "pehla": 1, "pehle": 1, "second": 2, "2nd": 2, "dusra": 2, "doosra": 2, "dusre": 2,
       "third": 3, "3rd": 3, "teesra": 3, "tisra": 3, "fourth": 4, "4th": 4, "chautha": 4, "fifth": 5, "5th": 5,
       "last": -1, "aakhri": -1}


def _uia():
    u = getattr(_L, "u", None)
    if u is None:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:                                   # bundled in the exe (build.ps1 collects comtypes.gen)
            from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation
        except ImportError:
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation
        u = _L.u = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
    return u


def _types_cond(u, types):
    c = None
    for t in types:
        p = u.CreatePropertyCondition(30003, t)            # UIA_ControlTypePropertyId
        c = p if c is None else u.CreateOrCondition(c, p)
    return c


def elements(hwnd=None, types=None):
    """[(name, control_type, (l, t, r, b), element)] of visible clickable things in a window (foreground by default).
    Uses one cached bulk query (name/type/rect/offscreen fetched together) — ~20x faster on big apps."""
    u = _uia()
    hwnd = hwnd or ctypes.windll.user32.GetForegroundWindow()
    root = u.ElementFromHandle(hwnd)
    cond = _types_cond(u, types or CLICKABLE)
    try:
        cr = u.CreateCacheRequest()
        for pid in (30005, 30003, 30001, 30022):          # Name, ControlType, BoundingRectangle, IsOffscreen
            cr.AddProperty(pid)
        arr = root.FindAllBuildCache(4, cond, cr)
        cached = True
    except Exception:
        arr = root.FindAll(4, cond)
        cached = False
    out = []
    for i in range(arr.Length):
        e = arr.GetElement(i)
        try:
            if cached:
                off, r, name, ct = e.CachedIsOffscreen, e.CachedBoundingRectangle, e.CachedName, e.CachedControlType
            else:
                off, r, name, ct = e.CurrentIsOffscreen, e.CurrentBoundingRectangle, e.CurrentName, e.CurrentControlType
            if off or r.right - r.left < 3 or r.bottom - r.top < 3:
                continue
            out.append(((name or "").strip(), ct, (r.left, r.top, r.right, r.bottom), e))
        except Exception:
            continue
    return out


def _words(s):
    return [w for w in re.findall(r"[\w']+", s.lower()) if w not in STOP]


def find(target, hwnd=None):
    """Best on-screen element for a spoken description. Returns (name, (cx, cy), element) or None."""
    r = _find(target, hwnd)
    if r is None:                       # browsers switch their page accessibility on at the first query: retry once
        import time
        time.sleep(0.8)
        r = _find(target, hwnd)
    return r


def _find(target, hwnd=None):
    els = elements(hwnd)
    if not els:
        return None
    t = target.lower()
    want = _words(t)
    # "first link", "second video", "dusra result" -> Nth link in the page content (top-to-bottom)
    n = next((ORD[w] for w in re.findall(r"[\w']+", t) if w in ORD), None)
    if n is not None and len([w for w in want if w not in ORD]) <= 2:
        import ctypes.wintypes as wt
        win = wt.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd or ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(win))
        links = [e for e in els if e[1] == CT["link"] and len(e[0]) > 3 and e[2][1] > win.top + 130]
        links.sort(key=lambda e: (e[2][1] // 12, e[2][0]))
        seen, uniq = set(), []
        for e in links:                                          # same result often has 2-3 links: keep one
            k = e[0][:40]
            if k not in seen:
                seen.add(k)
                uniq.append(e)
        if uniq and abs(n) <= len(uniq):
            e = uniq[n - 1] if n > 0 else uniq[-1]
            l, tp, r, b = e[2]
            return e[0], ((l + r) // 2, (tp + b) // 2), e[3]
    if not want:
        return None
    best, score = None, 0.0
    for name, ct, (l, tp, r, b), el in els:
        nm = name.lower()
        if not nm:
            continue
        if t.strip() == nm:
            s = 3.0
        else:
            hit = sum(1 for w in want if w in nm)
            s = hit / len(want) + (0.3 if nm.startswith(want[0]) else 0) - min(len(nm), 200) / 2000
        if s > score:
            best, score = (name, ((l + r) // 2, (tp + b) // 2), el), s
    return best if score >= 0.6 else None


def invoke(el):
    """Press a button/link without moving the mouse or stealing focus."""
    try:
        from comtypes.gen.UIAutomationClient import IUIAutomationInvokePattern
        p = el.GetCurrentPattern(10000)                          # UIA_InvokePatternId
        p.QueryInterface(IUIAutomationInvokePattern).Invoke()
        return True
    except Exception as e:
        log.debug("uia invoke: %s", e)
        return False


def press_named(hwnd, *starts):
    """Invoke the first button in the window whose name starts with one of `starts` (case-insensitive)."""
    for name, ct, rect, el in elements(hwnd, [CT["button"]]):
        nm = name.lower()
        if any(nm.startswith(s.lower()) for s in starts):
            return name if invoke(el) else None
    return None


def force_front(h, tries=4):
    """Really bring a window to the front (Windows normally refuses this for background apps): restore it, briefly
    make it top-most, attach to the current foreground thread's input, then focus it. True when it is in front."""
    import time
    U = ctypes.windll.user32
    K = ctypes.windll.kernel32
    for _ in range(tries):
        if U.IsIconic(h) or not U.IsWindowVisible(h):
            U.ShowWindow(h, 9)
        fg = U.GetForegroundWindow()
        me = K.GetCurrentThreadId()
        t_fg = U.GetWindowThreadProcessId(fg, None) if fg else 0
        t_h = U.GetWindowThreadProcessId(h, None)
        try:
            if t_fg and t_fg != me:
                U.AttachThreadInput(me, t_fg, True)
            if t_h != me:
                U.AttachThreadInput(me, t_h, True)
            U.keybd_event(0x12, 0, 0, 0)                     # Alt tap: allowed to change foreground
            U.keybd_event(0x12, 0, 2, 0)
            U.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0043)       # HWND_TOPMOST, NOMOVE|NOSIZE|SHOWWINDOW
            U.SetWindowPos(h, -2, 0, 0, 0, 0, 0x0043)       # back to normal z-order (stays on top for now)
            U.BringWindowToTop(h)
            U.SetForegroundWindow(h)
            U.SetFocus(h)
        finally:
            if t_fg and t_fg != me:
                U.AttachThreadInput(me, t_fg, False)
            if t_h != me:
                U.AttachThreadInput(me, t_h, False)
        time.sleep(0.3)
        if U.GetForegroundWindow() == h:
            return True
    return U.GetForegroundWindow() == h
