"""Mic capture (16 kHz PCM) and low-latency speaker playback (24 kHz PCM) with level metering for the HUD."""
import queue
import threading
import time

import numpy as np
import sounddevice as sd

from .core import bus, log

IN_RATE, OUT_RATE = 16000, 24000
BLOCK = 800          # 50 ms


class Speaker:
    def __init__(self):
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.stream = None
        self.last_audio = 0.0
        self._lvl_t = 0

    REC = None                      # set by demo mode: wave writer that records exactly what OCEAN plays

    def start(self):
        if self.stream:
            return
        self.stream = sd.RawOutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", blocksize=1200,
                                         callback=self._cb, latency="low")
        self.stream.start()

    def _cb(self, outdata, frames, t, status):
        need = frames * 2
        with self.lock:
            chunk = bytes(self.buf[:need])
            del self.buf[:need]
        if len(chunk) < need:
            chunk += b"\x00" * (need - len(chunk))
        else:
            self.last_audio = time.time()
        outdata[:] = chunk
        if Speaker.REC is not None:
            try:
                Speaker.REC.writeframes(chunk)
            except Exception:
                pass
        now = time.time()
        if now - self._lvl_t > 0.05 and any(chunk[:64]):
            self._lvl_t = now
            a = np.frombuffer(chunk, np.int16).astype(np.float32)
            bus.emit("level", v=min(1.0, float(np.sqrt(np.mean(a * a))) / 6000))

    def play(self, pcm: bytes):
        self.start()
        with self.lock:
            self.buf.extend(pcm)
        if Speaker.REC is None and not getattr(self, "_reaper", None):
            self._reaper = threading.Thread(target=self._reap, daemon=True)
            self._reaper.start()

    def _reap(self):
        """Close the output stream after 4 s of silence so Windows' audio engine (audiodg) can rest."""
        while True:
            time.sleep(1)
            with self.lock:
                idle = not self.buf and time.time() - self.last_audio > 4
            if idle and self.stream:
                try:
                    self.stream.stop()
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
                self._reaper = None
                return

    def clear(self):
        with self.lock:
            self.buf.clear()

    @property
    def speaking(self):
        with self.lock:
            pending = len(self.buf)
        return pending > 0 or time.time() - self.last_audio < 0.35


class Denoiser:
    """Noise cancellation + auto gain for the mic (owner's ask, 4 Dec 2026: "toote-phoote words bhi sahi se padhe").
    Light spectral noise gate (numpy FFT, ~0.3 ms per 50 ms block — RNNoise was tried but costs ~35% of a core on
    this i3): it learns the steady room noise (fan, AC, traffic hum) per frequency and removes it, keeps speech, and
    a slow automatic gain lifts quiet / broken words. 16 kHz in -> 16 kHz out, 16 ms delay."""
    N, HOP = 512, 256

    def __init__(self):
        n = np.arange(self.N)
        self.win = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * n / self.N)).astype(np.float32)   # sqrt-Hann, 50% OLA = 1
        self.inbuf = np.zeros(self.N, np.float32)
        self.ola = np.zeros(self.N, np.float32)
        self.pending = np.zeros(0, np.float32)
        self.fifo = np.zeros(self.HOP, np.float32)      # 16 ms latency
        self.noise = None
        self.g = np.ones(self.N // 2 + 1, np.float32)
        self.gain = 1.0
        self.vad = 0.0

    def _frame(self, hop):
        self.inbuf = np.concatenate([self.inbuf[self.HOP:], hop])
        X = np.fft.rfft(self.inbuf * self.win)
        P = (X.real ** 2 + X.imag ** 2).astype(np.float32) + 1e-6
        if self.noise is None:
            self.noise, self.ps, self.nf = P.copy(), P.copy(), 0
        self.nf += 1
        self.ps = 0.6 * self.ps + 0.4 * P                         # smoothed power (raw per-bin power jumps a lot)
        # noise tracker: follows the smoothed power down quickly, up very slowly (speech doesn't become "noise");
        # the first ~0.5 s just learns the room
        up = 0.2 if self.nf < 30 else 0.004
        self.noise = np.where(self.ps < self.noise, 0.9 * self.noise + 0.1 * self.ps,
                              (1 - up) * self.noise + up * self.ps)
        nz = 1.4 * self.noise                                     # min-tracking under-estimates the mean
        snr = float(self.ps.sum() / nz.sum())
        self.vad = 0.8 * self.vad + 0.2 * (1.0 if snr > 4.0 and self.nf > 30 else 0.0)
        g = np.maximum(0.12, 1.0 - 1.3 * nz / P)                  # spectral subtraction gain, 12% floor (no "musical" holes)
        self.g = 0.5 * self.g + 0.5 * g                           # smooth over time
        y = np.fft.irfft(X * self.g, self.N).astype(np.float32) * self.win
        self.ola += y
        out = self.ola[:self.HOP].copy()
        self.ola = np.concatenate([self.ola[self.HOP:], np.zeros(self.HOP, np.float32)])
        return out

    def process(self, pcm: bytes) -> bytes:
        x = np.frombuffer(pcm, np.int16).astype(np.float32)
        self.pending = np.concatenate([self.pending, x])
        outs = [self.fifo]
        while len(self.pending) >= self.HOP:
            outs.append(self._frame(self.pending[:self.HOP]))
            self.pending = self.pending[self.HOP:]
        y = np.concatenate(outs)
        out, self.fifo = y[:len(x)], y[len(x):]
        # automatic gain: only while speaking, slow, capped (no pumping, no boosted hiss)
        rms = float(np.sqrt(np.mean(out * out))) + 1e-3
        if self.vad > 0.5 and rms > 120:
            self.gain += (min(5.0, max(1.0, 3000.0 / rms)) - self.gain) * 0.15
        elif self.vad < 0.2:
            self.gain += (1.0 - self.gain) * 0.12
        return np.clip(out * self.gain, -32768, 32767).astype(np.int16).tobytes()


class Mic:
    def __init__(self, on_chunk):
        self.on_chunk = on_chunk
        self.stream = None
        self.enabled = False
        self._lvl_t = 0
        self.dn = None

    def start(self):
        if self.stream:
            return
        from .config import CFG
        self.dn = None
        if CFG.get("noise_cancel", True):
            try:
                self.dn = Denoiser()
                log.info("mic: noise cancellation on (spectral gate + auto gain)")
            except Exception:
                log.exception("noise cancellation unavailable - plain mic")
        try:
            self.stream = sd.RawInputStream(samplerate=IN_RATE, channels=1, dtype="int16", blocksize=BLOCK,
                                            callback=self._cb)
            self.stream.start()
        except Exception as e:
            log.exception("mic failed")
            bus.emit("toast", text=f"Microphone error: {e}")

    def _cb(self, indata, frames, t, status):
        if not self.enabled:
            return
        data = bytes(indata)
        if self.dn is not None:
            try:
                data = self.dn.process(data)
            except Exception:
                log.exception("denoise failed - plain mic from now on")
                self.dn = None
        now = time.time()
        if now - self._lvl_t > 0.08:
            self._lvl_t = now
            a = np.frombuffer(data, np.int16).astype(np.float32)
            rms = float(np.sqrt(np.mean(a * a)))
            if rms > 400:
                bus.emit("level", v=min(1.0, rms / 5000))
        self.on_chunk(data)

    def stop(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None


def mp3_to_pcm24k(mp3: bytes) -> bytes:
    import miniaudio
    dec = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=OUT_RATE)
    return dec.samples.tobytes()
