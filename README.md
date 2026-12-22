# Syria drought: past droughts and CERF response

**Site:** <https://ocha-dap.github.io/ds-aa-syr-drought/>

When has Syria been in drought, what did CERF and other humanitarian funds allocate, and how early could the next drought be seen coming? This is a draft for feedback, not a trigger proposal. To comment, open an issue in this repository.

## What is here

| Path | Content |
|---|---|
| `pages/` | The site: plain HTML and JavaScript, with its data in `pages/data/` |
| `scripts/` | Downloads, analysis and the data files for the site |
| `data/processed/` | Tables to reuse: ranked seasons, national indicators, governorates and classified allocations |
| `docs/method-notes.md` | Method choices, checks and known gaps |
| `archive/2025-book/` | Earlier Quarto book on the 2024/25 season, with a Somalia comparison |

## Rebuild

Needs [uv](https://docs.astral.sh/uv/). All inputs are public and need no login.

```bash
uv run python scripts/fetch.py        # downloads into data/raw, which is not committed
uv run python scripts/fetch_grids.py  # rainfall and land cover grids, past forecasts, crop statistics
uv run python scripts/analyse.py      # severity, El Niño and forecast checks
uv run python scripts/build_site.py   # writes pages/data
python3 -m http.server --directory pages
```

`fetch.py` keeps files that already exist, so delete `data/raw` to refresh them. The boundaries arrive as a zip: extract `syr_admin1.geojson` into `data/raw/bnd/`.

A push to `main` that changes `pages/` updates the site.

## License

This project is licensed under the MIT License. The source datasets keep their own licences.
