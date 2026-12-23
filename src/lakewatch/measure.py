"""Outline the lake in one image and measure its area."""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .scenes import PIXEL, SIZE

THRESHOLD = 0.15
SEARCH_M = 200  # How far from the given point open water may be.


@dataclass(frozen=True)
class Outline:
    mask: np.ndarray
    area_km2: float
    touches_edge: bool


def ndwi(green, nir):
    """Water index. Water reflects green light but absorbs near-infrared."""
    return (green - nir) / (green + nir)


def outline_lake(index, threshold=THRESHOLD):
    """Return the connected water body nearest the image centre, or None.

    Holes are filled, so floating ice and sun glint count as part of the lake.
    """
    water = np.nan_to_num(index, nan=-1.0) > threshold
    # Opening cuts the thin links that shaded snow can form with the lake.
    water = ndimage.binary_opening(water, np.ones((3, 3)))
    labels, count = ndimage.label(water)
    if count == 0:
        return None
    sizes = np.bincount(labels.ravel())
    rows, columns = np.ogrid[:SIZE, :SIZE]
    nearby = np.hypot(rows - SIZE / 2, columns - SIZE / 2) * PIXEL <= SEARCH_M
    candidates = np.unique(labels[nearby])
    candidates = candidates[candidates > 0]
    if len(candidates) == 0:
        return None
    lake = labels == candidates[np.argmax(sizes[candidates])]
    lake = ndimage.binary_fill_holes(lake)
    edge = lake[0].any() or lake[-1].any() or lake[:, 0].any() or lake[:, -1].any()
    return Outline(lake, float(lake.sum()) * PIXEL**2 / 1e6, bool(edge))


MAX_SENSITIVITY = 0.08


def measure_scene(green, nir):
    """Measure one scene and decide whether the measurement can be trusted.

    The area is measured with a looser and a stricter threshold as well. On a
    clean image the shoreline is sharp and the answers agree. When snow, shadow
    or lake ice blurs the shoreline they disagree, and the scene is rejected.
    """
    valid = (green > 0) & (nir > 0)
    index = np.full(green.shape, np.nan)
    index[valid] = ndwi(green[valid].astype(float), nir[valid].astype(float))
    loose, main, strict = (
        outline_lake(index, t) for t in (THRESHOLD - 0.05, THRESHOLD, THRESHOLD + 0.05)
    )
    if loose is None or main is None or strict is None:
        return {"status": "no water found"}
    sensitivity = (loose.area_km2 - strict.area_km2) / main.area_km2
    row = {"area_km2": main.area_km2, "sensitivity": sensitivity}
    if loose.touches_edge:
        return row | {"status": "outline leaves the image"}
    if sensitivity > MAX_SENSITIVITY:
        return row | {"status": "unclear shoreline"}
    return row | {"status": "ok"}
