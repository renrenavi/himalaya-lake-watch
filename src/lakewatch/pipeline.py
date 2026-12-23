"""Download every clear autumn image, measure the lakes, and write the results."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from .lakes import LAKES
from .measure import measure_scene
from .scenes import list_scenes, load


def fetch(lake, scene, cache):
    """Return the bands for one scene, from the cache when possible.

    Cloudy scenes are remembered as empty files, so they are checked only once.
    """
    path = cache / f"{lake.key}__{scene.name}.npz"
    if not path.exists():
        bands = load(lake, scene) or {}
        partial = path.with_suffix(".tmp.npz")
        np.savez_compressed(partial, **bands)
        partial.replace(path)
    with np.load(path) as stored:
        return {name: stored[name] for name in stored.files}


def process(lake, scene, cache):
    try:
        bands = fetch(lake, scene, cache)
    except OSError as error:
        return {
            "lake": lake.key,
            "date": scene.date,
            "scene": scene.name,
            "status": f"failed: {error}",
        }
    row = {"lake": lake.key, "date": scene.date, "scene": scene.name}
    if not bands:
        return row | {"status": "cloudy"}
    return row | measure_scene(bands["green"], bands["nir"])


def yearly_table(scenes):
    """Median area per lake and autumn, using accepted scenes only."""
    accepted = scenes[scenes["status"] == "ok"].copy()
    accepted["year"] = accepted["date"].str[:4].astype(int)
    table = accepted.groupby(["lake", "year"])["area_km2"].agg(
        area_km2="median", lowest="min", highest="max", images="count"
    )
    return table.reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-year", type=int, default=2018)
    parser.add_argument("--last-year", type=int, default=2026)
    parser.add_argument("--cache", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    args.cache.mkdir(exist_ok=True)
    args.out.mkdir(exist_ok=True)

    years = range(args.first_year, args.last_year + 1)
    with ThreadPoolExecutor(args.workers) as pool:
        requests = [(lake, year) for lake in LAKES.values() for year in years]
        listings = pool.map(lambda r: list_scenes(r[0].tile, r[1]), requests)
        jobs = [
            (lake, scene)
            for (lake, _), scenes in zip(requests, listings, strict=True)
            for scene in scenes
        ]
        print(f"{len(jobs)} images to check")
        rows = list(pool.map(lambda job: process(*job, args.cache), jobs))

    scenes = pd.DataFrame(rows).sort_values(["lake", "date", "scene"])
    scenes.round(4).to_csv(args.out / "scenes.csv", index=False)
    table = yearly_table(scenes)
    table.round(3).to_csv(args.out / "yearly_area.csv", index=False)
    print(scenes["status"].str.split(":").str[0].value_counts().to_string())
    print(table.pivot(index="year", columns="lake", values="area_km2").round(2))


if __name__ == "__main__":
    main()
