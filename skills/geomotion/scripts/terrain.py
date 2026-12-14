"""Acquire only the two elevation windows around a film's focal point."""

import math
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path("assets")
FILES = {
    "earth.jpg": "https://www.solarsystemscope.com/textures/download/8k_earth_daymap.jpg",
    "cloud.jpg": "https://www.solarsystemscope.com/textures/download/8k_earth_clouds.jpg",
    "Inter.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    "OFL.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/OFL.txt",
}


def get(item):
    name, url = item
    path = DATA / name
    if not path.exists():
        temp = path.with_suffix(".part")
        subprocess.run(
            ["curl", "-q", "-fsSL", "--max-time", "100", url, "-o", str(temp)],
            check=True,
        )
        if path.suffix in (".png", ".jpg"):
            Image.open(temp).verify()
        temp.replace(path)


def window(center, z):
    lon, lat = center
    n = 2**z
    x = round((lon / 360 + 0.5) * n) - 4
    y = round((0.5 - math.asinh(math.tan(math.radians(lat))) / (2 * math.pi)) * n) - 4
    return x, y


def tiles(center, z):
    x, y = window(center, z)
    n = 2**z
    return [((x + i) % n, y + j) for j in range(8) for i in range(8)]


def acquire(center):
    jobs = list(FILES.items())
    for z in (8, 11):
        for x, y in tiles(center, z):
            jobs.append(
                (
                    f"{z}_{x}_{y}.png",
                    f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
                )
            )
    DATA.mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(get, jobs))


def atlas(center, z):
    parts = []
    for x, y in tiles(center, z):
        p = np.array(
            Image.open(DATA / f"{z}_{x}_{y}.png").convert("RGB"), dtype=np.float32
        )
        parts.append(p[:, :, 0] * 256 + p[:, :, 1] + p[:, :, 2] / 256 - 32768)
    return np.vstack([np.hstack(parts[k : k + 8]) for k in range(0, 64, 8)]).astype(
        "f2"
    )
