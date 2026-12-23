"""Draw the README figures."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .lakes import LAKES
from .measure import ndwi, outline_lake

BLUE, ORANGE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def area_chart(results, path):
    table = pd.read_csv(results / "yearly_area.csv")
    figure, axes = plt.subplots(1, 4, figsize=(13, 3.6), sharex=True)
    for axis, lake in zip(axes, LAKES.values(), strict=True):
        rows = table[table["lake"] == lake.key].set_index("year")
        rows = rows.reindex(range(rows.index.min(), rows.index.max() + 1))
        axis.fill_between(
            rows.index, rows["lowest"], rows["highest"], color=BLUE, alpha=0.15, lw=0
        )
        # Years without a reliable image stay empty; the line is not joined over them.
        axis.plot(rows.index, rows["area_km2"], color=BLUE, lw=2, marker="o", ms=6)
        last = rows["area_km2"].dropna()
        axis.annotate(
            f"{last.iloc[-1]:.2f}",
            (last.index[-1], last.iloc[-1]),
            (0, 9),
            textcoords="offset points",
            ha="center",
            color=INK,
        )
        # Every panel spans the same number of km², so slopes can be compared.
        middle = (last.min() + last.max()) / 2
        axis.set_ylim(middle - 0.36, middle + 0.36)
        axis.set_xticks([2018, 2020, 2022, 2024, 2026])
        axis.set_title(lake.name, loc="left", fontweight="bold", fontsize=11, color=INK)
        axis.grid(axis="y", color=GRID, lw=0.8)
        axis.set_axisbelow(True)
        axis.tick_params(colors=MUTED)
        axis.spines[:].set_color(GRID)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Area (km²)", color=MUTED)
    figure.tight_layout()
    figure.savefig(path, dpi=140, bbox_inches="tight")


def pick_scene(scenes, lake, last):
    """First or last year with accepted images, and its scene nearest the median."""
    rows = scenes[(scenes["lake"] == lake.key) & (scenes["status"] == "ok")]
    years = rows["date"].str[:4]
    rows = rows[years == (years.max() if last else years.min())]
    return rows.loc[(rows["area_km2"] - rows["area_km2"].median()).abs().idxmin()]


def before_and_after(results, cache, path):
    scenes = pd.read_csv(results / "scenes.csv")
    figure, axes = plt.subplots(2, 4, figsize=(13, 6.8))
    for column, lake in enumerate(LAKES.values()):
        first = None
        for row, last in enumerate((False, True)):
            scene = pick_scene(scenes, lake, last)
            with np.load(cache / f"{lake.key}__{scene['scene']}.npz") as bands:
                colour = np.dstack([bands[b] for b in ("red", "green", "blue")])
                index = ndwi(bands["green"].astype(float), bands["nir"].astype(float))
            mask = outline_lake(index).mask
            axis = axes[row, column]
            axis.imshow(np.clip(colour / 4500, 0, 1) ** 0.8)
            if last:
                axis.contour(first, [0.5], colors=ORANGE, linewidths=1.6)
            axis.contour(mask, [0.5], colors=BLUE, linewidths=1.6)
            first = mask if first is None else first
            axis.set(xticks=[], yticks=[], xlim=(40, 560), ylim=(520, 120))
            axis.set_title(
                f"{lake.name}, {scene['date']}\n{scene['area_km2']:.2f} km²",
                loc="left",
                fontsize=10,
                color=INK,
            )
    figure.tight_layout()
    figure.savefig(path, dpi=130, bbox_inches="tight", pil_kwargs={"quality": 88})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--cache", type=Path, default=Path("data"))
    args = parser.parse_args()
    area_chart(args.results, args.results / "area.png")
    before_and_after(args.results, args.cache, args.results / "before_and_after.jpg")


if __name__ == "__main__":
    main()
