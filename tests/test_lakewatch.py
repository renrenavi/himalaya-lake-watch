import numpy as np
import pandas as pd
import pytest

from lakewatch import measure, pipeline, scenes

WATER = (900, 400)  # green, near-infrared: NDWI 0.38
ROCK = (1200, 1600)
SNOW = (8000, 7600)  # NDWI 0.03
MIDDLE = scenes.SIZE // 2


def picture(background=ROCK):
    green = np.full((scenes.SIZE, scenes.SIZE), background[0], "uint16")
    nir = np.full((scenes.SIZE, scenes.SIZE), background[1], "uint16")
    return green, nir


def paint(bands, rows, columns, values):
    for band, value in zip(bands, values, strict=True):
        band[rows, columns] = value


@pytest.mark.parametrize("background", [ROCK, SNOW])
def test_known_lake_area(background):
    bands = picture(background)
    paint(bands, slice(MIDDLE - 25, MIDDLE + 25), slice(MIDDLE - 100, MIDDLE + 100), WATER)
    result = measure.measure_scene(*bands)
    assert result["status"] == "ok"
    assert result["area_km2"] == pytest.approx(1.0)  # 500 m x 2,000 m


def test_icebergs_count_as_lake_and_other_lakes_do_not():
    bands = picture()
    paint(bands, slice(MIDDLE - 50, MIDDLE + 50), slice(MIDDLE - 50, MIDDLE + 50), WATER)
    paint(bands, slice(MIDDLE - 5, MIDDLE + 5), slice(MIDDLE - 5, MIDDLE + 5), SNOW)
    paint(bands, slice(20, 80), slice(20, 80), WATER)
    assert measure.measure_scene(*bands)["area_km2"] == pytest.approx(1.0)


def test_blurred_shoreline_is_rejected():
    bands = picture()
    paint(
        bands, slice(MIDDLE - 80, MIDDLE + 80), slice(MIDDLE - 80, MIDDLE + 80), (1000, 780)
    )
    paint(bands, slice(MIDDLE - 50, MIDDLE + 50), slice(MIDDLE - 50, MIDDLE + 50), WATER)
    assert measure.measure_scene(*bands)["status"] == "unclear shoreline"


def test_lake_cut_by_the_image_is_rejected():
    bands = picture()
    paint(bands, slice(MIDDLE - 20, MIDDLE + 20), slice(MIDDLE, None), WATER)
    assert measure.measure_scene(*bands)["status"] == "outline leaves the image"


def test_no_water():
    assert measure.measure_scene(*picture())["status"] == "no water found"


def test_offset_removal_keeps_missing_pixels_missing():
    band = np.array([0, 400, 1000, 3000], "uint16")
    assert scenes.remove_offset(band, 1000).tolist() == [0, 1, 1, 2000]
    assert scenes.remove_offset(band, 0).tolist() == [0, 400, 1000, 3000]


def test_offset_flag_is_checked_against_the_pixels():
    shadowed = np.full(1000, 2000)
    shadowed[:50] = 300
    assert scenes.confirmed_offset(1000, shadowed) == 0  # The flag is wrong.
    assert scenes.confirmed_offset(1000, shadowed + 1000) == 1000
    assert scenes.confirmed_offset(0, shadowed + 1000) == 0


def test_offset_left_in_place_would_hide_the_lake():
    """Why the offset matters: +1000 pulls water below the threshold."""
    green, nir = WATER
    assert measure.ndwi(green, nir) > measure.THRESHOLD
    assert measure.ndwi(green + 1000, nir + 1000) < measure.THRESHOLD + 0.05


def test_only_the_newest_version_of_an_image_is_kept():
    kept = scenes.latest_versions(
        [
            "x/S2A_45RVL_20201105_0_L2A/",
            "x/S2A_45RVL_20201105_1_L2A/",
            "x/S2B_45RVL_20201105_0_L2A/",
        ]
    )
    assert [s.name for s in kept] == [
        "S2A_45RVL_20201105_1_L2A",
        "S2B_45RVL_20201105_0_L2A",
    ]
    assert kept[0].date == "2020-11-05"


def test_cloud_share_only_looks_near_the_lake():
    scl = np.full((scenes.SIZE, scenes.SIZE), 5)
    scl[:100] = 9
    assert scenes.cloud_share(scl) == 0
    scl[:MIDDLE] = 9
    assert scenes.cloud_share(scl) == pytest.approx(0.5, abs=0.01)


def test_yearly_table_uses_the_median_of_accepted_images():
    table = pipeline.yearly_table(
        pd.DataFrame(
            {
                "lake": ["a"] * 5,
                "date": [
                    "2020-10-01",
                    "2020-10-06",
                    "2020-11-01",
                    "2020-11-06",
                    "2021-11-01",
                ],
                "status": ["ok", "ok", "ok", "cloudy", "unclear shoreline"],
                "area_km2": [1.0, 1.2, 1.1, np.nan, 9.0],
            }
        )
    )
    assert table.to_dict("records") == [
        {
            "lake": "a",
            "year": 2020,
            "area_km2": 1.1,
            "lowest": 1.0,
            "highest": 1.2,
            "images": 3,
        }
    ]
