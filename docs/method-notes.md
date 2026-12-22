# Method notes

The page explains the method for readers. These notes record the choices behind it, for anyone changing the code.

## Severity

- A season runs from November to April and is named by the year it ends in. Every indicator covers 1984 to 2025.
- Four factors each get a return period (Weibull, (n + 1) / rank): rainfall, temperature, root-zone soil moisture and crops. Severity is their geometric mean.
- 5 years or more is a severe drought (`drought` in the data), 3 to 5 a moderate drought (`near`).
- **Crops count once.** ASI and NDVI come from similar satellite data, so their return periods are averaged and ranked again.
- **SPI** ranks seasons in the same order as rainfall totals, so the rainfall factor is labelled SPI. **SPEI** repeats rain and heat, so it is shown but not counted. Averaging all six indicators equally gives the same six severe droughts, with 2021 at 4.98.
- **Why not a simple average:** 2024 was the hottest season but had normal rain, soil and crops. It would score 1 in 12.
- National figures are weighted by cropland.

## How firm the list is

Severe droughts: 1989, 1999, 2008, 2014, 2018 and 2025.

- 1989, 2008 and 2025 hold in every version tested.
- 2014 drops out without soil moisture, and 1999 without heat.
- 2018 drops out without heat, without crops, or with NDVI as the only crop measure.
- ERA5 rainfall in place of WFP's series gives the same six.

## Data

- WFP's governorate rainfall is CHIRPS v2. The zone map uses CHIRPS v3, which is wetter.
- ERA5 rainfall comes from the public SEAS5 product, which stores log1p of mm a day × 10,000.
- Soil moisture and temperature are MERRA-2, from NASA POWER.

## Funding

- CERF and pooled fund records were searched for drought wording and classified by hand (`CLASS` in `scripts/build_site.py`), keeping the quote behind each choice.
- A season is matched with allocations approved from May after it ends to the following April. The pooled fund feed starts in 2018.
- "Not mentioned" describes the published record. It does not show that a drought response was needed and refused.
- OCHA's water crisis plans of 2021 and 2022 and its 2025 drought plan are not separate appeals in the Financial Tracking Service. They were added by hand (`PLANS`), so there may be others.

## Open points

- The amount requested in the 2025 drought plan comes from a summary and should be checked against the plan.
- The public strategy papers of the eight pooled fund allocations matched to 2018 have not been read, so those stay "no description".
- Not covered: river flow, groundwater, livestock, food prices, displacement and JRC ASAP.
