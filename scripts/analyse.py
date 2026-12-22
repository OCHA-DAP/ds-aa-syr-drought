"""All numbers behind the page. Reads data/raw, writes data/processed/results.json and CSVs.

A season runs November to April and is named by the year it ends in (2008 = 2007/08).
"""

import gzip
import io
import json
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy import ndimage, stats

ROOT = Path(__file__).parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
W, S, E, N, STEP = 35.5, 32.0, 42.5, 37.5, 0.05
NX, NY = round((E - W) / STEP), round((N - S) / STEP)
FIRST, LAST = 1984, 2025  # seasons every indicator covers
YEARS = list(range(FIRST, LAST + 1))
SEASON = [11, 12, 1, 2, 3, 4]
RP_DROUGHT = 5  # average return period that makes a severe drought
RP_NEAR = 3  # and a moderate one (status "near")
ASI_NAMES = {
    "Dara": "SY12", "Al_Qunaytirah": "SY14", "City_Damascus": "SY01", "Damascus": "SY03",
    "As_Suweida": "SY13", "Raqqa": "SY11", "Dayr_Az_Zor": "SY09", "Hassakeh": "SY08",
    "Aleppo": "SY02", "Homs": "SY04", "Hama": "SY05", "Lattakia": "SY06", "Idleb": "SY07",
    "Tartous": "SY10",
}  # fmt: skip
# The 2024 boundary file uses SYR.001 codes; rainfall, NDVI and SEAS5 use the earlier SY01 codes.
OLD_CODES = {
    "Damascus": "SY01", "Aleppo": "SY02", "Rural Damascus": "SY03", "Homs": "SY04", "Hama": "SY05",
    "Lattakia": "SY06", "Idleb": "SY07", "Al-Hasakeh": "SY08", "Deir-ez-Zor": "SY09", "Tartous": "SY10",
    "Ar-Raqqa": "SY11", "Dar'a": "SY12", "As-Sweida": "SY13", "Quneitra": "SY14",
}  # fmt: skip
BANDS = [(350, 9999, "Over 350 mm"), (250, 350, "250–350 mm"), (200, 250, "200–250 mm"),
         (0, 200, "Under 200 mm")]  # fmt: skip


def season_of(year: pd.Series, month: pd.Series) -> pd.Series:
    return year + (month >= 9).astype(int)


def return_period(s: pd.Series, worst: str) -> pd.Series:
    """Weibull (n + 1) / rank, rank 1 = worst. `worst` is 'low' or 'high'."""
    return (s.notna().sum() + 1) / s.rank(ascending=worst == "low", method="average")


def detrend(s: pd.Series) -> pd.Series:
    x = s.dropna()
    fit = stats.linregress(x.index.astype(float), x.values)
    return s - (fit.intercept + fit.slope * s.index.astype(float))


def spi(total: pd.Series) -> pd.Series:
    a, loc, scale = stats.gamma.fit(total[total > 0], floc=0)
    p0 = (total == 0).mean()
    return pd.Series(
        stats.norm.ppf(p0 + (1 - p0) * stats.gamma.cdf(total, a, loc, scale)), total.index
    )


# ---------------------------------------------------------------- places
adm1 = gpd.read_file(RAW / "bnd" / "syr_admin1.geojson")
adm1["adm1_pcode"] = adm1.adm1_name.map(OLD_CODES)
assert adm1.adm1_pcode.is_unique and adm1.adm1_pcode.notna().all(), adm1.adm1_name.tolist()
adm1 = adm1.sort_values("adm1_pcode")
adm1 = adm1.reset_index(drop=True)
CODES = list(adm1.adm1_pcode)
NAME = dict(zip(adm1.adm1_pcode, adm1.adm1_name))


def cell_weights() -> np.ndarray:
    """Share of each 0.05-degree cell inside each governorate (10 x 10 sub-cells)."""
    k = 10
    ids = rasterize(
        [(g, i + 1) for i, g in enumerate(adm1.geometry)],
        out_shape=(NY * k, NX * k),
        transform=from_origin(W, N, STEP / k, STEP / k),
    )
    blocks = ids.reshape(NY, k, NX, k).transpose(0, 2, 1, 3).reshape(NY, NX, k * k)
    return np.stack([(blocks == i + 1).mean(-1) for i in range(len(CODES))])


WEIGHT = cell_weights()
LAT = N - STEP / 2 - STEP * np.arange(NY)
CELL_KM2 = (111.32 * STEP) ** 2 * np.cos(np.radians(LAT))[:, None] * np.ones((1, NX))
crop, rng, bare, built, tree = np.load(RAW / "worldcover.npy").astype(float)
rain_clim = np.load(RAW / "chirps.npy").mean(0)
# a few coastal cells are sea in CHIRPS: use the nearest land cell
sea = np.isnan(rain_clim)
rain_clim = rain_clim[
    tuple(ndimage.distance_transform_edt(sea, return_distances=False, return_indices=True))
]
band = np.select([(rain_clim >= lo) & (rain_clim < hi) for lo, hi, _ in BANDS], [0, 1, 2, 3], -1)

with rasterio.open(RAW / "worldpop_2020_1km.tif") as src:
    pop = src.read(1).astype(float)
    pop[(pop < 0) | (pop == src.nodata)] = 0
    rows, cols = np.indices(pop.shape)
    xs = src.transform.c + (cols + 0.5) * src.transform.a
    ys = src.transform.f + (rows + 0.5) * src.transform.e
gi, gj = ((N - ys) / STEP).astype(int), ((xs - W) / STEP).astype(int)
ok = (gi >= 0) & (gi < NY) & (gj >= 0) & (gj < NX)
POP = np.zeros((NY, NX))
np.add.at(POP, (gi[ok], gj[ok]), pop[ok])

inside = WEIGHT.sum(0)
places = []
for i, c in enumerate(CODES):
    w = WEIGHT[i]
    share = np.divide(w, inside, out=np.zeros_like(w), where=inside > 0)
    area = (w * CELL_KM2).sum()
    places.append(
        dict(code=c, name=NAME[c], area_km2=area, crop_km2=(w * CELL_KM2 * crop).sum(),
             range_km2=(w * CELL_KM2 * rng).sum(), pop=(POP * share).sum(),
             rain_v3=(w * CELL_KM2 * rain_clim).sum() / area)
    )  # fmt: skip
places = pd.DataFrame(places).set_index("code")


CROP_W = places.crop_km2 / places.crop_km2.sum()

fews = pd.read_csv(RAW / "fews_crops.csv", low_memory=False, encoding="utf-8-sig")
wheat = fews[(fews["product"] == "Wheat Grain") & (fews.indicator == "Area Planted")]
irr = wheat.pivot_table(
    index="admin_1", columns="crop_production_system", values="value", aggfunc="sum"
)

# ---------------------------------------------------------------- rainfall
rain = pd.read_csv(RAW / "rainfall.csv", parse_dates=["date"])
rain = rain[(rain.adm_level == 1) & rain.PCODE.isin(CODES)]
rain["y"], rain["m"] = rain.date.dt.year, rain.date.dt.month
monthly = rain.groupby(["PCODE", "y", "m"]).agg(mm=("rfh", "sum"), n=("rfh", "count")).reset_index()
monthly = monthly[monthly.n == 3]
monthly["season"] = season_of(monthly.y, monthly.m)
base = monthly[monthly.y.between(1991, 2020)]
calendar = base.groupby(["PCODE", "m"]).mm.mean().unstack()
calendar_dry = base.groupby(["PCODE", "m"]).mm.quantile(0.2).unstack()
# WFP's series is CHIRPS v2; the zone grid (rain_v3) is CHIRPS v3, which is wetter
places["rain_mm"] = calendar.sum(axis=1)


def window(months: list[int], df: pd.DataFrame = monthly, col: str = "mm") -> pd.DataFrame:
    """Season x governorate total, complete windows only."""
    d = df[df.m.isin(months)].groupby(["season", "PCODE"])[col].agg(["sum", "count"])
    return d["sum"].where(d["count"] == len(months)).unstack()


# ---------------------------------------------------------------- temperature and soil (MERRA-2)
def power(name: str) -> pd.DataFrame:
    """Monthly governorate means, weighted by the area of each grid cell inside the polygon."""
    feats = json.loads((RAW / f"power_{name}.json").read_text())["features"]
    vals = pd.DataFrame([f["properties"]["parameter"][name] for f in feats]).replace(-999, np.nan)
    vals = vals[[c for c in vals if not c.endswith("13")]]
    land = vals.notna().all(axis=1).values  # soil moisture is empty over the sea
    vals = vals[land]
    pts = pd.DataFrame([f["geometry"]["coordinates"][:2] for f in feats], columns=["x", "y"])[land]
    cy, cx = np.meshgrid(LAT, W + STEP / 2 + STEP * np.arange(NX), indexing="ij")
    near = np.argmin(
        ((cx.ravel()[:, None] - pts.x.values) / 0.625) ** 2
        + ((cy.ravel()[:, None] - pts.y.values) / 0.5) ** 2, axis=1)  # fmt: skip
    out = {}
    for i, c in enumerate(CODES):
        w = np.bincount(near, (WEIGHT[i] * CELL_KM2).ravel(), len(pts))
        out[c] = (vals.values * w[:, None]).sum(0) / w.sum()
    d = pd.DataFrame(out, index=pd.to_datetime(vals.columns, format="%Y%m"))
    d.columns.name = "PCODE"
    d = d.stack().rename("v").rename_axis(["date", "PCODE"]).reset_index()
    d["y"], d["m"] = d.date.dt.year, d.date.dt.month
    d["season"] = season_of(d.y, d.m)
    return d


temp, soil = power("T2M"), power("GWETROOT")


def thornthwaite(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    clim = d.groupby(["PCODE", "m"]).v.mean().clip(lower=0)
    heat = ((clim / 5) ** 1.514).groupby("PCODE").sum()
    lat = dict(zip(CODES, adm1.geometry.representative_point().y))
    i = d.PCODE.map(heat)
    a = 6.75e-7 * i**3 - 7.71e-5 * i**2 + 1.792e-2 * i + 0.49239
    decl = 0.409 * np.sin(2 * np.pi * (30.4 * d.m - 15) / 365 - 1.39)
    phi = np.radians(d.PCODE.map(lat))
    daylight = 24 / np.pi * np.arccos(-np.tan(phi) * np.tan(decl))
    days = d.date.dt.days_in_month
    d["pet"] = 16 * daylight / 12 * days / 30 * (10 * d.v.clip(lower=0) / i) ** a
    return d


pet = thornthwaite(temp)
season_rain = window(SEASON)
season_temp = window(SEASON, temp, "v") / 6
season_soil = window(SEASON, soil, "v") / 6
balance = season_rain - window(SEASON, pet, "pet")

# ---------------------------------------------------------------- vegetation
asi = pd.read_csv(RAW / "asi_annual.csv", encoding="utf-8-sig")
asi = asi[asi.CROP_MASK == "Cropland"]
asi_nat = asi[asi.PROVINCE == "ALL"].set_index("YEAR").DATA.astype(float).sort_index()
asi["PCODE"] = asi.PROVINCE.map(ASI_NAMES)
asi_adm = asi.dropna(subset="PCODE").pivot_table(index="YEAR", columns="PCODE", values="DATA")
# March-April greenness of cropland
ndvi = pd.read_csv(RAW / "ndvi_fao.csv", encoding="utf-8-sig")
ndvi = ndvi[ndvi.Month.isin([3, 4])].assign(PCODE=ndvi.Province.map(ASI_NAMES))
ndvi_adm = ndvi.pivot_table(index="Year", columns="PCODE", values="Data")


def national(d: pd.DataFrame) -> pd.Series:
    """Weighted by cropland, so that the figure speaks for farming areas, not desert."""
    return (d[CODES] * CROP_W[CODES]).sum(axis=1, min_count=len(CODES))


NAT = pd.DataFrame({
    "rain": national(season_rain), "balance": national(balance), "soil": national(season_soil),
    "asi": asi_nat, "temp": national(season_temp), "ndvi": national(ndvi_adm),
})  # fmt: skip
WORST = {
    "rain": "low",
    "balance": "low",
    "soil": "low",
    "asi": "high",
    "temp": "high",
    "ndvi": "low",
}
ADM = {"rain": season_rain, "balance": balance, "soil": season_soil, "asi": asi_adm, "temp": season_temp,
       "ndvi": ndvi_adm}  # fmt: skip
RP = pd.DataFrame({k: return_period(NAT[k].reindex(YEARS), w) for k, w in WORST.items()})
RP_ADM = {k: ADM[k].reindex(YEARS).apply(return_period, worst=w) for k, w in WORST.items()}
ASPECTS = ["rain", "temp", "soil", "crop"]  # lack of rain, heat, dry soil, poor crops


def average(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    return np.exp((np.log(a) + np.log(b)) / 2)


# ASI is derived from satellite greenness, so ASI and NDVI are two readings of one aspect: average the
# two return periods, then rank again so that the crop value still means 1 in N seasons.
RP["crop"] = return_period(average(RP.asi, RP.ndvi), "high")
RP_ADM["crop"] = average(RP_ADM["asi"][CODES], RP_ADM["ndvi"][CODES]).apply(
    return_period, worst="high"
)


def score(rp: dict) -> pd.DataFrame:
    """Severity: geometric mean of the four return periods. An arithmetic mean would let one extreme
    aspect decide alone (2024 was the hottest season but wet, and would average 1 in 12)."""
    return np.exp(sum(np.log(rp[a]) for a in ASPECTS) / len(ASPECTS))


def droughts(rp: dict, limit: float = RP_DROUGHT) -> list[int]:
    v = score(rp)
    return [int(y) for y in YEARS if v[y] >= limit]


severity = score(RP)
severity_adm = score({a: RP_ADM[a][CODES] for a in ASPECTS})
area_hit = ((severity_adm >= RP_DROUGHT) * CROP_W[CODES]).sum(axis=1)

# ---------------------------------------------------------------- harvest
with zipfile.ZipFile(RAW / "faostat_asia.zip") as z:
    f = next(n for n in z.namelist() if n.endswith("NOFLAG.csv"))
    fao = pd.read_csv(io.BytesIO(z.read(f)), encoding="latin-1", low_memory=False)
fao = fao[fao.Area.str.startswith("Syria") & fao.Item.isin(["Wheat", "Barley"])]
fao = fao[fao.Element.isin(["Yield", "Production"])].set_index(["Item", "Element"])
fao = fao[[c for c in fao if c.startswith("Y") and c[1:].isdigit()]].T
fao.index = fao.index.str[1:].astype(int)
harvest = {}
for item in ("Wheat", "Barley"):
    y = fao[(item, "Yield")].astype(float).loc[FIRST:].dropna()
    harvest[item] = 100 * detrend(y) / (y - detrend(y))  # % above or below trend

# ---------------------------------------------------------------- drought list
listing = pd.DataFrame({"severity": severity, "area": area_hit})
for k in RP:
    listing[f"rp_{k}"] = RP[k]
listing["spi"] = spi(NAT.rain.reindex(YEARS))
listing["rain_pct"] = 100 * NAT.rain / NAT.rain.reindex(YEARS).mean()
listing["asi"], listing["temp"] = NAT.asi, NAT.temp - NAT.temp.reindex(YEARS).mean()
listing["wheat"], listing["barley"] = harvest["Wheat"], harvest["Barley"]
listing["status"] = np.select(
    [severity >= RP_DROUGHT, severity >= RP_NEAR], ["drought", "near"], "none"
)
DROUGHTS = list(listing[listing.status == "drought"].index)
dt = NAT.reindex(YEARS)[["rain", "temp", "soil", "asi", "ndvi"]].apply(detrend)
rp_dt = {k: return_period(dt[k], WORST[k]) for k in dt}
rp_dt["crop"] = return_period(average(rp_dt["asi"], rp_dt["ndvi"]), "high")
sens = {"trends removed": droughts(rp_dt), "crop stress only": droughts(RP.assign(crop=RP.asi)),
        "greenness only": droughts(RP.assign(crop=RP.ndvi))}  # fmt: skip
for a, lab in {
    "rain": "rainfall",
    "temp": "heat",
    "soil": "soil moisture",
    "crop": "crops",
}.items():
    v = np.exp(np.log(RP[[x for x in ASPECTS if x != a]]).mean(axis=1))
    sens[f"without {lab}"] = [int(y) for y in YEARS if v[y] >= RP_DROUGHT]

# ---------------------------------------------------------------- cross-check with a second rainfall record
# ERA5 observations inside the team's SEAS5 product: Nov-Jan plus Feb-Apr is the whole season
explorer = json.loads(gzip.open(RAW / "seas5_explorer.json.gz").read())


def era5(code: str) -> pd.Series:
    """Season total in mm. The product stores log1p of mm a day, times 10,000."""
    parts = []
    for tri, shift, days in (("NDJ", 1, 92), ("FMA", 0, 89)):
        t = explorer["units"][code]["tri"][tri]
        first = t["y0"] + shift
        v = pd.Series(t["obs"], dtype=float, index=range(first, first + len(t["obs"])))
        parts.append(np.expm1(v / 1e4) * days)
    return sum(parts).dropna()


ERA = pd.DataFrame({c: era5(c) for c in CODES})
era_nat = national(ERA)
era_rp = return_period(era_nat.reindex(YEARS), "low")
swap = RP.assign(rain=era_rp)
j = pd.concat([NAT.rain, era_nat], axis=1, keys=["a", "b"]).reindex(YEARS)
era_adm = {
    c: round(float(stats.spearmanr(ERA[c].reindex(YEARS), season_rain[c].reindex(YEARS))[0]), 2)
    for c in CODES
}
crosscheck = dict(
    r=round(float(stats.spearmanr(j.a, j.b)[0]), 2), adm=era_adm,
    droughts=droughts(swap),
    rows=[dict(season=y, wfp=round(100 * j.a[y] / j.a.mean()), era5=round(100 * j.b[y] / j.b.mean()),
               rp_wfp=RP.rain[y], rp_era5=era_rp[y]) for y in YEARS],
)  # fmt: skip

# ---------------------------------------------------------------- El Nino
oni = pd.read_csv(RAW / "oni.txt", sep=r"\s+")
CENTRE = {"SON": 10, "OND": 11, "NDJ": 12, "DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4}
oni = oni[oni.SEAS.isin(CENTRE)]
oni["season"] = oni.YR + oni.SEAS.isin(["SON", "OND", "NDJ"]).astype(int)
oni = oni.pivot_table(index="season", columns="SEAS", values="ANOM")
WINDOWS = {"Oct–Dec": ([10, 11, 12], "OND"), "Nov–Jan": ([11, 12, 1], "NDJ"), "Dec–Feb": ([12, 1, 2], "DJF"),
           "Jan–Mar": ([1, 2, 3], "JFM"), "Feb–Apr": ([2, 3, 4], "FMA"), "Nov–Apr": (SEASON, "NDJ")}  # fmt: skip
enso_r = {}
for lab, (ms, idx) in WINDOWS.items():
    d = window(ms)
    d["SY"] = national(d)
    enso_r[lab] = {}
    for c in ["SY", *CODES]:
        j = pd.concat([d[c], oni[idx]], axis=1, keys=["a", "b"]).dropna()
        r, p = stats.spearmanr(j.a, j.b)
        enso_r[lab][c] = [round(float(r), 2), round(float(p), 3), len(j)]
phase = pd.cut(oni.NDJ, [-9, -0.5, 0.4999, 9], labels=["La Niña", "Neutral", "El Niño"])
full_rain = NAT.rain.dropna()
enso_years = []
for y in full_rain.index:
    enso_years.append(dict(season=int(y), oni=float(oni.NDJ[y]), phase=str(phase[y]),
                           rain_pct=round(float(100 * full_rain[y] / full_rain.mean()), 1),
                           asi=float(NAT.asi.get(y, np.nan)), status=listing.status.get(y, "n/a")))  # fmt: skip
ey = pd.DataFrame(enso_years)
dry_limit = ey.rain_pct.quantile(1 / 3)
enso_phase = [
    dict(phase=p, n=len(g), rain_pct=round(g.rain_pct.mean(), 1), dry_third=int((g.rain_pct <= dry_limit).sum()),
         asi=round(g.asi.mean(), 1), droughts=int((g.status == "drought").sum()),
         n_ranked=int((g.status != "n/a").sum()))
    for p, g in ey.groupby("phase")
]  # fmt: skip
# the same test with ERA5 rainfall, over the seasons both records cover
both = pd.concat([full_rain, era_nat], axis=1, keys=["wfp", "era5"]).dropna()
both["phase"] = [str(phase[y]) for y in both.index]
enso_check = {}
for k in ("wfp", "era5"):
    v = both[k]
    dry = v <= v.quantile(1 / 3)
    r, pv = stats.spearmanr(v, oni.NDJ[v.index])
    enso_check[k] = dict(
        r=round(float(r), 2), p=round(float(pv), 3), n=len(v), driest=[int(y) for y in v.nsmallest(5).index],
        phase={q: [int(dry[both.phase == q].sum()), int((both.phase == q).sum()), round(float(100 * v[both.phase == q].mean() / v.mean()))]
               for q in ("La Niña", "Neutral", "El Niño")},
    )  # fmt: skip
# ---------------------------------------------------------------- forecasts and early signals
skill = json.loads((RAW / "seas5_skill.json").read_text())
keys = [t["key"] for t in skill["trimesters"]]
SHOW = ["OND", "NDJ", "DJF", "JFM", "FMA", "MAM"]
r_nat = skill["countries"]["SYR"]["r"]
seas5 = {
    "national": [[r_nat[lead + 2][keys.index(t)] for t in SHOW] for lead in range(5)],
    "adm": {},
}
for c in CODES:
    seas5["adm"][c] = [
        [explorer["units"][c]["r_dt"][lead + 2][keys.index(t)] for t in SHOW] for lead in range(5)
    ]
hist = json.loads((RAW / "seas5_history.json").read_text())


def fc(month: int, tri: str) -> pd.Series:
    d = {
        int(k.split("-")[0]) + 1: v[tri]["pct"]
        for k, v in hist.items()
        if v and k.endswith(f"-{month}")
    }
    return pd.Series(d).sort_index()


soil_nat = national(window([1], soil, "v")), national(window([2], soil, "v"))
SIGNALS = {
    "La Niña in Sep–Nov": ("Early Dec", oni.SON, "low", "index"),
    "ECMWF, issued Oct, for Nov–Jan": ("Early Oct", fc(10, "NDJ"), "low", "forecast"),
    "ECMWF, issued Nov, for Dec–Feb": ("Early Nov", fc(11, "DJF"), "low", "forecast"),
    "ECMWF, issued Dec, for Jan–Mar": ("Early Dec", fc(12, "JFM"), "low", "forecast"),
    "Observed rain, Nov–Dec": ("Early Jan", national(window([11, 12])), "low", "observed"),
    "Observed rain, Nov–Jan": ("Early Feb", national(window([11, 12, 1])), "low", "observed"),
    "Observed rain, Nov–Feb": ("Early Mar", national(window([11, 12, 1, 2])), "low", "observed"),
    "Soil moisture, January": ("Early Feb", soil_nat[0], "low", "observed"),
    "Soil moisture, February": ("Early Mar", soil_nat[1], "low", "observed"),
}
signals = []
for lab, (when, s, worst, kind) in SIGNALS.items():
    s = s.reindex(YEARS)
    on = [int(y) for y in YEARS if return_period(s, worst)[y] >= RP_DROUGHT]
    hits = [y for y in on if y in DROUGHTS]
    signals.append(dict(label=lab, known=when, kind=kind, on=on, severe=hits))

# ---------------------------------------------------------------- save
OUT.mkdir(parents=True, exist_ok=True)
listing.round(3).to_csv(OUT / "drought_seasons.csv", index_label="season")
NAT.round(3).to_csv(OUT / "national_indicators.csv", index_label="season")
places.round(1).to_csv(OUT / "governorates.csv")


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else round(float(o), 3)
    return int(o) if isinstance(o, np.integer) else o


results = clean(dict(
    crosscheck=crosscheck, years=YEARS, codes=CODES, names=NAME, bands=[b[2] for b in BANDS],
    places=places.reset_index().to_dict("records"), wheat_area=irr.reset_index().to_dict("records"),
    calendar={c: calendar.loc[c].tolist() for c in CODES},
    calendar_dry={c: calendar_dry.loc[c].tolist() for c in CODES},
    seasons=listing.reset_index(names="season").to_dict("records"), droughts=DROUGHTS, sensitivity=sens,
    rp_adm={k: {c: RP_ADM[k][c].tolist() if c in RP_ADM[k] else None for c in CODES} for k in RP_ADM},
    severity_adm={c: severity_adm[c].round(2).tolist() for c in CODES},
    enso=dict(check=enso_check, r=enso_r, years=enso_years, phase=enso_phase,
              latest={k: float(v) for k, v in oni.loc[2027].dropna().items()}),
    seas5=dict(periods=SHOW, **seas5), signals=signals,
))  # fmt: skip
(OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False))
np.savez_compressed(
    OUT / "grid.npz", band=band, crop=crop, rng=rng, pop=POP, rain=rain_clim, inside=inside
)
