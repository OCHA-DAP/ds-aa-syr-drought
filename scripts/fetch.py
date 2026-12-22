"""Download every public input into data/raw (not committed). Files already there are kept."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

RAW = Path(__file__).parents[1] / "data" / "raw"
UA = {"User-Agent": "Mozilla/5.0 (humanitarian data analysis)"}
HDX = "https://data.humdata.org/api/3/action/package_show?id="
ASIS = "https://www.fao.org/giews/earthobservation/asis/data/country/SYR"
POWER = (
    "https://power.larc.nasa.gov/api/temporal/monthly/regional?parameters={p}&community=AG"
    "&longitude-min=35&longitude-max=43&latitude-min=32&latitude-max=38"
    "&start=1981&end=2025&format=JSON"
)
SEAS5 = "https://ocha-dap.github.io/ds-seas5-skill/app/data"

DIRECT = {
    "ndvi_fao.csv": "https://www.fao.org/giews/earthobservation/asis/data/country/SYR/GRAPH_NDVI_AGRI/ndvi_adm1_data.csv",
    "asi_annual.csv": f"{ASIS}/MAP_ASI/DATA/ASI_AnnualSummary_Season1_data.csv",
    "faostat_asia.zip": "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_Asia.zip",
    "cerf.json": "https://cerfgms-webapi.unocha.org/v1/application/All.json",
    "cbpf.csv": "https://cbpfapi.unocha.org/vo3/odata/AllocationTypes?$format=csv",
    "fts_plans.json": "https://api.hpc.tools/v1/public/plan/country/SYR",
    "seas5_skill.json": f"{SEAS5}/skill_matrix.json",
    "seas5_explorer.json.gz": f"{SEAS5}/explorer/SYR.json.gz",
    "oni.txt": "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
    "worldpop_2020_1km.tif": "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/SYR/syr_ppp_2020_1km_Aggregated_UNadj.tif",
    **{f"power_{p}.json": POWER.format(p=p) for p in ("GWETROOT", "T2M")},
}
# HDX dataset -> (text in the resource name, local file)
FROM_HDX = {
    "cod-ab-syr": ("geojson", "boundaries.zip"),
    "syr-rainfall-subnational": ("full", "rainfall.csv"),
}


def get(name: str, url: str) -> str:
    out = RAW / name
    if out.exists():
        return f"kept  {name}"
    r = requests.get(url, headers=UA, timeout=110)
    r.raise_for_status()
    tmp = out.with_suffix(out.suffix + ".part")
    tmp.write_bytes(r.content)
    tmp.rename(out)
    return f"saved {name} {len(r.content):,}"


def from_hdx(dataset: str, text: str, name: str) -> str:
    if (RAW / name).exists():
        return f"kept  {name}"
    r = requests.get(HDX + dataset, headers=UA, timeout=60)
    r.raise_for_status()
    url = next(x["url"] for x in r.json()["result"]["resources"] if text in x["name"].lower())
    return get(name, url)


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    failed = 0
    with ThreadPoolExecutor(8) as pool:
        jobs = {n: pool.submit(get, n, u) for n, u in DIRECT.items()}
        jobs |= {n: pool.submit(from_hdx, d, t, n) for d, (t, n) in FROM_HDX.items()}
        for name, job in jobs.items():
            try:
                print(job.result())
            except (requests.RequestException, StopIteration) as err:
                failed += 1
                print(f"FAIL  {name}: {err!r}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
