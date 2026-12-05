"""Offline wake word "Ocean" (Vosk small English model, ~40 MB, free, runs on the laptop).
Owner's rule (4 Dec 2026): ONLY the word "Ocean" wakes her ("Ocean, ye kaam kar do"). After that she listens for
ONE sentence, closes the mic as soon as she starts working on it, answers, and waits for the next "Ocean".
While asleep, mic audio stays on the laptop. The words said together with "Ocean" are kept (the last ~2 s of
audio is handed to the brain on wake), so the start of the command is never lost."""
import io
import json
import queue
import threading
import time
import urllib.request
import zipfile

from .config import CFG, DATA_DIR
from .core import bus, log, bg, ssl_ctx

MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
MODEL_DIR = DATA_DIR / "vosk"
NAMES = ("ocean",)                       # wake name


import re  # noqa: E402

# How the English free recogniser spells the owner's Hindi "Oshan" (from real rejected wakes in ocean.log, 4 Dec 2026):
# 'shen', 'he was shen', 'hello shin', 'all shen makeup', 'oh shit', 'he share', 'hey illusion', 'he will shed'.
_OSHAN = re.compile(r"^(?:oc?ean'?s?|o?sh[aeiou]n+|o?sh[aeiou][pt]|o?sha?re|o?shed|(?:il)?lusion|[mnl]?otion|option)$")
# Second batch (4 Dec 2026 evening, 80 rejected wakes): the English model writes "Oshiyan" as
# 'he was yeah', 'he was shin open', 'was she in your', 'he or she had', "what's than you", 'oh cn', 'or cn', 'oh see'.
_STRONG = re.compile(r"^(?:(?:oh|or|a|ah|o|hey|he|the|hello|all)\s+)?(?:c\s?n|see|sean|shown|shawn|ocean'?s?|o?sh[aeiou]+[nmptdry]\w*"
                     r"|was\s+she|she\s+(?:in|an|on|en)|(?:il)?lusion|motion|notion|option|his\s+ship)\b")
_SOFT = re.compile(r"^(?:he|here)\s+(?:was(?:\s+(?:yeah|you|an|shin|shen|open)\b|$)|or\s+she|owes|share|also|yeah|will\s+shed)|^(?:what's|whats|was)(?:\s+(?:yeah|than|she|you|your)\b|$)")


def _sounds_like_ocean(text, music=False):
    """True if the sentence STARTS with something that sounds like 'Ocean/Oshan/Oshiyan'. With music playing only
    the strong forms count (song lyrics often start with 'he was / what's')."""
    t = re.sub(r"\s+", " ", text.lower()).strip()
    if any(_OSHAN.match(w) for w in t.split()[:2]) or _STRONG.match(t):
        return True
    return (not music) and bool(_SOFT.match(t))


_SNAP = {"t": 0.0}


def only_name(heard):
    """True when what he said so far is just her name ('Ocean', 'ओशन', 'hey ocean') — the command is still coming."""
    h = re.sub(r"<[^>]*>", " ", (heard or "").lower())             # <noise> markers
    t = [w for w in re.sub(r"[^\wऀ-ॿ ]", " ", h).split() if re.search(r"[a-zऀ-ॿ0-9]", w)]   # drop other scripts
    if len(t) <= 1:
        return True                                               # nothing / one stray sound: command still coming
    rest = [w for w in t if not (_OSHAN.match(w) or w in ("hey", "hi", "ok", "okay", "oh", "o", "haan", "ocean", "oceans")
                                  or re.match(r"^[ओऔ]?श[ि]?[यई]?[ान]+$|^ओशियन$|^ओशन$|^ओसन$|^ओशिन$", w))]
    return bool(t) and not rest


class Wake:
    def __init__(self):
        self.q = queue.Queue(maxsize=200)
        self.awake_until = 0.0
        self.ready = False
        self.loading = False
        self.recent = []                     # last ~2 s of mic audio (owner-voice check + replayed to the brain on wake)
        self.on_wake = None
        self.on_stop = None                  # brain hook: "stop / wait" -> cut her voice                  # brain hook: gets the recent audio so "Ocean, <command>" arrives whole
        self.wake_t = 0.0
        self.working = False                 # mic closed because she is answering
        self.in_turn = False                 # owner's command is being heard / answered: music never cuts it off

    @property
    def enabled(self):
        return bool(CFG.get("wake_word"))

    def awake(self):
        now = time.time()
        if now >= self.awake_until:
            return False
        return True

    @staticmethod
    def _music():
        try:
            from .duck import media_playing
            return media_playing()
        except Exception:
            return False

    @staticmethod
    def window():
        """Owner's rule (4 Dec 2026, night) — one command per "Ocean": after "Ocean" she listens to ONE sentence
        (up to wake_cmd_window s to say it), stops listening the moment she starts working on it, gives the result,
        and listens again only after the next "Ocean". A song / video playing changes nothing."""
        return max(8.0, float(CFG.get("wake_cmd_window", 25)))

    def keep_awake(self, secs=8):
        """While she is awake, keep a playing song quiet. The listening window itself is fixed (see window())."""
        try:
            from .duck import duck
            if self.awake():
                duck(secs=secs + 2)
        except Exception:
            pass

    def processing(self, heard=""):
        """Her reply / tool work has started: the owner's sentence is complete -> mic closed until the next "Ocean".
        If he only said "Ocean" (command still coming), the mic stays open."""
        if only_name(heard):
            return
        if self.awake_until:
            self.awake_until = 0.0
            self.working = True
            log.info("wake: command heard - mic closed until 'Ocean'")
            bus.emit("state", state="thinking", sub="Kaam kar rahi hoon…")

    def reply_done(self, heard="", said=""):
        """Answer finished: asleep until the next "Ocean" — unless he only said "Ocean" / something cut off
        ("Haan Boss?"), or she ASKED him something ("bhej doon?"): then the mic stays open for his answer, so a
        plain "haan / yes" works without saying "Ocean" again."""
        self.working = False
        if only_name(heard) or (said or "").strip().rstrip(".!* ").endswith("?"):
            self.in_turn = True
            self.awake_until = time.time() + self.window()
            bus.emit("state", state="listening", sub="Sun rahi hoon…")
            return
        self.in_turn = False
        self.awake_until = 0.0

    def sleep(self):
        self.awake_until = 0.0

    def _snap(self, pcm):
        """Finger snap / chutki (owner's reel): a very short, sharp, high-pitched click out of quiet.
        Only a VISUAL summon (her particles burst and form her) - it never wakes the mic, so claps/keys can't."""
        try:
            import numpy as np
            x = np.frombuffer(pcm, np.int16).astype(np.float32)
            n = len(x) // 160
            if n < 3:
                return
            w = x[:n * 160].reshape(n, 160)
            r1 = np.sqrt((w * w).mean(1)) + 1.0
            z1 = (np.abs(np.diff(np.sign(w), axis=1)) > 0).mean(1)          # zero-crossing rate (snap = bright)
            hr, hz = getattr(self, "_snap_h", (np.zeros(0), np.zeros(0)))
            r, z = np.concatenate([hr, r1]), np.concatenate([hz, z1])      # keep a few 10 ms windows of history
            self._snap_h = (r[-6:], z[-6:])
            n = len(r)
            bg = getattr(self, "_snap_bg", 300.0)
            now = time.time()
            for i in range(max(1, n - len(r1) - 3), n - 3):
                if (r[i] > max(7 * bg, 1800) and r[i - 1] < 2.5 * bg and z[i] > .18
                        and r[i + 3] < .3 * r[i] and now - _SNAP["t"] > 1.5):
                    _SNAP["t"] = now                     # module-wide: one snap = one summon, even with 2 mic feeds
                    log.info("snap heard - summoning her")
                    bus.emit("snap")
                    break
            self._snap_bg = .95 * bg + .05 * float(np.median(r1))
        except Exception:
            log.debug("snap check failed", exc_info=True)

    def feed(self, pcm):
        if CFG.get("snap_summon", True):
            self._snap(pcm)
        self.recent.append(pcm)
        if len(self.recent) > 40:            # 2 s of 50 ms blocks
            self.recent.pop(0)
        if not self.ready:
            if not self.loading:
                self.loading = True
                bg(self._load)
            return
        try:
            self.q.put_nowait(pcm)
        except queue.Full:
            pass

    def _load(self):
        try:
            path = next(MODEL_DIR.glob("vosk-model-*"), None) if MODEL_DIR.exists() else None
            if not path:
                bus.emit("toast", text="⬇ Downloading the offline 'Hey OCEAN' model (40 MB, one time)…")
                data = urllib.request.urlopen(MODEL_URL, timeout=300, context=ssl_ctx()).read()
                MODEL_DIR.mkdir(parents=True, exist_ok=True)
                zipfile.ZipFile(io.BytesIO(data)).extractall(MODEL_DIR)
                path = next(MODEL_DIR.glob("vosk-model-*"))
            import vosk
            vosk.SetLogLevel(-1)
            model = vosk.Model(str(path))
            self.model = model
            self.rec = vosk.KaldiRecognizer(model, 16000, json.dumps(
                ["ocean", "hey ocean", "okay ocean", "stop", "wait", "[unk]"]))
            self.rec.SetWords(True)
            self.ready = True
            threading.Thread(target=self._run, daemon=True, name="wake").start()
            bus.emit("toast", text="👂 Say “Ocean” to wake me")
            bus.emit("state", state="idle", sub="Say “Ocean”")
        except Exception as e:
            log.exception("wake model")
            bus.emit("toast", text=f"Wake word unavailable: {e}")
        finally:
            self.loading = False

    def _stop_word(self, res):
        """'stop' / 'wait' said clearly while she is working or talking -> she stops and listens (owner: ruko ruko)."""
        if not (self.in_turn or self.working):
            return False
        words = [w for w in (res.get("result") or []) if w.get("word") in ("stop", "wait") and w.get("conf", 0) >= 0.9]
        if not words:
            return False
        log.info("wake: '%s' heard - stopping and listening", words[0]["word"])
        self.working = False
        self.in_turn = True
        self.awake_until = time.time() + self.window()
        self.wake_t = time.time()
        if self.on_stop:
            try:
                self.on_stop()
            except Exception:
                log.exception("on_stop hook")
        bus.emit("state", state="listening", sub="Ruk gayi — boliye…")
        return True

    def _hit(self, res, final):
        """Strict check: the wake name 'ocean' recognised with good confidence (songs rarely pass).
        Returns 'ocean' if heard, or '' for no wake."""
        start_only = CFG.get("wake_start_only", True)   # "Ocean, …" must START the sentence — talking ABOUT
        lead = {"hey", "hi", "ok", "okay", "o", "oh", "hello", "ae", "arey", "are"}   # name mid-sentence never wakes
        if final:
            words = res.get("result") or []
            if start_only:
                first = [w for w in words[:3]]
                while first and first[0].get("word") in lead:
                    first = first[1:]
                words = first[:1]
            conf = max((w.get("conf", 0) for w in words if w.get("word") == "ocean"), default=0)
            need = float(CFG.get("wake_conf", 0.80))
            return "ocean" if conf >= need else ""
        toks = res.get("partial", "").strip().split()
        if not toks or toks[-1] != "ocean":
            return ""
        if start_only and not (len(toks) == 1 or (len(toks) == 2 and toks[0] in lead)):
            return ""
        try:
            from .duck import media_playing
            if media_playing():
                return ""                    # music on: wait for the confident final result
        except Exception:
            pass
        return toks[-1]

    def _really(self, name="ocean"):
        """Second opinion. The wake recogniser only knows the wake name, so it squeezes ANY word into it.
        A free (full-vocabulary) recogniser on the same last ~2 s must also hear 'ocean', else it's room talk /
        the owner talking to someone else."""
        extra = ("ocean", "oceans", "ocean's")
        # The owner says it the Hindi way ("Oshan"); the English model writes that as shen / shin / shan / she
        try:
            import vosk
            free = vosk.KaldiRecognizer(self.model, 16000)
            free.AcceptWaveform(b"".join(self.recent[-40:]))
            text = (json.loads(free.FinalResult()).get("text", "") + " " +
                    json.loads(free.PartialResult()).get("partial", "")).lower()
            music = False
            try:
                from .duck import media_playing
                music = media_playing()
            except Exception:
                pass
            # Song playing: lyrics like "notion / option / illusion / shine" must NOT wake her -> only a clear
            # "Ocean" counts then. Quiet room: the Hindi "Oshan" sounds are accepted too.
            words = text.split()
            # owner (4 Dec night): broken / short words must still wake her -> a short phrase (<=3 words) right where
            # the grammar recogniser heard 'ocean' is accepted; only a long clear OTHER sentence is room talk.
            ok = (any(w in extra for w in words[:3]) or len(words) <= 3 or _sounds_like_ocean(text, music))
            if not ok:
                log.info("wake: not 'ocean' (heard %r) - ignored", text.strip()[:60])
            return ok
        except Exception:
            log.debug("wake second check failed", exc_info=True)
            return True

    def _run(self):
        was_awake = False
        while True:
            try:
                pcm = self.q.get(timeout=0.5)
            except queue.Empty:
                pcm = None
            now_awake = self.awake()
            if was_awake and not now_awake and not self.working:
                log.info("wake: nothing said after 'Ocean' - sleeping until 'Ocean'")
                bus.emit("state", state="idle", sub="Say “Ocean”")
            was_awake = now_awake
            if pcm is None:
                continue
            try:
                if self.rec.AcceptWaveform(pcm):
                    res = json.loads(self.rec.Result())
                    if self._stop_word(res):
                        continue
                    hit = self._hit(res, True)
                else:
                    hit = self._hit(json.loads(self.rec.PartialResult()), False)
                if hit and (not self.awake() or time.time() - self.wake_t > 3):
                    asleep = not self.awake()     # awake already: "Ocean, ruko" must still interrupt her voice
                    self.rec.Reset()
                    # full-vocabulary second-opinion: the tiny grammar recogniser squeezes any word into "ocean",
                    # so a free recogniser must also hear it, else it's room talk / talking to someone else.
                    if CFG.get("wake_double_check", True) and not self._really():
                        continue
                    try:                     # only the owner's voice may wake OCEAN (if a voice is enrolled)
                        from .voiceid import VOICE
                        if VOICE.enrolled() and not VOICE.is_owner(b"".join(self.recent[-20:])):
                            log.info("wake word from another voice - ignored")
                            continue
                    except Exception:
                        log.debug("voice check on wake failed", exc_info=True)
                    self.awake_until = time.time() + self.window()
                    self.owner_t = self.wake_t = time.time()
                    self.in_turn = True              # "Ocean, <command>": hers until she has answered
                    was_awake = True
                    if self.on_wake and asleep:   # awake: that audio already went to Gemini
                        try:
                            self.on_wake(list(self.recent[-40:]))   # "Ocean, <command>" — keep the words said with it
                        except Exception:
                            log.exception("on_wake hook")
                    try:
                        from .duck import media_playing
                        log.info("wake word heard: ocean%s", " (music playing)" if media_playing() else "")
                    except Exception:
                        log.info("wake word heard: ocean")
                    try:
                        from .duck import duck
                        duck(secs=14)
                    except Exception:
                        pass
                    bus.emit("wake")
                    bus.emit("state", state="listening", sub="Sun rahi hoon…")
            except Exception:
                log.exception("wake loop")


WAKE = Wake()
