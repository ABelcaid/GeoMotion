"""Project-based map movie renderer. No API keys and no speech synthesis here."""

import argparse
import json
import re
import subprocess
import wave
from bisect import bisect_right
from pathlib import Path

import numpy as np
from camera import Track
from graphics import font, overlay
from PIL import Image
from terrain import acquire

OUT = Path("output")
CREDIT = (
    "Earth and cloud textures adapted from Solar System Scope (NASA Blue Marble), "
    "https://www.solarsystemscope.com/textures/ under CC BY 4.0 https://creativecommons.org/licenses/by/4.0/. "
    "Relief via Mapzen Terrain Tiles, USGS SRTM and GMTED2010, NOAA ETOPO1, EU-funded Copernicus EU-DEM. "
    "https://github.com/tilezen/joerd/blob/master/docs/attribution.md. Relief exaggerated. Paths illustrative."
)


def require(test, msg):
    if not test:
        raise SystemExit(msg)


def check_point(pt, limit=90):
    require(
        len(pt) == 2 and -180 <= pt[0] <= 180 and abs(pt[1]) <= limit,
        f"Invalid longitude, latitude: {pt}",
    )


def read_story(path):
    film = json.loads(Path(path).read_text())
    check_point(film["center"], 80)
    length = film["seconds"]
    require(
        isinstance(length, int) and length >= 2,
        "seconds must be an integer of at least two",
    )
    keys = film["camera"]
    require(keys[0][0] == 0 and keys[-1][0] == length, "Camera must span the film")
    for at, x, y, d, heading, tilt in keys:
        check_point([x, y])
        require(
            20 <= d <= 60000 and 0 <= tilt <= 65,
            "Camera range 20–60000 km, tilt 0–65 degrees",
        )
    Track(keys)
    shots = film["shots"]
    times = [s["at"] for s in shots] + [length]
    require(
        times[0] == 0 and min(np.diff(times)) >= 1,
        "Start at zero and allow at least one second per shot",
    )
    for s in shots:
        require(
            s["say"].strip() and 1 <= len(s["caption"]) <= 3,
            "Each shot needs narration and 1–3 caption rows",
        )
        for name, x, y in s.get("labels", []):
            check_point([x, y])
        for line in s.get("lines", []):
            require(len(line) > 1, "A line needs at least two coordinates")
            for p in line:
                check_point(p)
    if "detail_bounds" in film:
        w, n, e, s = film["detail_bounds"]
        require(
            -180 <= w < e <= 180 and -90 <= s < n <= 90 and film.get("credit"),
            "Supply west,north,east,south bounds plus imagery credit",
        )
        require(Path("assets/satellite.jpg").is_file(), "Missing assets/satellite.jpg")
    text = "\n".join(s["say"].strip() for s in shots) + "\n"
    require(
        not re.search(r"\bAI\b", text),
        "Spell out artificial intelligence in the narration",
    )
    script = Path("voiceover.txt")
    if script.exists() and script.read_text() != text:
        require(
            script.read_bytes() == Path(".script-copy").read_bytes()
            if Path(".script-copy").exists()
            else False,
            "Existing voiceover.txt differs. Incorporate edits in story.json before replacing it.",
        )
    script.write_text(text)
    Path(".script-copy").write_text(text)
    OUT.mkdir(exist_ok=True)
    credits = (
        CREDIT
        + " "
        + film.get("credit", "")
        + "\n"
        + "\n".join(film.get("sources", []))
    )
    (OUT / "credits.txt").write_text(credits + "\n")
    print(
        f"{len(text.split())} words, {length} seconds planned, {len(shots)} scenes.",
        flush=True,
    )
    return film


def audio(film):
    path = OUT / "voiceover.mp3"
    require(
        path.is_file(),
        "Generate or import a take first. For a silent render add --silent.",
    )
    require(
        Path(".tts/recorded.txt").read_bytes() == Path("voiceover.txt").read_bytes(),
        "Narration changed since the take. Use the corresponding script.",
    )
    sr = 48000
    data = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-ar",
                str(sr),
                "-ac",
                "1",
                "-f",
                "s16le",
                "-",
            ]
        ),
        dtype="<i2",
    )
    gap = film["seconds"] * sr - len(data)
    require(
        gap >= 0,
        f"Audio is {-gap / sr:.2f}s too long. No speech cut. Adjust the film or shorten the script.",
    )
    # Spread spare time over pauses. Prefer long sentence breaks, never split voiced words.
    blocks = data[: len(data) // 480 * 480].reshape(-1, 480)
    quiet = np.max(np.abs(blocks.astype(float)), axis=1) < 330
    edges = np.diff(np.r_[0, quiet, 0].astype(int))
    breaks = [
        (a + b) * 240
        for a, b in zip(np.where(edges == 1)[0], np.where(edges == -1)[0])
        if b - a >= 24 and a > 0 and b < len(blocks)
    ]
    if "sync" in film:
        # [source seconds, desired seconds] at quiet points; each offset adds silence.
        cuts = []
        prev = offset = 0
        for source, target in film["sync"]:
            p = round(source * sr)
            shift = round((target - source) * sr)
            require(
                prev < p < len(data)
                and offset <= shift <= gap
                and np.max(np.abs(data[p - 240 : p + 240].astype(float))) < 600,
                "Use increasing, quiet sync points within spare time",
            )
            cuts.append((p, shift - offset))
            prev, offset = p, shift
    else:
        cuts = [(i, gap // (len(breaks) + 1)) for i in breaks]
    pieces = []
    prev = 0
    for p, silence in cuts:
        piece = data[prev:p].copy()
        piece[-120:] = (piece[-120:] * np.linspace(1, 0, 120)).astype("<i2")
        pieces.extend([piece, np.zeros(silence, dtype="<i2")])
        prev = p
    pieces.append(data[prev:])
    y = np.concatenate(pieces)
    require(np.max(np.abs(y.astype(float))) > 50, "Silent voice recording")
    print(
        f"Voice {len(data) / sr:.2f}s, {len(cuts)} pauses, {(film['seconds'] - len(y) / sr):.2f}s tail."
    )
    with wave.open(str(OUT / "timed.wav"), "wb") as f:
        f.setparams((1, 2, sr, 0, "NONE", "NONE"))
        f.writeframes(
            np.pad(y, (0, film["seconds"] * sr - len(y))).astype("<i2").tobytes()
        )


def verify(path, seconds, width, voice):
    streams = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", path]
        )
    )["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    a = [s for s in streams if s["codec_type"] == "audio"]
    require(
        v["codec_name"] == "h264"
        and v["avg_frame_rate"] == "30/1"
        and int(v["nb_frames"]) == seconds * 30
        and float(v["duration"]) == seconds
        and (v["width"], v["height"]) == (width, width * 16 // 9),
        "Video verification failed",
    )
    require(
        len(a) == int(voice)
        and (
            not voice
            or (
                a[0]["codec_name"] == "aac"
                and abs(float(a[0]["duration"]) - seconds) < 0.002
            )
        ),
        "Audio verification failed",
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", path, "-f", "null", "-"], check=True
    )
    print(
        f"Verified {seconds * 30} frames, {seconds}s, {width}×{width * 16 // 9}, 30fps, {len(a)} audio stream(s)."
    )


def make(film, preview, width, voice):
    from renderer import Renderer

    if voice:
        audio(film)
    seconds = film["seconds"]
    camera = Track(film["camera"])
    scenes = film["shots"]
    times = [s["at"] for s in scenes] + [seconds]
    for s in scenes:
        require(
            all(
                font(52, 810).getlength(l.replace("*", "")) <= 849 for l in s["caption"]
            ),
            "Shorten long caption lines.",
        )
        heading = s.get("heading", "")
        require(
            font(34, 740).getlength(heading) + len(heading) * 5 <= 850,
            "Shorten the shot heading.",
        )
    engine = Renderer(film, width)

    def image(t):
        i = bisect_right(times, t) - 1
        cam = camera(t)
        return overlay(
            engine.frame(cam), cam, scenes[i], times[i + 1], i == len(scenes) - 1
        )

    if preview:
        frames = [image(a + (b - a) * 0.72) for a, b in zip(times, times[1:])]
        out = Image.new(
            "RGB", (270 * min(4, len(frames)), 480 * ((len(frames) + 3) // 4))
        )
        for i, im in enumerate(frames):
            out.paste(
                im.resize((270, 480), Image.Resampling.LANCZOS),
                (270 * (i % 4), 480 * (i // 4)),
            )
        out.save(OUT / "preview.jpg", quality=95)
        return
    target = OUT / ("reel.mp4" if voice else "silent.mp4")
    temp = target.with_suffix(".partial.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "%dx%d" % engine.size,
        "-r",
        "30",
        "-i",
        "pipe:0",
    ]
    if voice:
        cmd += [
            "-i",
            str(OUT / "timed.wav"),
            "-af",
            "aresample=192000,alimiter=limit=0.8:level=false:latency=true,aresample=48000,pan=stereo|c0=c0|c1=c0",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    cmd += [
        "-vf",
        "scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "fast",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=" + film["title"],
        "-metadata",
        "comment=" + CREDIT + " " + film.get("credit", ""),
        str(temp),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(seconds * 30):
            encoder.stdin.write(image(i / 30).tobytes())
        encoder.stdin.close()
        require(encoder.wait() == 0, "Encoding failed")
    verify(temp, seconds, width, voice)
    temp.replace(target)
    print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["check", "fetch", "preview", "render"])
    parser.add_argument("--story", default="story.json")
    parser.add_argument("--width", type=int, choices=[270, 540, 720, 1080])
    parser.add_argument("--silent", action="store_true")
    args = parser.parse_args()
    film = read_story(args.story)
    if args.task == "fetch":
        acquire(film["center"])
    if args.task in ("preview", "render"):
        make(
            film,
            args.task == "preview",
            args.width or (540 if args.task == "preview" else 1080),
            args.task == "render" and not args.silent,
        )
