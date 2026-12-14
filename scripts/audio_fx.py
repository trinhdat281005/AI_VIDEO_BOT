#!/usr/bin/env python3
"""
audio_fx.py — Tạo sẵn BGM (Nhạc nền) & SFX (Hiệu ứng âm thanh chuyển cảnh) dạng WAV sạch
bằng Python chuẩn (không cần tải file bên ngoài).
"""

import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44100


def _write_wav(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for s in samples:
            clamped = max(-1.0, min(1.0, s))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def _gen_whoosh(path: Path, duration: float = 0.55) -> None:
    n = int(SAMPLE_RATE * duration)
    out = []
    lp = 0.0
    rng = random.Random(42)
    for i in range(n):
        t = i / n
        env = math.sin(math.pi * t) ** 1.6
        noise = rng.uniform(-1.0, 1.0)
        cutoff = 0.04 + 0.25 * math.sin(math.pi * t)
        lp = lp + cutoff * (noise - lp)
        out.append(lp * env * 0.65)
    _write_wav(path, out)


def _gen_boom(path: Path, duration: float = 0.85) -> None:
    n = int(SAMPLE_RATE * duration)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 115.0 * math.exp(-t * 4.5) + 38.0
        env = math.exp(-t * 4.2)
        sub = math.sin(2 * math.pi * freq * t)
        punch = math.sin(2 * math.pi * 180.0 * t) * math.exp(-t * 28.0)
        out.append((sub * 0.7 + punch * 0.35) * env * 0.85)
    _write_wav(path, out)


def _gen_glitch_sfx(path: Path, duration: float = 0.35) -> None:
    n = int(SAMPLE_RATE * duration)
    out = []
    rng = random.Random(99)
    for i in range(n):
        t = i / SAMPLE_RATE
        gate = 1.0 if int(t * 45) % 2 == 0 else 0.25
        tone = math.sin(2 * math.pi * (420 + (i % 7) * 190) * t)
        nz = rng.uniform(-0.5, 0.5)
        env = math.exp(-t * 6.0)
        out.append((tone * 0.4 + nz * 0.5) * gate * env * 0.55)
    _write_wav(path, out)


def _gen_epic_ambient(path: Path, duration: float = 16.0) -> None:
    n = int(SAMPLE_RATE * duration)
    freqs = [110.0, 164.81, 220.0, 261.63, 329.63]  # A minor atmospheric pad
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        fade = min(t / 1.5, 1.0) * min((duration - t) / 1.5, 1.0)
        lfo = 0.75 + 0.25 * math.sin(2 * math.pi * 0.125 * t)
        val = 0.0
        for idx, f in enumerate(freqs):
            detune = 1.0 + 0.002 * math.sin(2 * math.pi * (0.2 + idx * 0.07) * t)
            val += math.sin(2 * math.pi * f * detune * t) / len(freqs)
        out.append(val * fade * lfo * 0.45)
    _write_wav(path, out)


def _gen_beat_track(path: Path, bpm: int = 128, duration: float = 16.0, style: str = "phonk") -> None:
    n = int(SAMPLE_RATE * duration)
    beat_len = 60.0 / bpm
    rng = random.Random(7 if style == "phonk" else 13)
    out = []
    bass_notes = [55.0, 55.0, 65.41, 49.0] if style == "phonk" else [73.42, 82.41, 98.0, 65.41]
    for i in range(n):
        t = i / SAMPLE_RATE
        beat_idx = int(t / beat_len)
        bt = t % beat_len

        # Kick drum on every beat
        kick_freq = 125.0 * math.exp(-bt * 18.0) + 44.0
        kick = math.sin(2 * math.pi * kick_freq * bt) * math.exp(-bt * 9.5)

        # Bassline
        bf = bass_notes[(beat_idx // 2) % len(bass_notes)]
        bass_env = math.exp(-bt * 2.2)
        bass = math.tanh(2.2 * math.sin(2 * math.pi * bf * t)) * bass_env * 0.35

        # Hi-hat on eighth notes
        sub_bt = t % (beat_len / 2.0)
        hat = rng.uniform(-1.0, 1.0) * math.exp(-sub_bt * 45.0) * 0.14

        fade = min(t / 0.5, 1.0) * min((duration - t) / 0.5, 1.0)
        out.append((kick * 0.55 + bass + hat) * fade * 0.65)
    _write_wav(path, out)


def ensure_default_audio_assets(templates_dir: Path) -> None:
    """Tạo sẵn bộ BGM và SFX mặc định nếu chưa có."""
    music_dir = templates_dir / "music"
    sfx_dir = templates_dir / "sfx"

    targets = [
        (music_dir / "epic_ambient.wav", lambda p: _gen_epic_ambient(p)),
        (music_dir / "dramatic_pulse.wav", lambda p: _gen_beat_track(p, bpm=110, style="dramatic")),
        (music_dir / "phonk_epic.wav", lambda p: _gen_beat_track(p, bpm=128, style="phonk")),
        (sfx_dir / "whoosh.wav", _gen_whoosh),
        (sfx_dir / "boom.wav", _gen_boom),
        (sfx_dir / "glitch.wav", _gen_glitch_sfx),
    ]
    for path, builder in targets:
        if not path.exists() or path.stat().st_size < 1000:
            builder(path)
