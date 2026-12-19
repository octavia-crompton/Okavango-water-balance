## DSWE - Inman Lyons comparison

Analysis of Okavango Delta flood dynamics using CYGNSS, DSWE (Landsat/Sentinel-2), GRACE, CHIRPS, and GRDC discharge data.

<p align="center">
  <img src="assets/okavango_satellite.jpg" alt="SeaWiFS satellite image of the Okavango Delta" width="700"/>
  <br/>
  <em>SeaWiFS satellite image of the Okavango Delta, Botswana — a UNESCO World Heritage Site and one of the world's largest inland deltas. Image: NASA/Wikimedia Commons (public domain).</em>
</p>

---

## Project structure

```
src/
  gee_utils.py          — GCS/GEE upload helpers (gsutil wrappers, asset management)
  okavango_fronts.py    — Core analysis library: wet/dry front detection, front-normal
                          velocity, channel-parallel velocity, regional composites
  figures.py            — Shared figure saving utilities (registry-based)
  grace_blocks.py, et_products.py, ee_monthly.py, precip.py, discharge.py,
  balance.py, lateral_flux.py, balance_plots.py, cache.py
                        — GRACE mass-balance pipeline (see docs/mass_balance.md)

notebooks/
  CYGNSS Okavango – Front-Normal Velocity.ipynb
                        — Merges daily CYGNSS NetCDF tiles; computes front-normal and
                          channel-parallel flood-pulse velocities; monthly composites
                          of expansion/contraction speed
  GRACE.ipynb           — GRACE/GRACE-FO terrestrial water storage anomaly analysis
  GRDC timeseries.ipynb — GRDC station discharge time series
  Mohembo time series.ipynb
                        — Mohembo gauge analysis and comparison with remote sensing
  mass_balance_grace_{3block,2east,1block_ne,dry_control,aral_sea,mingomba}.ipynb
                        — Monthly water budget Qin + P − ET − ΔS over GRACE mascon
                          blocks (see docs/mass_balance.md)
  flood_prediction_okavango.ipynb
                        — Monthly and annual discharge prediction from remote-sensing
                          predictors, scored against seasonal / climatology baselines
  dswe_IL_compare.ipynb — DSWE vs. Inman-Lyons inundation product comparison
  dswe_image_export.ipynb
                        — Export DSWE-derived rasters from GEE
  ET comparison over the delta.ipynb
                        — Evapotranspiration comparison over the Okavango Delta
  bucket_to_gee.ipynb   — Discover COGs in a GCS bucket and upload to GEE
  manage_gee_assets_okavango.ipynb
                        — Okavango-focused GEE asset maintenance
  download CYGNSS data.ipynb
                        — Download and stage raw CYGNSS NetCDF files
  download Chirps.ipynb — Download CHIRPS precipitation data
  archive/              — Date-prefixed archived notebooks

data/
  cygnss_okavango_daily/   — Per-day CYGNSS NetCDF tiles
  regions/                 — GeoPackages for basin/region masks (okavango_regions.gpkg)
  processed/               — Cached intermediate products (FNV monthly composites, etc.)
  chirps/                  — CHIRPS monthly precipitation grids
  grace_okavango_out/      — GRACE output for Okavango basin
  IL-OkavangoDelta_flooding-master/
                           — Inman-Lyons inundation reference dataset

data/GRDC_station_data/     — GRDC daily discharge files (.Cmd.txt) + basin GeoJSONs
```

---

## Requirements

Install Python dependencies:

```bash
pip install -e .
# or
pip install -r requirements.txt
```

Key dependencies: `xarray`, `numpy`, `pandas`, `geopandas`, `regionmask`, `shapely`,
`matplotlib`, `cartopy`, `earthengine-api`, `geemap`, `pyproj`, `netcdf4`.

Authenticate once for Earth Engine and GCloud:

```bash
earthengine authenticate
gcloud auth login
gcloud auth application-default login
```

---

## Key analysis: GRACE mass balance

`docs/mass_balance.md` describes the monthly water budget `Qin + P − ET − ΔS`
over JPL mascon blocks: the six notebooks, the `src/` modules behind them, the
conventions chosen (GRACE from the local netCDF, centred ΔS, pro-rated ET
composites, ≥ 4-product ET median) and the known limitations.

### How gaps in GRACE are handled

The GRACE record used here runs from April 2002 to July 2025: 280 months, of which
246 have a solution and 34 do not. The missing months are the same in all six
notebooks, because they come from the satellites, not the region.

| Gap | Months missing | Treatment |
|---|---|---|
| 11 single months | 11 | Storage is linearly interpolated between its two neighbours |
| 6 two-month gaps | 12 | Left empty |
| Between GRACE and GRACE-FO, July 2017 – May 2018 | 11 | Left empty |

- **The gap between the missions is never filled**, by interpolation, a model or
  another dataset.
- **ΔS loses more months than storage does.** ΔS is a centred difference,
  `(S[t+1] − S[t−1]) / 2`, so it needs the months on both sides. Around the mission
  gap it is missing for 17 months (June 2017 – October 2018). Over the whole record
  ΔS exists for 241 of 280 months, and 22 of those rely on an interpolated month.
- **Months without ΔS are dropped from the balance**: they have no residual and do not
  enter RMSEs, means or fits. P and ET for those months are still plotted.
- **Filled values are flagged** in `mass_balance.csv` (`TWS_filled`,
  `dS_uses_filled_tws`) and drawn as hollow markers in the ΔS panel.

Two consequences when reading the results:

- **Cumulative plots skip the missing months.** The line across a gap only joins the
  months on either side, and changes during the gap are not counted. Since 31 of the 39
  months without ΔS fall in April–October, when storage over the southern African
  domains mostly falls, ∑ΔS drifts upward there. For Mingomba it reaches +105 km³,
  while annual mean storage rose by only about 9 km³ from 2003 to 2024. Use the plots to
  compare ∑ΔS with the summed fluxes over the same months, not as a storage trend.
- **Simple means over the available months lean towards the wet season.** The Mingomba
  annual budget avoids this by averaging each calendar month first, then summing the
  twelve means.

The code is `_fill_short_gaps` and `assemble_balance` in `src/balance.py`; the longest
gap to interpolate is set by `fill_tws_gap_months` (default 1).

---

## Key analysis: front-normal velocity (CYGNSS)

`src/okavango_fronts.py` provides the core flood-front analysis tools:

| Function | Description |
|---|---|
| `front_normal_velocity(da, t1, t2)` | Signed front-normal speed (m/day) between two dates |
| `front_speed_along_channels(ds_perp, gdf)` | Per-reach median speed along a channel network |
| `velocity_parallel_to_nearest_channel_field(ds_perp, gdf)` | Pixel-level component parallel to nearest channel |
| `classify_front_direction(ds_perp)` | Classify front motion relative to SE or an apex point |

Typical workflow in `CYGNSS Okavango – Front-Normal Velocity.ipynb`:

```python
from src.okavango_fronts import front_normal_velocity, front_speed_along_channels

da = xr.open_mfdataset("data/cygnss_okavango_daily/*.nc", ...)["variable"]
ds = front_normal_velocity(da, "2019-05-15", "2019-06-01", front_value=0.5)
ds["v_normal"].plot(cmap="RdBu_r", robust=True)
```

---

## Example results

### Flood-pulse phase space — water year 2019

<p align="center">
  <img src="assets/phaseplot_WY2019.png" alt="Phase plot of flood extent vs discharge, WY2019" width="600"/>
  <br/>
  <em>Flood extent (inundated area) vs. Mohembo discharge for water year 2019, showing the characteristic hysteresis loop of the Okavango flood pulse.</em>
</p>

### Mohembo discharge time series

<p align="center">
  <img src="assets/mohembo_timeseries.png" alt="Mohembo gauge discharge time series" width="700"/>
  <br/>
  <em>Daily discharge at the Mohembo gauging station (GRDC station 1357100) — the primary inflow to the Okavango Delta.</em>
</p>

---

## Development

- Analysis utilities live in `src/okavango_fronts.py` — extend there rather than duplicating in notebooks.
- GEE/GCS helpers live in `src/gee_utils.py`.
- Figure paths are tracked in `figures/registry.txt` via `src/figures.py`.
- Install the package in editable mode (`pip install -e .`) so `from src.X import Y` works from any notebook.

