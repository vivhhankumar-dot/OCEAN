"""Owner voice ID (free, offline): a small speaker-encoder network (Resemblyzer's, converted to ONNX) turns ~1.5 s
of speech into a 256-number 'voice fingerprint'. The owner records ~15 s once (voice_enroll); after that only a
voice that matches wakes OCEAN or reaches Gemini — other people and singers in songs are ignored.
Nothing is uploaded; the fingerprint stays in ~/.ocean/voice_owner.npy."""
import threading
import time
from pathlib import Path

import numpy as np

from .config import CFG, DATA_DIR, resource_dir
from .core import tool, log, bus

SR = 16000
OWNER = Path(DATA_DIR) / "voice_owner.npy"
STATS = Path(DATA_DIR) / "voice_owner.json"


def _asset(name):
    for p in (resource_dir() / "assets" / name, Path(__file__).parent / "assets" / name):
        if p.exists():
            return p
    return None


class VoiceID:
    def __init__(self):
        self.sess = None
        self.mel = None
        self.owner = None
        self.lock = threading.Lock()

    # ---------------------------------------------------------------- model
    def _load(self):
        if self.sess is not None:
            return True
        m, b = _asset("voice_encoder.onnx"), _asset("voice_mel40.npy")
        if not m or not b:
            log.warning("voice id model missing")
            return False
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = 2
        self.sess = ort.InferenceSession(str(m), o, providers=["CPUExecutionProvider"])
        self.mel = np.load(b)                                   # (40, 201) mel filterbank
        return True

    def _mels(self, pcm16: np.ndarray):
        x = pcm16.astype(np.float32) / 32768.0
        # keep only voiced 30 ms frames (drop silence) and normalise loudness like Resemblyzer (-30 dBFS)
        fr = 480
        n = len(x) // fr
        if n == 0:
            return None
        frames = x[: n * fr].reshape(n, fr)
        rms = np.sqrt((frames ** 2).mean(1) + 1e-12)
        voiced = frames[rms > max(0.01, np.median(rms) * 0.6)]
        if len(voiced) < 20:                                    # < 0.6 s of speech
            return None
        x = voiced.reshape(-1)
        x = x * (10 ** (-30 / 20) / (np.sqrt((x ** 2).mean()) + 1e-9))
        # librosa-compatible STFT: n_fft 400, hop 160, hann, centred, power spectrum -> 40 mel bands
        pad = 200
        x = np.pad(x, (pad, pad), mode="reflect")
        win = np.hanning(401)[:-1].astype(np.float32)
        idx = np.arange(400)[None, :] + 160 * np.arange(1 + (len(x) - 400) // 160)[:, None]
        spec = np.abs(np.fft.rfft(x[idx] * win, n=400, axis=1)) ** 2   # (frames, 201)
        return (spec @ self.mel.T).astype(np.float32)           # (frames, 40)

    def embed(self, pcm: bytes):
        if not self._load():
            return None
        a = np.frombuffer(pcm, np.int16)
        mels = self._mels(a)
        if mels is None:
            return None
        win, step = 160, 80
        if len(mels) < win:
            mels = np.pad(mels, ((0, win - len(mels)), (0, 0)))
        parts = np.stack([mels[i:i + win] for i in range(0, len(mels) - win + 1, step)])
        with self.lock:
            e = self.sess.run(None, {self.sess.get_inputs()[0].name: parts})[0]
        e = e.mean(0)
        return e / (np.linalg.norm(e) + 1e-9)

    # ---------------------------------------------------------------- owner
    def enrolled(self):
        if not CFG.get("voice_id", True):
            return False
        if self.owner is None and OWNER.exists():
            self.owner = np.load(OWNER)
        return self.owner is not None

    def threshold(self):
        """Cut-off learned from the owner's own enrolment (how much their voice varies), else 0.76."""
        if CFG.get("voice_threshold"):
            return float(CFG["voice_threshold"])
        try:
            import json
            return float(json.loads(STATS.read_text())["threshold"])
        except Exception:
            return 0.76

    def score(self, pcm: bytes):
        if not self.enrolled():
            return None
        e = self.embed(pcm)
        if e is None:
            return None
        return float(np.dot(e, self.owner))

    def is_owner(self, pcm: bytes):
        """True if the audio is the owner (or there is too little speech to judge -> let it through)."""
        s = self.score(pcm)
        if s is None:
            return True
        ok = s >= self.threshold()
        log.debug("voice id score %.2f -> %s", s, ok)
        return ok


VOICE = VoiceID()
_ENROLL = {"on": False, "buf": [], "until": 0.0}


def feed_enroll(pcm: bytes):
    """Called by the mic while enrolment is recording."""
    if _ENROLL["on"]:
        _ENROLL["buf"].append(pcm)


@tool("Teach OCEAN the owner's voice (Voice ID). Records ~15 seconds from the mic while the owner talks normally "
      "(e.g. reads a few lines aloud). After this only the owner's voice wakes OCEAN or reaches her brain; other "
      "people and singers in songs are ignored. Tell the owner to start speaking right away and keep talking.",
      seconds=("int", "How long to record (default 15)", False))
def voice_enroll(seconds: int = 15):
    if not VOICE._load():
        return {"error": "Voice ID model is missing from this build"}

    def run():
        _ENROLL.update(on=True, buf=[], until=time.time() + int(seconds))
        bus.emit("toast", text=f"🎙 Recording your voice for {int(seconds)} s — keep talking…")
        time.sleep(int(seconds))
        _ENROLL["on"] = False
        pcm = b"".join(_ENROLL["buf"])
        a = np.frombuffer(pcm, np.int16)
        # several 3-s pieces -> average fingerprint (more robust)
        embs = []
        for i in range(0, max(1, len(a) - SR * 3 + 1), SR * 2):
            e = VOICE.embed(a[i:i + SR * 3].tobytes())
            if e is not None:
                embs.append(e)
        if len(embs) < 3:
            bus.emit("toast", text="⚠️ Couldn't hear enough speech. Say 'enroll my voice' again and keep talking.")
            return
        m = np.mean(embs, 0)
        m = m / np.linalg.norm(m)
        np.save(OWNER, m)
        VOICE.owner = m
        # how similar 2-s pieces of the owner's own voice are to the fingerprint -> personal cut-off
        sc = []
        for i in range(0, max(1, len(a) - SR * 2 + 1), SR):
            e = VOICE.embed(a[i:i + SR * 2].tobytes())
            if e is not None:
                sc.append(float(np.dot(e, m)))
        if sc:
            import json
            mu, sd = float(np.mean(sc)), float(np.std(sc))
            thr = float(min(0.82, max(0.66, mu - 2.2 * sd - 0.02)))
            STATS.write_text(json.dumps({"mean": mu, "std": sd, "threshold": thr, "n": len(sc)}))
            log.info("voice id enrolled: mean %.2f std %.2f -> threshold %.2f", mu, sd, thr)
        bus.emit("toast", text="✅ Voice ID ready — now I only listen to your voice")
        bus.emit("system_say", text="(System: the owner's voice is now enrolled. Tell them briefly that from now on "
                                    "you only respond to their voice.)")
    threading.Thread(target=run, daemon=True, name="enroll").start()
    return {"recording": int(seconds), "say": "Tell the owner: speak normally now (read anything aloud) until I say done."}


@tool("Turn Voice ID (only the owner's voice) on or off, or forget the enrolled voice.",
      action=("str", "on / off / forget", True, ["on", "off", "forget"]))
def voice_id(action: str):
    from .config import save
    if action == "forget":
        OWNER.unlink(missing_ok=True)
        STATS.unlink(missing_ok=True)
        VOICE.owner = None
        return {"voice_id": "forgotten"}
    save(voice_id=(action == "on"))
    return {"voice_id": action, "enrolled": OWNER.exists()}
