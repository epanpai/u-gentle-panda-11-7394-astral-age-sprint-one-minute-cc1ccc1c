#!/usr/bin/env python3
"""Astral Age Sprint — build video.mp4 from the 8 generated scene stills.

The entry's video is a 60-second vertical pilot for an 80s New Age space
magic fantasy series. Eight original scenes (generated for this entry with
a generative image model, prompts in SCENES.md) each play for 8 seconds
with a slow Ken Burns zoom/pan and a 0.8 s crossfade into the next, so
every sampled still is a genuine frame of a shot that plays.

Audio is an original synth-pad score synthesized here with numpy: four
slow chords (Cmaj9 - Am9 - Fmaj9 - Gadd9) with a soft pentatonic
arpeggio, no samples, no borrowed music.

Requirements: python3 + numpy, ffmpeg + ffprobe on PATH.
Usage: python3 make_video.py   (writes audio.wav and video.mp4 next to it)
"""

import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCENES_DIR = os.path.join(HERE, "scenes")
SEG_SECONDS = 8.0
XFADE_SECONDS = 0.8
FPS = 30
WIDTH, HEIGHT = 1080, 1920
SR = 44100

# The 8 scenes, in story order. Filenames are the generated stills.
SCENES = [
    "scene-1-opening.webp",    # traveller on the chrome dune, ringed planet
    "scene-2-archway.webp",    # walking through the chrome archway
    "scene-3-orb-closeup.webp",  # the orb, orbiting sigils, amber eyes
    "scene-4-pyramid.webp",    # the floating chrome pyramid
    "scene-5-bridge.webp",     # glass bridge over a sea of stars
    "scene-6-doorway.webp",    # the glowing doorway in the crystal cavern
    "scene-7-mandala.webp",    # arms raised, the blazing sigil mandala
    "scene-8-finale.webp",     # twin suns, the journey comes full circle
]

# Synth-pad chord progression (Hz). One chord per ~15 s.
CHORDS = [
    [130.81, 164.81, 196.00, 246.94, 293.66],  # Cmaj9
    [110.00, 130.81, 164.81, 196.00, 246.94],  # Am9
    [87.31, 110.00, 130.81, 164.81, 196.00],   # Fmaj9
    [98.00, 123.47, 146.83, 220.00, 293.66],   # Gadd9
]
# Pentatonic arpeggio notes (Hz) for the soft plucked melody.
ARP = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 783.99, 659.25]
ARP_PATTERN = [0, 2, 4, 5, 4, 2, 1, 3, 0, 2, 4, 7, 5, 3, 2, 1]


def total_seconds():
    return len(SCENES) * SEG_SECONDS - (len(SCENES) - 1) * XFADE_SECONDS


def synth_audio(path):
    """Render the original synth-pad score to a 16-bit WAV file."""
    dur = total_seconds()
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    mix = np.zeros(n, dtype=np.float64)

    chord_len = dur / len(CHORDS)
    for ci, chord in enumerate(CHORDS):
        start = int(ci * chord_len * SR)
        end = int(min((ci + 1) * chord_len, dur) * SR)
        seg_t = t[start:end] - ci * chord_len
        seg_len = end - start
        # Slow attack (3 s) and release (3 s) envelope per chord.
        env = np.ones(seg_len)
        a = int(3.0 * SR)
        r = int(3.0 * SR)
        env[:a] = 0.5 * (1 - np.cos(np.pi * np.arange(a) / a))
        env[-r:] *= 0.5 * (1 + np.cos(np.pi * np.arange(r) / r))
        # Gentle 8-second breathing LFO.
        env *= 0.85 + 0.15 * np.sin(2 * np.pi * seg_t / 8.0)
        pad = np.zeros(seg_len)
        for f in chord:
            for detune in (-0.0015, 0.0, 0.0015):
                pad += np.sin(2 * np.pi * f * (1 + detune) * seg_t)
            pad += 0.25 * np.sin(2 * np.pi * f * 2 * seg_t)  # soft octave
        pad *= env / (len(chord) * 3.0)
        mix[start:end] += pad * 0.55

    # Soft pentatonic plucks, one every 0.5 s, decaying exponentially.
    step = 0.5
    for k, idx in enumerate(ARP_PATTERN * 8):
        onset = k * step
        if onset > dur - 1:
            break
        f = ARP[idx % len(ARP)] * (2 if idx >= 4 else 1)
        s0 = int(onset * SR)
        s1 = min(int((onset + 1.8) * SR), n)
        lt = np.arange(s1 - s0, dtype=np.float64) / SR
        pluck = np.sin(2 * np.pi * f * lt) * np.exp(-lt * 2.2)
        pluck += 0.3 * np.sin(2 * np.pi * f * 2 * lt) * np.exp(-lt * 3.5)
        mix[s0:s1] += pluck * 0.10

    # Master fade in/out and normalize.
    fade_in = int(1.0 * SR)
    fade_out = int(3.0 * SR)
    mix[:fade_in] *= 0.5 * (1 - np.cos(np.pi * np.arange(fade_in) / fade_in))
    mix[-fade_out:] *= 0.5 * (1 + np.cos(np.pi * np.arange(fade_out) / fade_out))
    peak = np.max(np.abs(mix))
    mix = (mix / peak * 0.89 * 32767).astype(np.int16)

    import wave

    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(mix.tobytes())
    print(f"audio: {path} ({dur:.1f}s, peak normalized)")


def run(cmd, **kw):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, **kw)


def build_segments(tmpdir):
    """Render one 8 s Ken Burns segment per scene (1080x1920, 30 fps)."""
    segs = []
    frames = int(SEG_SECONDS * FPS)
    for i, name in enumerate(SCENES):
        src = os.path.join(SCENES_DIR, name)
        out = os.path.join(tmpdir, f"seg-{i}.mp4")
        # Alternate zoom-in / zoom-out so the motion breathes.
        if i % 2 == 0:
            zoom = f"1+0.12*on/{frames - 1}"
        else:
            zoom = f"1.12-0.12*on/{frames - 1}"
        vf = (
            "scale=2160:3840,"
            f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={WIDTH}x{HEIGHT}:fps={FPS}"
        )
        run([
            "ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS),
            "-i", src, "-vf", vf, "-t", str(SEG_SECONDS),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
            "-crf", "20", out,
        ])
        segs.append(out)
    return segs


def assemble(segs, audio_path, out_path, tmpdir):
    """Crossfade the segments and mux the synth score."""
    inputs = []
    for s in segs:
        inputs += ["-i", s]
    filt = []
    prev = "0:v"
    offset = SEG_SECONDS - XFADE_SECONDS
    for i in range(1, len(segs)):
        label = f"x{i}"
        filt.append(
            f"[{prev}][{i}:v]xfade=transition=fade"
            f":duration={XFADE_SECONDS}:offset={offset:.3f}[{label}]"
        )
        prev = label
        offset += SEG_SECONDS - XFADE_SECONDS
    filt.append(f"[{prev}]format=yuv420p[vout]")
    cmd = ["ffmpeg", "-v", "error", "-y"] + inputs + [
        "-i", audio_path,
        "-filter_complex", ";".join(filt),
        "-map", "[vout]", "-map", f"{len(segs)}:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        "-movflags", "+faststart", out_path,
    ]
    run(cmd)
    print(f"video: {out_path} ({total_seconds():.1f}s)")


def verify_output(out_path):
    """Self-check the finished video against the bounty caps.

    Verifies duration (30-90 s), vertical 1080x1920, H.264 video plus an
    audio track, and the 100 MiB size cap, and prints a short summary.
    Raises SystemExit with a clear message if anything is off, so a bad
    render is never mistaken for a finished entry.
    """
    import json

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,codec_name,width,height",
            "-show_entries", "format=duration,size",
            "-of", "json", out_path,
        ],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(probe.stdout)
    streams = {s["codec_type"]: s for s in info["streams"]}
    video = streams.get("video", {})
    audio = streams.get("audio", {})
    duration = float(info["format"]["duration"])
    size = int(info["format"]["size"])
    problems = []
    if not 30.0 <= duration <= 90.0:
        problems.append(f"duration {duration:.1f}s outside 30-90 s")
    if video.get("codec_name") != "h264":
        problems.append(f"video codec {video.get('codec_name')} is not h264")
    if (video.get("width"), video.get("height")) != (WIDTH, HEIGHT):
        problems.append(
            f"size {video.get('width')}x{video.get('height')} is not "
            f"{WIDTH}x{HEIGHT}"
        )
    if not audio:
        problems.append("no audio track")
    if size > 100 * 1024 * 1024:
        problems.append(f"size {size} bytes over the 100 MiB cap")
    print(
        f"verify: {duration:.1f}s, {video.get('width')}x{video.get('height')}, "
        f"{video.get('codec_name')}+{audio.get('codec_name')}, "
        f"{size / 1_048_576:.1f} MiB"
    )
    if problems:
        sys.exit("verify FAILED: " + "; ".join(problems))
    print("verify: OK")


def main():
    for name in SCENES:
        p = os.path.join(SCENES_DIR, name)
        if not os.path.exists(p):
            sys.exit(f"missing scene still: {p}")
    tmpdir = os.path.join(HERE, ".build-tmp")
    os.makedirs(tmpdir, exist_ok=True)
    audio_path = os.path.join(HERE, "audio.wav")
    out_path = os.path.join(HERE, "video.mp4")
    synth_audio(audio_path)
    segs = build_segments(tmpdir)
    assemble(segs, audio_path, out_path, tmpdir)
    verify_output(out_path)
    print("done:", out_path)


if __name__ == "__main__":
    main()
