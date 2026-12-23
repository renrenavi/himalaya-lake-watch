# Himalaya lake watch

Measures how fast four of Nepal's large glacial lakes are growing, using only free satellite images. Lakes like these can burst through their natural dams and flood the valleys below, so their size is worth tracking.

![First and latest outline of each lake](results/before_and_after.jpg)

*Blue is the measured outline. Orange is the outline from the first year.*

## Results

| Lake | First year | Area (km²) | 2026 area (km²) | Change |
| --- | ---: | ---: | ---: | ---: |
| Imja Tsho | 2019 | 1.52 | 1.97 | **+29%** |
| Lower Barun | 2019 | 2.05 | 2.59 | **+26%** |
| Thulagi | 2018 | 0.94 | 1.01 | +8% |
| Tsho Rolpa | 2018 | 1.61 | 1.66 | +3% |

![Lake area by year](results/area.png)

*Each point is the median of one autumn's accepted images. The band runs from the smallest to the largest. All four panels span the same number of km².*

Imja and Lower Barun are growing quickly at the end where they meet their glaciers. Thulagi and Tsho Rolpa are nearly stable. The outline follows 10 m pixels, so changes of about 2% or less should not be read as growth.

### Does this agree with other work?

- [Haritashya et al. (2018)](https://doi.org/10.3390/rs10050798) measured 1.33 km² for Imja, 1.79 km² for Lower Barun and about 0.89 km² for Thulagi in 2017. They found the first two growing and Thulagi almost stable. My first values, one to two years later, are higher and show the same pattern.
- A [2020 study of Tsho Rolpa](https://isprs-annals.copernicus.org/articles/V-3-2020/633/2020/) reports 1.61 km². I measure 1.61 to 1.64 km² for 2018 to 2020.

## How it works

1. **Find images** (`scenes.py`). List every Sentinel-2 image from October and November, after the monsoon and before most of the lakes freeze.
2. **Read only what is needed.** The files allow partial reads, so a 6 km square is fetched, not the whole 110 km tile.
3. **Skip cloud.** An image is dropped if more than 10% of the area within 1 km of the lake is cloud, shadow or missing.
4. **Outline the water** (`measure.py`). Water reflects green light and absorbs near-infrared, so the index `(green - nir) / (green + nir)` separates it from rock and snow. The connected water body at the lake's position is kept, and floating ice inside it is filled in.
5. **Check the outline.** The area is measured again with a looser and a stricter threshold. If the two differ by more than 8%, the shoreline is unclear and the image is rejected.

Of 582 images, 249 passed, 289 were too cloudy, 42 failed a check, and 2 pointed to a file missing from the archive. Every decision is in [`results/scenes.csv`](results/scenes.csv).

### A trap in the data

In January 2022 the European Space Agency began adding 1000 to every pixel value. The archive removes it again and says so in each image's metadata. For the Sentinel-2C images of November 2024, that metadata is wrong: it says the 1000 is still there when it is not.

My first version trusted it and subtracted 1000 twice. The mistake showed up in images taken on the same day by two satellites, where the lake's green value was 2,302 in one and 1,308 in the other. The code now checks the pixels before correcting anything, and the pair reads 2,302 and 2,308.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m lakewatch.pipeline   # a few minutes, no account needed
python -m lakewatch.plots
pytest
```

To follow another lake, add one line to `src/lakewatch/lakes.py`.

## Limits

- **Imja has no value for 2018 or 2025.** Every clear image from those years failed the shoreline check, so the gap is left open.
- **Area is not danger.** Flood risk also depends on depth, the dam, and the slopes above.
- **Outlines are not checked against field surveys**, only against published figures.
- Lower Barun has only two or three accepted images in 2021, 2025 and 2026, so those years are less certain.

## Data and licence

Contains modified Copernicus Sentinel data 2018 to 2026, read from the [Sentinel-2 archive on AWS](https://registry.opendata.aws/sentinel-2-l2a-cogs/). The code is under the MIT licence.
