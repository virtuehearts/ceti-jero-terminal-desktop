"""Outputted-audio clip metadata: real waveform peaks from samples.

The cyan per-message waveform in the app is computed from the actual
generated audio (WAV PCM decoded here, or WebAudio decode in the
frontend for other containers). Bars are never decorative: no audio,
no waveform. The phosphor-green Mya04 presence waveform is a separate
live-playback view and stays in node/music.py / VoiceWave.
"""

import math
import re
import struct
import wave
from pathlib import Path

DEFAULT_BUCKETS = 96
# Generated clips: voice-local-<epoch-ms>.wav (Hub-style name, local
# PocketTTS output). Older stamp names remain loadable.
CLIP_NAME = re.compile(
    r"^(voice-local-\d{10,16}|\d{8}-\d{6}-[0-9a-f]{4}(-voice)?)\.wav$")


def peaks(samples, buckets=DEFAULT_BUCKETS):
    """Max-abs peak per bucket from float samples in [-1, 1].

    Returns `buckets` floats in [0, 1]. Empty input -> all zeros
    (callers must not render a waveform for empty audio).
    """
    buckets = max(1, int(buckets))
    samples = list(samples)
    if not samples:
        return [0.0] * buckets
    out = []
    n = len(samples)
    for i in range(buckets):
        start = i * n // buckets
        end = max(start + 1, (i + 1) * n // buckets)
        vals = []
        for s in samples[start:end]:
            v = abs(float(s))
            vals.append(0.0 if math.isnan(v) else min(1.0, v))
        out.append(max(vals))
    return [round(v, 4) for v in out]


def _pcm_samples(raw, sampwidth, channels):
    """Decode interleaved PCM bytes to mono float samples."""
    if sampwidth == 1:  # unsigned 8-bit
        values = [(b - 128) / 128.0 for b in raw]
    elif sampwidth == 2:
        count = len(raw) // 2
        values = [v / 32768.0
                  for v in struct.unpack("<%dh" % count, raw[:count * 2])]
    elif sampwidth == 3:
        values = []
        for i in range(0, len(raw) - 2, 3):
            v = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if v & 0x800000:
                v -= 0x1000000
            values.append(v / 8388608.0)
    elif sampwidth == 4:
        count = len(raw) // 4
        values = [v / 2147483648.0
                  for v in struct.unpack("<%di" % count, raw[:count * 4])]
    else:
        raise ValueError(f"unsupported WAV sample width {sampwidth}")
    if channels > 1:
        mono = []
        for i in range(0, len(values) - channels + 1, channels):
            mono.append(sum(values[i:i + channels]) / channels)
        return mono
    return values


def wav_clip(path, buckets=DEFAULT_BUCKETS):
    """Metadata + real peaks for a WAV file on disk."""
    path = Path(path)
    with wave.open(str(path), "rb") as w:
        channels = w.getnchannels()
        sampwidth = w.getsampwidth()
        rate = w.getframerate()
        frames = w.getnframes()
        raw = w.readframes(frames)
    samples = _pcm_samples(raw, sampwidth, channels)
    if not samples or not rate:
        raise ValueError("empty audio clip — no waveform to show")
    return {
        "filename": path.name,
        "duration": round(frames / rate, 3),
        "sample_rate": rate,
        "channels": channels,
        "peaks": peaks(samples, buckets),
        "mime": "audio/wav",
    }


def clip_filename(epoch_ms):
    return f"voice-local-{int(epoch_ms)}.wav"


def safe_clip_path(work_dir, name):
    """Resolve a generated clip name inside the Studio folder only."""
    name = str(name or "")
    if not CLIP_NAME.fullmatch(name):
        raise ValueError("not a generated voice clip name")
    work = Path(work_dir).resolve()
    # Check the link itself before resolving: resolve() follows a
    # symlink, after which is_symlink() is always False (0.11.11).
    if (work / name).is_symlink():
        raise ValueError("unsafe clip path")
    path = (work / name).resolve()
    if path.parent != work:
        raise ValueError("unsafe clip path")
    return path


def format_duration(seconds):
    seconds = max(0.0, float(seconds or 0))
    minutes = int(seconds // 60)
    rest = seconds - minutes * 60
    if minutes:
        return f"{minutes}:{rest:04.1f}"
    return f"{rest:.1f}s"


def progress_fraction(current, duration):
    if not duration or float(duration) <= 0:
        return 0.0
    return max(0.0, min(1.0, float(current or 0) / float(duration)))


def seek_time(fraction, duration):
    if not duration or float(duration) <= 0:
        return 0.0
    return round(max(0.0, min(1.0, float(fraction))) * float(duration), 3)


def share_payload(clip, text=""):
    """What SHARE hands to the OS/clipboard: filename + line, no paths
    beyond the clip name (the file itself rides via Web Share files
    where supported, handled in the frontend)."""
    name = (clip or {}).get("filename", "")
    if not name or not CLIP_NAME.fullmatch(str(name)):
        raise ValueError("no voice clip to share")
    return {"title": "Mya voice", "text": (text or name)[:280],
            "filename": name}


def has_audible(peaks_list):
    return any(isinstance(v, (int, float)) and not math.isnan(v)
               and v > 0.001 for v in (peaks_list or []))
