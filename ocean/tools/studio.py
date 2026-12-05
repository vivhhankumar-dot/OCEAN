"""OCEAN Studio — free video / image editing on the laptop (no API keys, no internet needed after setup).

Engines (all free, open-source):
  * FFmpeg ............ convert, trim, merge, resize to Reel/Short/YouTube, compress, speed, music, GIF, photo
                        animation (Ken Burns), photos -> video slideshow
  * auto-editor ....... (github.com/WyattBlue/auto-editor) cuts the silent / dead parts out of a video
  * faster-whisper .... (github.com/SYSTRAN/faster-whisper) auto captions in Hindi / English / Hinglish, burned in
                        with a word-highlight style
  * rembg ............. (github.com/danielgatis/rembg) removes photo backgrounds
  * Real-ESRGAN ....... (github.com/xinntao/Real-ESRGAN, ncnn-vulkan build) 4x image upscale on the laptop GPU
The Python engines live in their own venv (~/.ocean/studio-venv) so OCEAN.exe stays small; studio_setup installs it.
Results go to Videos/OCEAN Studio (or Pictures/OCEAN Studio) and are opened.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from ..config import DATA_DIR
from ..core import tool, log

NOWIN = 0x08000000
SV = DATA_DIR / "studio-venv"
SVPY = SV / "Scripts" / "python.exe"
ESRGAN = DATA_DIR / "bin" / "realesrgan" / "realesrgan-ncnn-vulkan.exe"
FORMATS = {"reel": (1080, 1920), "short": (1080, 1920), "9:16": (1080, 1920), "tiktok": (1080, 1920),
           "youtube": (1920, 1080), "16:9": (1920, 1080), "landscape": (1920, 1080),
           "square": (1080, 1080), "1:1": (1080, 1080), "post": (1080, 1350), "4:5": (1080, 1350)}


# ---------- helpers ----------
def _ff(name="ffmpeg"):
    w = shutil.which(name)
    if w:
        return w
    for x in Path(os.environ.get("LOCALAPPDATA", "")).glob(f"Microsoft/WinGet/Packages/*FFmpeg*/*/bin/{name}.exe"):
        return str(x)
    raise RuntimeError("FFmpeg nahi mila — 'winget install Gyan.FFmpeg' se install karna hoga")


def _run(cmd, timeout=3600):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="ignore",
                       timeout=timeout, creationflags=NOWIN)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "failed").strip()[-600:])
    return p.stdout


def _src(path: str) -> Path:
    from .files import resolve
    p = resolve(path)
    if not p.exists():
        raise FileNotFoundError(f"file nahi mili: {path}")
    return p


def _out(src: Path | None, tag: str, ext: str, pictures=False) -> Path:
    from .files import known_folders
    k = known_folders()
    d = k.get("pictures" if pictures else "videos", Path.home()) / "OCEAN Studio"
    d.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w-]+", "_", src.stem if src else "ocean")[:40]
    return d / f"{stem}_{tag}_{time.strftime('%H%M%S')}.{ext.lstrip('.')}"


def _dur(p: Path) -> float:
    try:
        return float(_run([_ff("ffprobe"), "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", p], 60))
    except Exception:
        return 0.0


def _has_audio(p: Path) -> bool:
    try:
        return "audio" in _run([_ff("ffprobe"), "-v", "quiet", "-show_entries", "stream=codec_type", "-of",
                                "csv=p=0", p], 60)
    except Exception:
        return False


def _done(p: Path, **extra):
    try:
        os.startfile(str(p))
    except Exception:
        pass
    return {"saved": str(p), "seconds": round(_dur(p), 1) if p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")
            else None, **extra}


def _venv_ok():
    return SVPY.exists()


ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]


# ---------- setup ----------
@tool("Install / repair OCEAN Studio's free editing engines (auto captions, background remover, silence cutter). "
      "Takes 2-5 min once. Use if a studio tool says the engines are missing.")
def studio_setup():
    py = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python312" / "python.exe"
    if not py.exists():
        py = Path(shutil.which("python") or "python")
    if not SVPY.exists():
        _run([py, "-m", "venv", SV], 600)
    _run([SVPY, "-m", "pip", "install", "-q", "--upgrade", "pip"], 600)
    _run([SVPY, "-m", "pip", "install", "-q", "rembg[cpu]", "auto-editor", "faster-whisper", "pillow"], 3000)
    return {"ready": True, "engines": ["faster-whisper", "rembg", "auto-editor"], "upscaler": ESRGAN.exists()}


@tool("What OCEAN Studio can do + which engines are installed.")
def studio_status():
    ok = _venv_ok()
    return {"ffmpeg": bool(shutil.which("ffmpeg") or True), "python_engines": ok, "upscaler_4x": ESRGAN.exists(),
            "can": ["convert any video/audio format", "trim / cut", "merge clips", "resize to Reel/Short/YouTube",
                    "compress to a size", "speed up / slow down", "add background music", "video -> GIF",
                    "remove silent parts (auto-editor)", "auto captions Hindi/English (burned in)",
                    "remove photo background", "upscale photo 4x", "animate a photo (zoom/pan)",
                    "photos -> video slideshow with music"]}


# ---------- video tools ----------
@tool("Convert a video/audio file to another format: mp4, mov, mkv, webm, avi, gif, mp3, wav, m4a (e.g. 'is video ko "
      "mp3 bana do', 'mov ko mp4 karo').", file=("str", "File path or name"),
      to=("str", "Target format: mp4|mov|mkv|webm|avi|gif|mp3|wav|m4a"))
def video_convert(file: str, to: str):
    src = _src(file)
    to = to.lower().strip(". ")
    out = _out(src, "conv", to)
    if to == "gif":
        return video_to_gif(file)
    if to in ("mp3", "wav", "m4a"):
        args = {"mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"], "wav": ["-vn"], "m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"]}[to]
    elif to == "webm":
        args = ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-c:a", "libopus"]
    else:
        args = ENC + ["-c:a", "aac", "-b:a", "192k"]
    _run([_ff(), "-y", "-i", src, *args, out])
    return _done(out)


@tool("Trim / cut a part of a video (keep from start to end). Times like '0:05', '12', '1:02.5'.",
      file=("str", "Video path or name"), start=("str", "Start time"), end=("str", "End time (blank = till the end)", False))
def video_trim(file: str, start: str, end: str = ""):
    src = _src(file)
    out = _out(src, "trim", "mp4")
    cmd = [_ff(), "-y", "-ss", start, "-i", src] + (["-to", str(_secs(end) - _secs(start))] if end else []) + ENC + ["-c:a", "aac", out]
    _run(cmd)
    return _done(out)


def _secs(t: str) -> float:
    parts = [float(x) for x in str(t).strip().split(":")]
    s = 0.0
    for x in parts:
        s = s * 60 + x
    return s


@tool("Join / merge several videos into one (in the given order). They are resized to the first one's size.",
      files=("list", "Video paths/names in order"), format=("str", "Output shape: reel | youtube | square (default: like the first)", False))
def video_merge(files: list, format: str = ""):
    srcs = [_src(f) for f in files]
    if len(srcs) < 2:
        return {"error": "kam se kam 2 videos chahiye"}
    w, h = FORMATS.get((format or "").lower(), (0, 0))
    if not w:
        info = _run([_ff("ffprobe"), "-v", "quiet", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                     "-of", "csv=p=0", srcs[0]], 60).strip().split(",")
        w, h = int(info[0]) // 2 * 2, int(info[1]) // 2 * 2
    cmd, fl = [_ff(), "-y"], ""
    for s in srcs:
        cmd += ["-i", s]
    for i, s in enumerate(srcs):
        fl += (f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
               f"setsar=1,fps=30[v{i}];")
        fl += (f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}];" if _has_audio(s)
               else f"anullsrc=r=44100:cl=stereo,atrim=0:{_dur(s):.3f}[a{i}];")
    fl += "".join(f"[v{i}][a{i}]" for i in range(len(srcs))) + f"concat=n={len(srcs)}:v=1:a=1[v][a]"
    out = _out(srcs[0], "merged", "mp4")
    _run(cmd + ["-filter_complex", fl, "-map", "[v]", "-map", "[a]", *ENC, "-c:a", "aac", out])
    return _done(out, clips=len(srcs))


@tool("Resize a video for a platform WITHOUT cutting anything off: reel/short/tiktok (9:16), youtube (16:9), square, "
      "post (4:5). Empty space is filled with a blurred copy of the video (looks pro).",
      file=("str", "Video path or name"), format=("str", "reel | youtube | square | post"))
def video_resize(file: str, format: str = "reel"):
    src = _src(file)
    w, h = FORMATS.get(format.lower(), (1080, 1920))
    fl = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=28:2,eq=brightness=-0.08[bg];"
          f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    out = _out(src, format.lower().replace(":", "x"), "mp4")
    _run([_ff(), "-y", "-i", src, "-filter_complex", fl, "-map", "[v]", "-map", "0:a?", *ENC, "-c:a", "aac", out])
    return _done(out, size=f"{w}x{h}")


@tool("Compress a video to a smaller file size (e.g. for WhatsApp / email: 'isko 15 MB ka bana do').",
      file=("str", "Video path or name"), target_mb=("int", "Wanted size in MB (default 20)", False))
def video_compress(file: str, target_mb: int = 20):
    src = _src(file)
    d = max(_dur(src), 1.0)
    kbps = max(int(target_mb * 8192 / d) - 128, 150)
    out = _out(src, f"{target_mb}MB", "mp4")
    scale = ["-vf", "scale='min(1280,iw)':-2"] if kbps < 1500 else []
    _run([_ff(), "-y", "-i", src, *scale, "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k",
          "-maxrate", f"{int(kbps * 1.3)}k", "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac",
          "-b:a", "96k", "-movflags", "+faststart", out])
    return _done(out, mb=round(out.stat().st_size / 1048576, 1))


@tool("Speed up or slow down a video (0.25x - 4x), audio pitch stays natural.",
      file=("str", "Video path or name"), speed=("str", "e.g. 2 for 2x fast, 0.5 for slow motion"))
def video_speed(file: str, speed: str):
    src = _src(file)
    f = max(0.25, min(float(speed), 4.0))
    at, x = [], f
    while x > 2.0:
        at.append("atempo=2.0"); x /= 2.0
    while x < 0.5:
        at.append("atempo=0.5"); x /= 0.5
    at.append(f"atempo={x:.4f}")
    out = _out(src, f"{f}x", "mp4")
    cmd = [_ff(), "-y", "-i", src, "-filter:v", f"setpts={1 / f:.5f}*PTS"]
    cmd += (["-filter:a", ",".join(at)] if _has_audio(src) else ["-an"])
    _run(cmd + ENC + ["-c:a", "aac", out])
    return _done(out)


@tool("Add background music to a video (music is looped/cut to fit, lowered under the voice, fades out at the end).",
      file=("str", "Video path or name"), music=("str", "Music file path or name"),
      volume=("int", "Music loudness 5-100 (default 18)", False), keep_original=("bool", "Keep the video's own sound (default true)", False))
def video_add_music(file: str, music: str, volume: int = 18, keep_original: bool = True):
    src, mus = _src(file), _src(music)
    d = _dur(src)
    v = max(5, min(int(volume or 18), 100)) / 100
    m = f"[1:a]aloop=loop=-1:size=2e9,atrim=0:{d:.2f},volume={v},afade=t=out:st={max(d - 2, 0):.2f}:d=2[m]"
    if keep_original and _has_audio(src):
        fl = m + ";[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
    else:
        fl = m + ";[m]anull[a]"
    out = _out(src, "music", "mp4")
    _run([_ff(), "-y", "-i", src, "-i", mus, "-filter_complex", fl, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
          "-c:a", "aac", "-b:a", "192k", "-shortest", out])
    return _done(out)


@tool("Make a GIF from a video (or a part of it).", file=("str", "Video path or name"),
      start=("str", "Start time (default 0)", False), seconds=("int", "Length in seconds (default 5)", False),
      width=("int", "GIF width px (default 480)", False))
def video_to_gif(file: str, start: str = "0", seconds: int = 5, width: int = 480):
    src = _src(file)
    out = _out(src, "gif", "gif")
    fl = f"fps=15,scale={width or 480}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"
    _run([_ff(), "-y", "-ss", start or "0", "-t", str(seconds or 5), "-i", src, "-filter_complex", fl, out])
    return _done(out, mb=round(out.stat().st_size / 1048576, 1))


@tool("Take the audio out of a video as MP3.", file=("str", "Video path or name"))
def video_extract_audio(file: str):
    return video_convert(file, "mp3")


@tool("AUTO-EDIT: cut out the silent / dead parts of a talking video (jump-cut style, like YouTubers). Uses the "
      "free auto-editor engine.", file=("str", "Video path or name"),
      margin=("str", "Keep this many seconds around speech (default 0.2)", False))
def video_cut_silence(file: str, margin: str = "0.2"):
    if not _venv_ok():
        return {"error": "Studio engines missing — call studio_setup first (one time)."}
    src = _src(file)
    out = _out(src, "cut", "mp4")
    ae = SV / "Scripts" / "auto-editor.exe"
    t0 = _dur(src)
    _run([ae, src, "--margin", f"{margin or '0.2'}sec", "--no-open", "-o", out], 3600)
    return _done(out, before_seconds=round(t0, 1))


# ---------- captions ----------
_WHISPER = r'''
import json, sys, wave
import numpy as np
from faster_whisper import WhisperModel
src, lang, size = sys.argv[1], sys.argv[2], sys.argv[3]
with wave.open(src, "rb") as w:          # 16 kHz mono wav made by ffmpeg -> float array (skips PyAV)
    audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
m = WhisperModel(size, device="cpu", compute_type="int8")
segs, info = m.transcribe(audio, language=None if lang == "auto" else lang, word_timestamps=True, vad_filter=True)
words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in (s.words or [])]
print(json.dumps({"lang": info.language, "words": words}, ensure_ascii=False))
'''


def _ass_time(x):
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"


def _ass(words, w, h, style):
    font = "Nirmala UI"
    size = int(h * (0.045 if h > w else 0.06))
    y = int(h * (0.30 if h > w else 0.12))
    hl = {"yellow": "&H0000E5FF&", "green": "&H0066FF33&", "pink": "&H00B469FF&"}.get(style, "&H0000E5FF&")
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding\nStyle: Cap,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,"
            "0,0,1,%d,2,2,60,60,%d,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
            "Effect, Text\n") % (w, h, font, size, max(4, size // 14), y)
    lines, cur = [], []
    for wd in words:
        cur.append(wd)
        if len(cur) >= 3 or len(" ".join(x["w"] for x in cur)) > 18 or wd["w"][-1:] in ".?!,।":
            lines.append(cur); cur = []
    if cur:
        lines.append(cur)
    ev = []
    for li, L in enumerate(lines):
        end = min(L[-1]["e"] + 0.3, lines[li + 1][0]["s"] if li + 1 < len(lines) else L[-1]["e"] + 0.6)
        for wi, wd in enumerate(L):
            we = L[wi + 1]["s"] if wi + 1 < len(L) else end
            txt = " ".join(("{\\c%s\\fscx110\\fscy110}%s{\\c&HFFFFFF&\\fscx100\\fscy100}" % (hl, x["w"]))
                           if j == wi else x["w"] for j, x in enumerate(L))
            ev.append(f"Dialogue: 0,{_ass_time(wd['s'])},{_ass_time(max(we, wd['s'] + 0.05))},Cap,,0,0,0,,{txt}")
    return head + "\n".join(ev) + "\n"


@tool("AUTO CAPTIONS / SUBTITLES: listens to the video (Hindi, English, Hinglish, auto-detect) and burns stylish "
      "word-by-word highlighted captions into it (Reels/Shorts style). Also saves an .srt file. Free, on the laptop.",
      file=("str", "Video path or name"), language=("str", "hi | en | auto (default auto)", False),
      style=("str", "Highlight colour: yellow | green | pink", False), burn=("bool", "Burn into the video (default true)", False))
def video_captions(file: str, language: str = "auto", style: str = "yellow", burn: bool = True):
    if not _venv_ok():
        return {"error": "Studio engines missing — call studio_setup first (one time)."}
    src = _src(file)
    tmp = DATA_DIR / "studio_tmp"
    tmp.mkdir(exist_ok=True)
    script = tmp / "whisper_run.py"
    script.write_text(_WHISPER, encoding="utf-8")
    wav = tmp / "caps_audio.wav"                       # whisper's own decoder chokes on some mp4s -> give it clean wav
    _run([_ff(), "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], 900)
    raw = _run([SVPY, script, wav, (language or "auto").lower(), "small"], 3600)
    data = json.loads(raw.strip().splitlines()[-1])
    words = [w for w in data["words"] if w["w"]]
    if not words:
        return {"error": "video mein koi bolti hui awaaz nahi mili"}
    srt = _out(src, "captions", "srt")
    blocks, cur, n = [], [], 1
    for w in words:
        cur.append(w)
        if len(cur) >= 7 or w["w"][-1:] in ".?!।":
            blocks.append(cur); cur = []
    if cur:
        blocks.append(cur)
    t = lambda x: f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{int(x % 60):02d},{int(x * 1000 % 1000):03d}"
    srt.write_text("\n".join(f"{i + 1}\n{t(b[0]['s'])} --> {t(b[-1]['e'])}\n{' '.join(x['w'] for x in b)}\n"
                             for i, b in enumerate(blocks)), encoding="utf-8")
    if not burn:
        return {"srt": str(srt), "language": data["lang"], "words": len(words)}
    info = _run([_ff("ffprobe"), "-v", "quiet", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                 "-of", "csv=p=0", src], 60).strip().split(",")
    w, h = int(info[0]), int(info[1])
    ass = tmp / "caps.ass"
    ass.write_text(_ass(words, w, h, (style or "yellow").lower()), encoding="utf-8")
    out = _out(src, "captioned", "mp4")
    # run from tmp dir so the subtitles filter gets a simple relative path (Windows drive colons break it)
    p = subprocess.run([_ff(), "-y", "-i", str(src), "-vf", "subtitles=caps.ass", *ENC, "-c:a", "copy", str(out)],
                       cwd=str(tmp), capture_output=True, text=True, encoding="utf-8", errors="ignore",
                       creationflags=NOWIN, timeout=3600)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-500:])
    return _done(out, srt=str(srt), language=data["lang"], words=len(words))


# ---------- images ----------
@tool("Remove the background from a photo (person / product / logo) -> transparent PNG. Optional new background "
      "colour.", file=("str", "Image path or name"),
      background=("str", "Optional colour like 'white', '#00ff00' (blank = transparent)", False))
def remove_background(file: str, background: str = ""):
    if not _venv_ok():
        return {"error": "Studio engines missing — call studio_setup first (one time)."}
    src = _src(file)
    out = _out(src, "nobg", "png", pictures=True)
    code = ("import sys; from rembg import remove; from PIL import Image; im=remove(Image.open(sys.argv[1])); "
            "bg=sys.argv[3]\nif bg:\n  b=Image.new('RGBA', im.size, bg); b.alpha_composite(im); im=b\nim.save(sys.argv[2])")
    _run([SVPY, "-c", code, src, out, background or ""], 900)
    return _done(out)


@tool("Make a photo sharper and bigger (2x or 4x AI upscale, Real-ESRGAN) — old / blurry / small images, thumbnails.",
      file=("str", "Image path or name"), scale=("int", "2 or 4 (default 4)", False),
      anime=("bool", "true for cartoon / anime / drawings", False))
def upscale_image(file: str, scale: int = 4, anime: bool = False):
    src = _src(file)
    s = 2 if int(scale or 4) <= 2 else 4
    out = _out(src, f"x{s}", "png", pictures=True)
    if ESRGAN.exists():
        model = "realesr-animevideov3" if anime else "realesrgan-x4plus"
        try:
            _run([ESRGAN, "-i", src, "-o", out, "-n", model, "-s", str(s if anime else 4)], 1800)
            if s == 2 and not anime:
                from PIL import Image
                im = Image.open(src)
                Image.open(out).resize((im.width * 2, im.height * 2), Image.LANCZOS).save(out)
            return _done(out, engine="Real-ESRGAN")
        except Exception as e:
            log.warning("esrgan failed, falling back: %s", str(e)[:200])
    import cv2
    im = cv2.imread(str(src))
    big = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4)
    blur = cv2.GaussianBlur(big, (0, 0), 1.2)
    cv2.imwrite(str(out), cv2.addWeighted(big, 1.5, blur, -0.5, 0))
    return _done(out, engine="lanczos+sharpen")


# ---------- photo animation ----------
EFFECTS = {
    "zoom_in": "z='min(1+0.15*on/{n},1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
    "zoom_out": "z='1.15-0.15*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
    "pan_left": "z=1.12:x='(iw-iw/zoom)*(1-on/{n})':y='ih/2-(ih/zoom/2)'",
    "pan_right": "z=1.12:x='(iw-iw/zoom)*on/{n}':y='ih/2-(ih/zoom/2)'",
    "pan_up": "z=1.12:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-on/{n})'",
    "ken_burns": "z='min(1+0.18*on/{n},1.18)':x='(iw-iw/zoom)*0.3*on/{n}':y='(ih-ih/zoom)*0.6*on/{n}'",
}


def _anim_clip(src: Path, out: Path, secs: float, effect: str, w: int, h: int, fps=30):
    n = int(secs * fps)
    z = EFFECTS.get(effect, EFFECTS["ken_burns"]).format(n=n)
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan={z}:d={n}:s={w}x{h}:fps={fps},setsar=1,format=yuv420p")
    _run([_ff(), "-y", "-loop", "1", "-i", src, "-vf", vf, "-t", f"{secs:.2f}", *ENC, out], 1800)


@tool("ANIMATE A PHOTO into a smooth video clip (cinematic zoom / pan, Ken Burns) — instant and free, no AI quota. "
      "For real AI motion (people moving) use generate_video instead.",
      file=("str", "Image path or name"), seconds=("int", "Length (default 6)", False),
      effect=("str", "zoom_in | zoom_out | pan_left | pan_right | pan_up | ken_burns", False),
      format=("str", "reel | youtube | square (default reel)", False))
def animate_photo(file: str, seconds: int = 6, effect: str = "ken_burns", format: str = "reel"):
    src = _src(file)
    w, h = FORMATS.get((format or "reel").lower(), (1080, 1920))
    out = _out(src, "anim", "mp4")
    _anim_clip(src, out, float(seconds or 6), (effect or "ken_burns").lower(), w, h)
    return _done(out)


@tool("Turn many PHOTOS into one VIDEO / slideshow: each photo animated (zoom/pan), smooth crossfades, optional "
      "background music. Give a folder or a list of images.",
      images=("list", "Image paths, OR one folder path"), seconds_each=("int", "Seconds per photo (default 3)", False),
      music=("str", "Optional music file", False), format=("str", "reel | youtube | square (default reel)", False))
def photos_to_video(images: list, seconds_each: int = 3, music: str = "", format: str = "reel"):
    from .files import resolve
    items = images if isinstance(images, list) else [images]
    paths = []
    for it in items:
        p = resolve(str(it))
        if p.is_dir():
            paths += sorted(x for x in p.iterdir() if x.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp"))
        elif p.exists():
            paths.append(p)
    if not paths:
        return {"error": "koi photo nahi mili"}
    paths = paths[:60]
    w, h = FORMATS.get((format or "reel").lower(), (1080, 1920))
    secs, fade = float(seconds_each or 3), 0.5
    tmp = DATA_DIR / "studio_tmp" / f"slides_{int(time.time())}"
    tmp.mkdir(parents=True, exist_ok=True)
    fx = list(EFFECTS)
    clips = []
    for i, p in enumerate(paths):
        c = tmp / f"c{i:03d}.mp4"
        _anim_clip(p, c, secs + fade, fx[i % len(fx)], w, h)
        clips.append(c)
    out = _out(paths[0], "slideshow", "mp4")
    if len(clips) == 1:
        shutil.copy(clips[0], out)
    else:
        cmd = [_ff(), "-y"]
        for c in clips:
            cmd += ["-i", c]
        fl, last, off = "", "[0:v]", 0.0
        for i in range(1, len(clips)):
            off += secs
            fl += f"{last}[{i}:v]xfade=transition=fade:duration={fade}:offset={off:.2f}[x{i}];"
            last = f"[x{i}]"
        _run(cmd + ["-filter_complex", fl.rstrip(";"), "-map", last, *ENC, out], 3600)
    shutil.rmtree(tmp, ignore_errors=True)
    if music:
        res = video_add_music(str(out), music, 60, False)
        try:
            out.unlink()
        except Exception:
            pass
        return {**res, "photos": len(paths)}
    return _done(out, photos=len(paths))
