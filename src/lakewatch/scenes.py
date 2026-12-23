"""Find and read Sentinel-2 images from the public archive on AWS.

The files are cloud-optimised GeoTIFFs, so only the 6 km square around a lake is
downloaded, not the 110 km tile it belongs to.
"""

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

BUCKET = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
HALF_WIDTH = 3000  # metres
PIXEL = 10  # metres
SIZE = 2 * HALF_WIDTH // PIXEL
MONTHS = (10, 11)  # After the monsoon, before the lakes freeze.
# Stops GDAL from listing folders on every open, and from waiting forever.
GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_TIMEOUT": "30",
    "GDAL_HTTP_CONNECTTIMEOUT": "10",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "1",
}
SCL_CLOUD = (0, 1, 3, 8, 9, 10)  # No data, defective, shadow, cloud, cirrus.


@dataclass(frozen=True)
class Scene:
    path: str

    @property
    def date(self):
        text = re.search(r"_(\d{8})_\d+_L2A/$", self.path)[1]
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"

    @property
    def name(self):
        return self.path.rstrip("/").split("/")[-1]


def latest_versions(paths):
    """Keep one entry per satellite and day: the highest processing sequence."""
    newest = {}
    for path in paths:
        stem, sequence = re.match(r"(.*)_(\d+)_L2A/$", path).groups()
        if stem not in newest or int(sequence) > newest[stem][0]:
            newest[stem] = (int(sequence), path)
    return [Scene(path) for _, path in sorted(newest.values(), key=lambda v: v[1])]


def list_scenes(tile, year):
    paths = []
    for month in MONTHS:
        prefix = (
            f"sentinel-s2-l2a-cogs/{int(tile[:2])}/{tile[2]}/{tile[3:]}/{year}/{month}/"
        )
        url = f"{BUCKET}?list-type=2&delimiter=/&prefix={prefix}"
        with urllib.request.urlopen(url, timeout=60) as response:
            page = response.read().decode()
        paths += re.findall(r"<Prefix>([^<]*_L2A/)</Prefix>", page)
    return latest_versions(paths)


def lake_bounds(lake):
    to_utm = Transformer.from_crs(4326, lake.epsg, always_xy=True)
    x, y = (round(v / PIXEL) * PIXEL for v in to_utm.transform(lake.lon, lake.lat))
    return x - HALF_WIDTH, y - HALF_WIDTH, x + HALF_WIDTH, y + HALF_WIDTH


def read_band(scene, band, bounds):
    url = f"{BUCKET}{scene.path}{band}.tif"
    with rasterio.Env(**GDAL_OPTIONS), rasterio.open(url) as source:
        return source.read(
            1,
            window=from_bounds(*bounds, source.transform),
            out_shape=(SIZE, SIZE),
            resampling=Resampling.nearest,
            boundless=True,
            fill_value=0,
        )


def flagged_offset(scene):
    """Offset that the metadata says is still in the pixels: 1000 or 0.

    Since January 2022 ESA adds 1000 to every value. The archive removes it again
    and records that in the metadata.
    """
    with urllib.request.urlopen(
        f"{BUCKET}{scene.path}{scene.name}.json", timeout=60
    ) as response:
        properties = json.load(response)["properties"]
    # The field was renamed when the catalogue moved to STAC 1.0.
    baseline = properties.get("s2:processing_baseline") or properties.get(
        "sentinel:processing_baseline", "0"
    )
    applied = properties.get(
        "earthsearch:boa_offset_applied",
        properties.get("sentinel:boa_offset_applied", False),
    )
    return 1000 if float(baseline) >= 4 and not applied else 0


def confirmed_offset(flagged, nir):
    """Trust the flag only if the pixels agree with it.

    With the offset in place almost nothing falls below 1000, not even deep
    shadow. If many pixels do, the offset has already been removed.
    """
    seen = nir[nir > 0]
    already_removed = len(seen) == 0 or np.mean(seen < 1000) > 0.005
    return 0 if already_removed else flagged


def cloud_share(scl, radius_m=1000):
    """Share of cloud, shadow or missing pixels within a radius of the lake."""
    rows, columns = np.ogrid[:SIZE, :SIZE]
    distance = np.hypot(rows - SIZE / 2, columns - SIZE / 2) * PIXEL
    return float(np.isin(scl[distance <= radius_m], SCL_CLOUD).mean())


def remove_offset(band, offset):
    """Subtract the offset. 0 still means "no data"; real pixels stay above it."""
    corrected = np.maximum(band.astype("int32") - offset, 1)
    return np.where(band == 0, 0, corrected).astype("uint16")


def load(lake, scene, max_cloud=0.1):
    """Return green, near-infrared, red and blue, or None if it is cloudy."""
    bounds = lake_bounds(lake)
    if cloud_share(read_band(scene, "SCL", bounds)) > max_cloud:
        return None
    names = {"green": "B03", "nir": "B08", "red": "B04", "blue": "B02"}
    with ThreadPoolExecutor(4) as pool:
        bands = pool.map(lambda b: read_band(scene, b, bounds), names.values())
        bands = dict(zip(names, bands, strict=True))
    offset = confirmed_offset(flagged_offset(scene), bands["nir"])
    return {name: remove_offset(band, offset) for name, band in bands.items()}
