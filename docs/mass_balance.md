# GRACE mass balance of the Okavango Delta

Monthly water budget over JPL GRACE mascon blocks:

```
Qin + P − ET − ΔS = residual          (residual = Qout + G + errors)
```

| Term | Source | Module |
|---|---|---|
| Qin | GRDC monthly mean discharge at Mohembo (1357100), gap-filled ≤ 2 months | `src/discharge.py` |
| P | CHIRPS v2 daily, summed to months (Earth Engine); Mingomba also tests CHIRPS v3 and ERA5-Land | `src/precip.py` |
| ET | median of up to 8 products: MOD16A2GF, PML v2, TerraClimate, FLDAS, ERA5-Land, SSEBop, WaPOR v3 (Earth Engine) and GLEAM v4.2a (local netCDFs) | `src/et_products.py`, `src/ee_monthly.py` |
| ΔS | JPL RL06.3M mascon TWS from the local netCDF, centred difference | `src/grace_blocks.py`, `src/balance.py` |

## Notebooks

All six share the same structure and differ only in the domain, except that the
Mingomba notebook has no lateral-flux analysis and adds a river-crossing section. Each writes its
figures and maps to `figures/mass_balance/<GEOM_TAG>/` and its CSVs (including the
cached Earth Engine products) and `geometry_info.txt` to
`figures/mass_balance/<GEOM_TAG>/data/` (all git-ignored). The study-area map is
`study_area_map.html` in every domain (the dry control notebook also saves
`lateral_flow_test_map.html`, with the neighbours used in its §10); map colours mean the same everywhere
(green = budget domain, orange = lateral-flux proxy neighbours, purple = further
reference block, red = excluded block, brown outline = delta polygon / Aral bbox).

| Notebook | Domain | GEOM_TAG | Purpose |
|---|---|---|---|
| `mass_balance_grace_3block.ipynb` | NE + SE + SW blocks, 98 % of the delta polygon | `grace_3block` | **Primary delta budget**; also the head-gradient drivers (§13), regime-adaptive ensemble ET (§14) and a Darcy bound on subsurface flux (§15) |
| `mass_balance_grace_2east.ipynb` | NE + SE blocks, 94 % | `grace_2block_east` | Delta budget without the sparsely covered SW block |
| `mass_balance_grace_1block_ne.ipynb` | NE block only, 61 % | `grace_1block_ne` | Delta core |
| `mass_balance_grace_dry_control.ipynb` | block south of the SE block (Kalahari) | `grace_dry_control` | Null test: no inflow, `P − ET ≈ ΔS` |
| `mass_balance_grace_aral_sea.ipynb` | blocks covering the Aral Sea | `grace_aral_sea` | Method sanity check on a large known storage trend |
| `mass_balance_grace_mingomba.ipynb` | block holding the Mingomba Project (Zambian Copperbelt) | `grace_mingomba` | Wet, ungauged region: monthly residual = net outflow; the modelled long-term flow of every river crossing the domain edge (§4) enters the per-product diagnostics (§9, with the monthly shape of the Kafue gauge at Machiya Ferry), the cumulative plot (§10), the seasonality plot (§12) and the annual budget (§13); §14 repeats the budget with two other rainfall products |

Mascon block ids (`B018` etc.) are assigned in discovery order and are not stable
across code versions; identify blocks by their lon/lat extent, printed in each
notebook and saved to `geometry_info.txt`.

## Running

* Kernel: the notebooks are stored with the `ee-map` kernelspec
  (`~/anaconda3/envs/ee-map`), which also works headless. They run on the
  `ipyflow` kernel too (`~/anaconda3/share/jupyter/kernels/ipyflow`, which runs
  whichever `python` is first on `PATH`). Earth Engine must be
  authenticated (`src.gee_utils.ee_init`).
* `RUN_EE = False` (default) reads the Earth Engine products from the CSVs
  cached in the domain's `data/` folder and computes them only if a CSV is missing.
  Set `RUN_EE = True` to force a recompute (~20 min per notebook). A cached
  CSV that does not reach the end of the window (`END` = start of the current
  month) is still used, with a printed note.
* GRACE, GLEAM, Mohembo and the balance itself never need Earth Engine.
* Headless: `cd notebooks && jupyter nbconvert --to notebook --execute --inplace
  --ExecutePreprocessor.kernel_name=ee-map mass_balance_grace_<x>.ipynb`.
* Tests (no Earth Engine): `python -m pytest tests/test_mass_balance_modules.py`.
* `scripts/build_mass_balance_notebooks.py` (and `..._aligned_notebook.py`, which builds the 3-block notebook)
  regenerate the notebooks from templates. The `.ipynb` files are the source of
  truth; the builders are kept so that template-level changes can be reapplied.

## Conventions (and why)

* **GRACE comes only from the local netCDF**, labelled by the midpoint of each
  solution's `time_bounds`. The Earth Engine mascon asset's `system:index`
  dates are the day before each solution period; snapping them to months put
  ~90 % of solutions one month early and merged 11 pairs.
* **Every input is snapped to month start** (GLEAM stamps months at month end).
* **ΔS is a centred difference**, `(S[t+1] − S[t−1]) / 2`, on a continuous
  monthly grid, because a GRACE solution is the mean state of its month while
  P, ET and Q are month totals. Single missing GRACE months are linearly
  interpolated before differencing and flagged (`TWS_filled`,
  `dS_uses_filled_tws`; hollow markers in the ΔS panel). Gaps of two or more
  months, including the 11-month GRACE/GRACE-FO gap, are never bridged.
* **ET area means use valid pixels only**; the km³ total scales that mean to
  the full domain (`coverage` records the valid fraction). Months with no
  imagery are NaN, not 0. Sub-monthly composites (8-day MODIS/PML, WaPOR
  dekads) are pro-rated into calendar months by the mean daily rate of the
  overlapping images; months with under 75 % of their days covered are masked.
* **The ET median needs ≥ 4 products** (`min_et_products`). Coverage is 6–8
  products through 2024, 4 in 2025 and 3 in 2026 (fewer for the Aral Sea).
* **The balance plots use one ET product, FLDAS** (`PLOT_ET`), in every
  notebook, including the seasonality plots; the median is kept for the saved
  CSVs and the summaries, and tuning runs on every product. FLDAS has the lowest
  monthly residual RMSE on the dry control cell, the only domain whose balance
  should close. Each notebook prints the ranking (`et_product_skill`, on the
  months every product with ≥ 75 % coverage reports) for reference. Two cautions:
  FLDAS is forced with CHIRPS, the same P as the balance, so the test is not
  independent; and it has no river flooding, so it may underestimate wetland ET.
* **SSEBop v5 (MODIS) ends in May 2022** on Earth Engine. Its successor (v6,
  VIIRS, 2012 onward) is not spliced on: over the 124 shared months it differs by
  −14 % (dry control) to +27 % (NE block), with a different seasonal cycle.
  The Mingomba notebook adds v6 as a separate ninth product, outside the ET median.
* **Rainfall is tested only in the Mingomba notebook.** CHIRPS v2 is the P of every
  notebook. Mingomba §6 compares it with CHIRPS v3 and ERA5-Land, and §14 gives the
  annual closure error for every rainfall and ET pair. CHIRPS v2 is due to end after
  December 2026, so the notebooks will eventually need to move to v3.
  SSEBop's May 2022 value over the Aral Sea (110 mm) is masked in that notebook.
* **Lateral-flux terms** (`α × TWS head difference` between adjacent blocks)
  are fitted by bounded least squares on *monthly* residuals with an
  intercept; the reported improvement is relative to that bias-only null, and
  α should keep one sign across ET products to mean anything. In the dry control
  notebook α must also be positive (flow from higher to lower storage), checked
  through the `expected_sign` argument of `summarize_fits`. The one-sign test only
  applies to unbounded coefficients: for a sign-bounded one (e.g. `β ≤ 0`)
  `summarize_fits` instead reports how many products leave it at its bound,
  since a coefficient at the bound means the data wanted the forbidden sign. (Regressing
  cumulative residuals on cumulative head differences, as earlier versions
  did, mostly fitted each ET product's drift.)
* The month grid ends at the last complete calendar month.

## Known limitations

* The Mohembo record ends in February 2024, so delta-domain closure ends there.
* MOD16 is about half the other products over the delta even after masking
  (82 % coverage); it is a known low bias of the product over wetlands.
* Correlations between slowly varying monthly series (§13, AHDI vs the NW−NE
  TWS difference) are tested with an effective sample size from the lag-1
  autocorrelations (`src/serial_corr.py`); the naive p-value, which treats
  every month as independent, is printed for comparison only.
* The 3-block notebook's ensemble section (§14) fits 57 parameters in-sample
  and is sensitive to the month set; treat it as exploratory. The head-gradient
  regressions (§13) are scored by leave-one-out on autocorrelated months, which
  is optimistic.
* GRDC stations 1357530 (Boro Junction) and 1357535 (Pantoon Site) carry an
  identical daily record from 1969 to 2016.

## Output files (per domain folder)

`mass_balance.csv` (monthly table: P, ET, TWS, ΔS, Qin, residual, flags),
`et_monthly.csv` / `et_monthly_delta_poly.csv` (per-product ET), `chirps_monthly.csv`,
`grace_monthly.csv`, `mohembo_monthly.csv`, `et_products_km3.csv`,
`lateral_flux_1p.csv` / `lateral_flux_2p.csv` (not for Mingomba), `geometry_info.txt`, and the PNG
figures. Mingomba only: `ffr_edge_reaches.geojson` / `ffr_domain_rivers.geojson`
(Free-Flowing Rivers reaches as fetched), `river_crossings.csv` (every crossing,
marked in or out), `river_net_outflow.csv` (totals per river),
`precip_chirps_v3.csv` / `precip_era5_land.csv`, and `closure_by_precip_and_et.csv`.
