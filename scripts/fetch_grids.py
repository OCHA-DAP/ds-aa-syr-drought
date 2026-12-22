"""Remote rasters and past forecasts, read as small windows and cached in data/raw.

- CHIRPS v3.0 annual rainfall 1991-2020 at 0.05 degrees
- ESA WorldCover 2021 (10 m), read from overviews and turned into land-cover shares on the same grid
- SEAS5 country forecasts for Syria issued Oct, Nov and Dec, 1981 onwards (team product)
- FEWS NET crop statistics
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.windows import from_bounds

RAW = Path(__file__).parents[1] / "data" / "raw"
W, S, E, N, STEP = 35.5, 32.0, 42.5, 37.5, 0.05
NX, NY = round((E - W) / STEP), round((N - S) / STEP)
CHIRPS = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/annual/global/tifs/chirps-v3.0.{y}.tif"
WC = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_N{lat}E{lon:03d}_Map.tif"
)
FC = "https://ocha-dap.github.io/ds-seas5-skill/app/data/forecasts/{y}-{m}.json"
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=3, GDAL_HTTP_TIMEOUT=50)
CLASSES = {"crop": [40], "range": [20, 30], "bare": [60], "built": [50], "tree": [10]}


def chirps_year(y: int) -> np.ndarray:
    with rasterio.Env(**ENV), rasterio.open("/vsicurl/" + CHIRPS.format(y=y)) as src:
        a = src.read(1, window=from_bounds(W, S, E, N, src.transform), out_shape=(NY, NX))
    return np.where(a < 0, np.nan, a)


def worldcover(tile: tuple[int, int]) -> tuple[tuple[int, int], np.ndarray]:
    lat, lon = tile
    # 3-degree tile -> 60 x 60 cells of 0.05 degrees, 20 x 20 samples in each
    with rasterio.Env(**ENV), rasterio.open("/vsicurl/" + WC.format(lat=lat, lon=lon)) as src:
        a = src.read(1, out_shape=(1200, 1200))
    blocks = a.reshape(60, 20, 60, 20).transpose(0, 2, 1, 3).reshape(60, 60, 400)
    return tile, np.stack([np.isin(blocks, c).mean(-1) for c in CLASSES.values()])


def forecast(ym: tuple[int, int]) -> tuple[str, dict | None]:
    r = requests.get(FC.format(y=ym[0], m=ym[1]), timeout=50)
    key = f"{ym[0]}-{ym[1]}"
    if r.status_code != 200:
        return key, None
    return key, r.json()["data"].get("SYR")


def get_chirps() -> None:
    with ThreadPoolExecutor(3) as pool:
        np.save(RAW / "chirps.npy", np.stack(list(pool.map(chirps_year, range(1991, 2021)))))


def get_worldcover() -> None:
    grid = np.zeros((len(CLASSES), 60 * 3, 60 * 4), "f4")  # 39N to 30N, 33E to 45E
    tiles = [(la, lo) for la in (30, 33, 36) for lo in (33, 36, 39, 42)]
    with ThreadPoolExecutor(12) as pool:
        for (la, lo), a in pool.map(worldcover, tiles):
            r, c = (36 - la) // 3 * 60, (lo - 33) // 3 * 60
            grid[:, r : r + 60, c : c + 60] = a
    r0, c0 = round((39 - N) / STEP), round((W - 33) / STEP)
    np.save(RAW / "worldcover.npy", grid[:, r0 : r0 + NY, c0 : c0 + NX])


def get_forecasts() -> None:
    yms = [(y, m) for y in range(1981, 2027) for m in (10, 11, 12)]
    with ThreadPoolExecutor(12) as pool:
        hist = dict(pool.map(forecast, yms))
    (RAW / "seas5_history.json").write_text(json.dumps(hist))
    print("forecasts found:", sum(v is not None for v in hist.values()), "of", len(hist))


def get_crops() -> None:
    url = "https://fdw.fews.net/api/cropproductionfacts/?country_code=SY&format=csv"
    r = requests.get(url, timeout=110)
    r.raise_for_status()
    (RAW / "fews_crops.csv").write_bytes(r.content)


STEPS = {
    "chirps": (get_chirps, "chirps.npy"),
    "worldcover": (get_worldcover, "worldcover.npy"),
    "forecasts": (get_forecasts, "seas5_history.json"),
    "crops": (get_crops, "fews_crops.csv"),
}

if __name__ == "__main__":
    # `fetch_grids.py chirps` runs one step, so that steps can run side by side
    for step in sys.argv[1:] or STEPS:
        run, out = STEPS[step]
        if not (RAW / out).exists():
            run()
        print("ready", out)
