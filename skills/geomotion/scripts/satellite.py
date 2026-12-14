"""Find true-color Sentinel-2 L2A scenes and build a local equirectangular mosaic."""

import argparse
import datetime
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

DATA = Path("assets")


def catalog(lon, lat, start, end):
    start, end = map(datetime.date.fromisoformat, (start, end))
    url = (
        "https://earth-search.aws.element84.com/v1/search?collections=sentinel-2-l2a"
        f"&bbox={lon - 0.01},{lat - 0.01},{lon + 0.01},{lat + 0.01}&datetime={start}T00:00:00Z/{end}T23:59:59Z&limit=100"
    )
    items = json.loads(subprocess.check_output(["curl", "-q", "-fsS", url]))["features"]
    for item in sorted(items, key=lambda x: x["properties"].get("eo:cloud_cover", 100))[
        :12
    ]:
        print(
            item["id"],
            round(item["properties"]["eo:cloud_cover"], 1),
            "% clouds",
            np.round(item["bbox"], 3).tolist(),
        )


def source(scene):
    match = re.fullmatch(
        r"S2[ABC]_(\d\d)([A-Z])([A-Z]{2})_(\d{4})(\d\d)\d\d_\d+_L2A", scene
    )
    if not match:
        raise ValueError("Use a Sentinel-2 Earth Search scene ID.")
    zone, latitude, square, year, month = match.groups()
    url = (
        "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
        f"{int(zone)}/{latitude}/{square}/{year}/{int(month)}/{scene}/TCI.tif"
    )
    file = DATA / f"{scene}.tif"
    if not file.exists():
        temp = file.with_suffix(".part")
        subprocess.run(["curl", "-q", "-fsS", url, "-o", str(temp)], check=True)
        temp.replace(file)
    return file, year, url


def build(lon, lat, ids, width):
    dx, dy = width / 222.64 / math.cos(math.radians(lat)), width / 222.0
    if abs(lon) + dx >= 180:
        raise ValueError("Detail mosaic crosses the date line")
    n = max(1024, min(6144, round(width * 65)))
    box = [lon - dx, lat + dy, lon + dx, lat - dy]
    transform = from_bounds(box[0], box[3], box[2], box[1], n, n)
    dest = np.zeros((3, n, n), "B")
    urls = []
    years = set()
    for scene in ids:
        file, year, url = source(scene)
        urls.append(url)
        years.add(year)
        with rasterio.open(file) as src:
            reproject(
                rasterio.band(src, [1, 2, 3]),
                dest,
                dst_transform=transform,
                dst_crs="EPSG:4326",
                src_nodata=0,
                init_dest_nodata=False,
                num_threads=4,
                resampling=Resampling.bilinear,
            )
    coverage = np.any(dest > 0, axis=0)
    if not coverage[n // 2, n // 2]:
        raise ValueError("No coverage at focus. Choose another scene.")
    img = Image.fromarray(dest.transpose(1, 2, 0))
    img.save(DATA / "satellite.jpg", quality=96, subsampling=0)
    img.thumbnail((720, 720))
    img.save(DATA / "survey.jpg", quality=91)
    patch = {
        "detail_bounds": box,
        "credit": f"Contains modified Copernicus Sentinel data ({', '.join(sorted(years))}).",
        "sources": urls,
    }
    (DATA / "detail.json").write_text(json.dumps(patch, indent=2))
    print(
        f"{coverage.mean():.1%} covered. Inspect assets/survey.jpg for clouds and gaps. Merge assets/detail.json into story.json to enable."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", nargs=2, metavar=("START", "END"))
    group.add_argument("--build", nargs="+", metavar="SCENE_ID")
    parser.add_argument("--km", type=float, default=80)
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    focus = json.loads(Path("story.json").read_text())["center"]
    if args.list:
        catalog(*focus, *args.list)
    else:
        build(*focus, args.build, args.km)
