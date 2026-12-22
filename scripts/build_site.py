"""Turn data/processed/results.json, the funding feeds and the map grid into pages/data/*.json.

Every dataset is listed once in SOURCES, with the address it was downloaded from and the date of the
local copy. The page prints those under each figure.
"""

import datetime as dt
import json
import re

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from analyse import CODES, NX, NY, OLD_CODES, OUT, RAW, ROOT, STEP, N, W
from fetch import DIRECT

SITE = ROOT / "pages" / "data"
D = "https://data.humdata.org/dataset/"
# id: (file, provider and dataset, page to open, address it was downloaded from)
SOURCES = {
    "cod": ("boundaries.zip", "OCHA administrative boundaries (COD-AB)", D + "cod-ab-syr"),
    "chirps": ("chirps.npy", "CHIRPS v3.0 annual rainfall 1991–2020, UC Santa Barbara Climate Hazards Center",
               "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/annual/global/tifs/"),
    "worldcover": ("worldcover.npy", "ESA WorldCover 2021 v200 land cover, 10 m",
                   "https://esa-worldcover.s3.eu-central-1.amazonaws.com/index.html#v200/2021/map/"),
    "worldpop": ("worldpop_2020_1km.tif", "WorldPop 2020 population, 1 km, UN-adjusted",
                 DIRECT["worldpop_2020_1km.tif"]),
    "rain": ("rainfall.csv", "WFP rainfall by governorate, from CHIRPS v2", D + "syr-rainfall-subnational"),
    "ndvi": ("ndvi_fao.csv", "FAO GIEWS vegetation index (NDVI), cropland, by governorate", DIRECT["ndvi_fao.csv"]),
    "asi": ("asi_annual.csv", "FAO GIEWS Agricultural Stress Index, annual, cropland", DIRECT["asi_annual.csv"]),
    "power": ("power_GWETROOT.json", "NASA POWER (MERRA-2) root-zone soil moisture and temperature",
              "https://power.larc.nasa.gov/docs/services/api/temporal/monthly/"),
    "faostat": ("faostat_asia.zip", "FAOSTAT crop production, Asia", DIRECT["faostat_asia.zip"]),
    "fews": ("fews_crops.csv", "FEWS NET Data Warehouse, Syrian agriculture ministry statistics",
             "https://fdw.fews.net/api/cropproductionfacts/?country_code=SY&format=csv"),
    "oni": ("oni.txt", "NOAA Climate Prediction Center, Oceanic Niño Index", DIRECT["oni.txt"]),
    "seas5": ("seas5_history.json", "ECMWF SEAS5 forecasts and skill, OCHA Centre for Humanitarian Data",
              "https://ocha-dap.github.io/ds-seas5-skill/app/"),
    "era5": ("seas5_explorer.json.gz", "ERA5 rainfall by governorate (ECMWF), from the Centre's SEAS5 product",
             "https://ocha-dap.github.io/ds-seas5-skill/app/"),
    "cerf": ("cerf.json", "CERF allocations, OCHA OneGMS", DIRECT["cerf.json"]),
    "cbpf": ("cbpf.csv", "Country-based pooled fund allocations, OCHA OneGMS", DIRECT["cbpf.csv"]),
    "fts": ("fts_plans.json", "UN appeals, OCHA Financial Tracking Service", DIRECT["fts_plans.json"]),
}  # fmt: skip

# OCHA response plans that the Financial Tracking Service does not list as separate appeals.
# Found by web search on 22 December 2026, so there may be others. A date without a day means that only
# the month is known. unocha.org refused automated reading, so the 2025 amount is from search text.
OCHA = "https://www.unocha.org/publications/report/syrian-arab-republic/"
PLANS = [
    dict(title="Water Crisis in Northern and Northeast Syria: Immediate Response and Funding Requirements",
         date="2021-09-09", usd=251_400_000, cls="related", ref="OCHA-2021",
         url="https://www.ecoi.net/en/file/local/2060265/water_crisis_response_plan-september_2021.pdf",
         why="Amount requested. The plan names low rainfall, heat and low river flow, and counts $51M as already "
             "received, including about $10M from CERF and $10M from the Syria Humanitarian Fund."),
    dict(title="Response to the Water Crisis in Syria: Critical Response and Funding Requirements",
         date="2022-08", usd=226_200_000, cls="related", ref="OCHA-2022",
         url="https://medbox.org/document/critical-response-and-funding-requirements-response-to-the-water-"
             "crisis-in-syria",
         why="Amount requested, from the plan’s summary page. Update of the 2021 plan."),
    dict(title="Response plan for drought-like conditions, July–December 2025", date="2025-07-31",
         usd=336_420_000, cls="drought", ref="OCHA-2025",
         url=OCHA + "addendum-syria-humanitarian-response-priorities-response-plan-drought-conditions-"
                    "july-december-2025",
         why="Amount requested, from OCHA’s summary of the plan. Addendum to the 2025 response priorities."),
]  # fmt: skip

# Read by hand on 21 December 2026. Anything not listed was searched for drought wording and had none.
CLASS = {
    "08-RR-SYR-11301": ("drought", "CERF's own emergency type is “Drought”. No description in the feed."),
    "09-RR-SYR-11329": ("drought", "CERF's own emergency type is “Drought”. No description in the feed."),
    "21-UF-SYR-48603": ("related", "“…a water crisis due to low rainfall, low levels of water flow into the "
                        "Euphrates River…”"),
    "22-UF-SYR-52447": ("related", "“…repeated natural disasters, including both drought and floods…”"),
    ("Syria", 2021, "1st Standard Allocation"): ("related", "“Alleviation of the impact of poor rainfall and "
                                                 "reported drought conditions…”"),
    ("Syria", 2021, "2nd Reserve Allocation 2021"): ("related", "“…scale up of efforts in response to the "
                                                     "impact of the water crisis…”"),
}  # fmt: skip
WORDS = r"drought|dry spell|water crisis|water scarcity|poor rainfall|low rainfall"


def text(*parts: object) -> str:
    s = " ".join(str(p) for p in parts if isinstance(p, str))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&\w+;", " ", s)).strip()


def funding() -> list[dict]:
    rows = []
    for a in json.loads((RAW / "cerf.json").read_text()):
        if a.get("countryCode") != "SYR" or a["year"] < 2006:
            continue
        t = text(*(v for k, v in a.items() if isinstance(v, str) and len(v) > 60))
        cls, why = CLASS.get(a["applicationCode"], ("none", ""))
        if cls == "none" and re.search(WORDS, t, re.IGNORECASE):
            raise ValueError(f"unclassified drought wording in {a['applicationCode']}")
        if cls == "none" and len(t) < 200:
            cls, why = (
                "unknown",
                f"CERF type: {a['emergencyTypeName']}. No description in the feed.",
            )
        date = (
            a["firstProjectApprovedDate"] or a["cn_ERC_EndorsementDate"] or f"{a['year']}-07-01"
        )[:10]
        window_name = "rapid response" if a["windowFullName"].startswith("Rapid") else "underfunded"
        rows.append(dict(fund="CERF", title=f"CERF {window_name}, {a['emergencyTypeName'].lower()}", date=date,
                         usd=a["totalAmountApproved"], cls=cls, why=why, ref=a["applicationCode"],
                         url=f"https://cerf.un.org/what-we-do/allocation/{a['year']}/summary/{a['applicationCode']}"))  # fmt: skip
    c = pd.read_csv(RAW / "cbpf.csv", encoding="utf-8-sig")
    for x in c[c.PooledFundName.isin(["Syria", "Syria Cross border"])].itertuples():
        t = text(x.AllocationTitle, x.AllocationSummary)
        title = text(x.AllocationTitle)
        cls, why = CLASS.get((x.PooledFundName, int(x.AllocationYear), title), ("none", ""))
        if cls == "none" and re.search(WORDS, t, re.IGNORECASE):
            raise ValueError(f"unclassified drought wording in {title}")
        if cls == "none" and len(t) < 200:
            cls, why = "unknown", "Title only in the feed."
        rows.append(dict(fund="Pooled fund", title=f"{x.PooledFundName}: {title}", usd=x.TotalApprovedBudget,
                         date=pd.to_datetime(x.PlannedStartDate).strftime("%Y-%m-%d"), cls=cls, why=why,
                         ref=str(x.AllocationTypeId), url=strategy(x.Documents)))  # fmt: skip
    for p in json.loads((RAW / "fts_plans.json").read_text())["data"]:
        if p["id"] in (300, 313):
            v = p["planVersion"]
            rows.append(dict(fund="UN appeal", title=v["name"], date=v["startDate"], cls="drought",
                             usd=p["revisedRequirements"], why="Amount requested (revised), not received.",
                             ref=str(p["id"]), url=f"https://fts.unocha.org/plans/{p['id']}/flows"))  # fmt: skip
    rows += [dict(fund="UN appeal", **p) for p in PLANS]
    return sorted(rows, key=lambda r: r["date"])


def strategy(documents: object) -> str | None:
    """The allocation's own strategy paper, from the fund's public document list, if there is one.
    The field repeats: file name ## id ## level ## address ##."""
    parts = str(documents).split("##") if isinstance(documents, str) else []
    files = [(parts[i], parts[i + 3]) for i in range(0, len(parts) - 3, 4)]
    good = [u for n, u in files if re.search(r"strategy|paper|concept|reserve|standard", n, re.IGNORECASE)
            and not re.search(r"annex|sop", n, re.IGNORECASE)]  # fmt: skip
    return next((u.strip() for u in good if u.strip().startswith("https://")), None)


def match(rows: list[dict], season: int) -> dict:
    """Funding approved from May after the failed season to April of the next year."""
    lo, hi = f"{season}-05-01", f"{season + 1}-04-30"
    got = [r for r in rows if lo <= r["date"] <= hi]
    out = {}
    for fund in ("CERF", "Pooled fund"):
        g = [r for r in got if r["fund"] == fund]
        kinds = {r["cls"] for r in g}
        best = next((k for k in ("drought", "related", "unknown", "none") if k in kinds), "nothing")
        if fund == "Pooled fund" and season < 2018:
            best = "nofeed"
        if fund == "CERF" and season < 2006:
            best = "before"
        out[fund] = dict(cls=best, n=len(g), usd=sum(r["usd"] or 0 for r in g),
                         usd_drought=sum(r["usd"] or 0 for r in g if r["cls"] in ("drought", "related")))  # fmt: skip
    out["appeal"] = [
        {k: r[k] for k in ("cls", "usd", "url")} for r in got if r["fund"] == "UN appeal"
    ]
    return out


def main() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    res = json.loads((OUT / "results.json").read_text())
    rows = funding()
    res["funding"] = rows
    for s in res["seasons"]:
        if s["status"] != "none":
            s["funding"] = match(rows, s["season"])
    res["sources"] = {
        k: dict(
            name=name, url=url, date=dt.date.fromtimestamp((RAW / f).stat().st_mtime).isoformat()
        )
        for k, (f, name, url) in SOURCES.items()
    }
    res["sources"]["plans"] = dict(
        name="OCHA response plans of 2021, 2022 and 2025", url=PLANS[-1]["url"], date="2026-12-22"
    )
    g = gpd.read_file(RAW / "bnd" / "syr_admin1.geojson")
    g["code"] = g.adm1_name.map(OLD_CODES)
    g["geometry"] = shapely.coverage_simplify(g.geometry.values, 0.012)
    shapes = {}
    for r in g.itertuples():
        polys = getattr(r.geometry, "geoms", [r.geometry])
        rings = [
            [[round(x, 3), round(y, 3)] for x, y in p.exterior.coords]
            for p in polys
            if p.area > 1e-3
        ]
        c = r.geometry.representative_point()
        shapes[r.code] = dict(rings=rings, label=[round(c.x, 3), round(c.y, 3)])
    assert sorted(shapes) == CODES
    res["shapes"] = shapes

    z = np.load(OUT / "grid.npz")
    keep = np.flatnonzero(z["inside"].ravel() >= 0.5)
    grid = dict(w=W, n=N, step=STEP, nx=NX, ny=NY, i=keep.tolist(), band=z["band"].ravel()[keep].tolist(),
                rain=z["rain"].ravel()[keep].round().astype(int).tolist())  # fmt: skip
    for k in ("crop", "rng"):
        grid[k] = (100 * z[k].ravel()[keep]).round().astype(int).tolist()
    grid["pop"] = z["pop"].ravel()[keep].round().astype(int).tolist()

    (SITE / "results.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    (SITE / "grid.json").write_text(json.dumps(grid, separators=(",", ":")))
    pd.DataFrame(rows).to_csv(OUT / "allocations.csv", index=False)


if __name__ == "__main__":
    main()
