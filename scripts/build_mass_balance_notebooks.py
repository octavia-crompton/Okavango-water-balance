"""One-off generator for the mass-balance driver notebooks (kept for reference; the .ipynb files are the source of truth)."""
import sys
from pathlib import Path
import nbformat as nbf

OUT = Path("/Users/octaviacrompton/Projects/Okavango-water-balance/notebooks")
KERNEL = {"kernelspec": {"display_name": "Python (ee-map)", "language": "python", "name": "ee-map"},
          "language_info": {"name": "python", "version": "3.11.8"}}


def md(s):
    return nbf.v4.new_markdown_cell(s.strip("\n"))


def code(s):
    return nbf.v4.new_code_cell(s.strip("\n"))


def with_heading(cell, heading):
    """Copy of a markdown template with its heading (first line) replaced.

    The GRACE and mass-balance templates are unnumbered because each notebook
    numbers its sections differently; each builder gives them its own number.
    """
    body = cell.source.split("\n", 1)
    return md(heading + ("\n" + body[1] if len(body) > 1 else ""))


# ---------------------------------------------------------------------------
# Shared cell templates
# ---------------------------------------------------------------------------
def setup_cell(geom_tag, extra_paths="", extra_imports=""):
    return code(f'''
import sys
from pathlib import Path
sys.path.insert(0, str(Path("..").resolve()))

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
from IPython.display import display
{extra_imports}
from src.gee_utils import ee_init
from src.grace_blocks import (discover_blocks, describe, neighbour_block, block_area_m2,
                              blocks_union, gdf_union, block_tws, domain_tws, tws_difference,
                              ee_geometry, block_map,
                              DOMAIN_COLOUR, PROXY_COLOUR, SECONDARY_COLOUR, EXCLUDED_COLOUR, REF_COLOUR)
from src.et_products import compute_et_products, et_wide, summarize
from src.precip import compute_chirps
from src.discharge import load_mohembo_monthly
from src.balance import (assemble_balance, et_product_skill, monthly_climatology, with_et_product,
                         write_outputs)
from src.lateral_flux import per_model_fits, summarize_fits
from src import balance_plots as bp

# ── Paths ──
DELTA_SHP = Path("../data/regions/Delta_UCB_WGS84/Delta_UCB_WGS84.shp")
GRACE_NC  = Path("../data/grace_subsaharan_out/"
                 "GRCTellus.JPL.200204_202507.GLO.RL06.3M.MSCNv04CRI.nc")
{extra_paths}
assert DELTA_SHP.exists() and GRACE_NC.exists()

# ── Time window ──
START = "2002-04-01"                      # GRACE begins April 2002
END = pd.Timestamp.today().normalize().replace(day=1).strftime("%Y-%m-%d")   # last complete month

# ── Output ──
GEOM_TAG = "{geom_tag}"
FIG_DIR = Path("../figures/mass_balance") / GEOM_TAG     # figures and maps
DATA_DIR = FIG_DIR / "data"                               # CSVs (incl. cached Earth Engine products)
DATA_DIR.mkdir(parents=True, exist_ok=True)

# ── Earth Engine products: False = use the CSVs cached in DATA_DIR (computed if
#    missing); True = force a recompute (~20 min) ──
RUN_EE = False

# ── ET product in the balance plots: the same in every mass-balance notebook.
#    Chosen on the dry control cell, the only domain whose balance should close ──
PLOT_ET = "FLDAS_Evap"

print(f"Window : {{START}} → {{END}}")
print(f"Figures: {{FIG_DIR.resolve()}}")
print(f"Data   : {{DATA_DIR.resolve()}}")
''')


DELTA_CELL = code('''
gdf = gpd.read_file(DELTA_SHP).to_crs(epsg=4326)
delta_union = gdf_union(gdf)          # geopandas-version-safe union_all
centroid = delta_union.centroid
print(f"Delta bounds: {delta_union.bounds}")
''')

DISCOVER_CELL = code('''
blocks = discover_blocks(GRACE_NC, ref_geom=delta_union, pad_deg=8.0)
delta_blocks = [b for b in blocks if b["intersects_ref"]]
print(f"Total mascon blocks discovered: {len(blocks)}")
print("Blocks intersecting the delta polygon:")
for b in delta_blocks:
    print(f"  {describe(b)}  frac_delta={b['frac_ref']:.1%}")
''')

EE_GEOM_CELL = code('''
ee_init()
block_geom = ee_geometry(USE_BLOCKS)          # one polygon per block
block_union = blocks_union(USE_BLOCKS)        # shapely, for GLEAM
block_area_m2_ = sum(block_area_m2(b) for b in USE_BLOCKS)
ee_area = float(block_geom.area(maxError=1).getInfo())
print(f"Domain area: {block_area_m2_/1e6:,.0f} km² (geodesic)   EE: {ee_area/1e6:,.0f} km²")
''')

ET_CELL = code('''
df_et = compute_et_products(block_geom, block_area_m2_, START, END,
                            csv_path=DATA_DIR / "et_monthly.csv", run=RUN_EE,
                            gleam_geom=block_union)
display(summarize(df_et))
et_mm_wide = et_wide(df_et, "et_mm_mean")
bp.plot_et_products(et_mm_wide, f"Monthly ET over {DOMAIN_LABEL} (area-mean over valid pixels)",
                    save=FIG_DIR / "et_products.png")
plt.show()
''')

ET_DIAG_MD = md('''
### ET diagnostic — delta polygon vs GRACE domain

The same products over the **delta polygon**, for comparison with the mascon
domain.  Large differences mean the products respond to wetland conditions.
''')

ET_DIAG_CELL = code('''
delta_geom_ee = ee_geometry(delta_union)
delta_area_m2 = block_area_m2(delta_union)
df_et_delta = compute_et_products(delta_geom_ee, delta_area_m2, START, END,
                                  csv_path=DATA_DIR / "et_monthly_delta_poly.csv", run=RUN_EE,
                                  gleam_geom=delta_union)
bp.plot_et_two_domains(et_mm_wide, et_wide(df_et_delta, "et_mm_mean"), DOMAIN_LABEL, "Delta polygon",
                       f"ET: {DOMAIN_LABEL} vs delta polygon (mm/month)",
                       save=FIG_DIR / "et_delta_vs_grace_domain.png")
plt.show()
''')

CHIRPS_CELL = code('''
df_chirps = compute_chirps(block_geom, block_area_m2_, START, END,
                           csv_path=DATA_DIR / "chirps_monthly.csv", run=RUN_EE)
''')

GRACE_MD = md('''
## GRACE TWS over the domain

Block TWS comes from the **local JPL netCDF** (all pixels in a mascon share one
series), labelled by the midpoint of each solution's `time_bounds`.  The earlier
Earth Engine reduction labelled solutions by the day before their period and
put ~90 % of months one month early.
''')

GRACE_CELL = code('''
df_tws = domain_tws(GRACE_NC, USE_BLOCKS)
df_tws.to_csv(DATA_DIR / "grace_monthly.csv")
print(f"GRACE solutions: {len(df_tws)}  ({df_tws.index.min().date()} → {df_tws.index.max().date()})")
bp.plot_tws_series({DOMAIN_LABEL: df_tws["TWS_cm"]}, f"GRACE TWS anomaly — {DOMAIN_LABEL}")
plt.show()
''')

MOHEMBO_CELL = code('''
q_mohembo = load_mohembo_monthly(block_area_m2_)
fig, ax = plt.subplots(figsize=(13, 3.5))
ax.plot(q_mohembo["date"], q_mohembo["Qin_m3s"], lw=0.8)
ax.set_title("Mohembo monthly mean discharge (gap-filled ≤ 2 months)")
ax.set_ylabel("Q (m³/s)")
ax.grid(True, lw=0.2)
plt.tight_layout(); plt.show()
''')

OKAVANGO_ET_COVERAGE = "product coverage thins\nfrom 6–8 products through 2024 to 4 in 2025 and 3 in 2026."


def balance_md(heading="## Mass-balance assembly", et_coverage=OKAVANGO_ET_COVERAGE):
    return md(f'''
{heading}

All terms are placed on a continuous month-start grid.  ΔS uses a **centred
difference** `(S[t+1] − S[t−1]) / 2`, because a GRACE solution is the mean state
of its month while P, ET and Q are month totals.  A single missing GRACE month is
linearly interpolated before differencing (`fill_tws_gap_months=1`); longer
gaps, including the 11-month GRACE/GRACE-FO gap, are never bridged.  In the
ΔS panel, hollow markers show months whose ΔS depends on an interpolated
month.  ET is the median of the available products each month, used only where
at least 4 products contribute (`min_et_products=4`); {et_coverage}
''')


BALANCE_MD = balance_md()


def balance_cell(qin: bool, extra: str, eq: str):
    return code(f'''
bal = assemble_balance(df_et, df_chirps, df_tws, block_area_m2_,
                       qin={"q_mohembo" if qin else "None"},
                       extra={{{extra}}},
                       start=START, ds_scheme="centered",
                       fill_tws_gap_months=1,       # interpolate single missing GRACE months
                       min_et_products=4)         # ET median needs ≥ 4 products
df_balance = bal.df
print(bal.summary())
print("\\nResidual = {eq}")
df_balance.tail(6)
''')


PLOTS_CELL = code('''
bp.plot_balance_panels(bal_plot, f"{DOMAIN_LABEL} (ET = {PLOT_ET})",
                       save=FIG_DIR / "mass_balance_panels.png"); plt.show()
bp.plot_terms(bal_plot, f"Monthly mass-balance terms [{GEOM_TAG}, ET = {PLOT_ET}]",
              save=FIG_DIR / "mass_balance_terms.png"); plt.show()
bp.plot_cumulative(bal_plot, f"Cumulative mass balance [{GEOM_TAG}, ET = {PLOT_ET}]",
                   save=FIG_DIR / "cumulative_sums.png"); plt.show()
''')


def plots_md(heading):
    return md(f'''
{heading}

ET here is the single product `PLOT_ET` (FLDAS), the same in every mass-balance
notebook, instead of the ensemble median.  Closure months are those where it and
every other term exist, so the 4-product minimum does not apply.
''')


DRY_RANK_NOTE = '''This cell has no inflow, so the residual $P - ET - \\Delta S$ should be ≈ 0 and
its RMSE is a fair test of each product.  `PLOT_ET`, used for the balance plots in
every mass-balance notebook, was chosen from this table.  FLDAS is forced with CHIRPS
rainfall, the same $P$ as here, so its advantage is not fully independent.'''

DELTA_RANK_NOTE = '''**This is a reference, not a selection.**  The residual here also contains outflow
and lateral exchange, so it should not be zero.  `PLOT_ET` was chosen on the dry
control cell, where the balance should close.  FLDAS has no river flooding, so it may
underestimate ET from the flooded wetland.'''

ARAL_RANK_NOTE = '''**This is a reference, not a selection.**  The residual here also contains the
unmeasured river inflow, so it should be negative rather than zero.  `PLOT_ET` was
chosen on the dry control cell, where the balance should close.'''


def rank_md(note):
    return md(f'''
### ET products ranked by monthly residual

{note}

RMSE includes the bias and is taken over the **same months** for every product:
those reported by all products that cover at least 75 % of the months with the other
terms.  Products below that are listed last (`eligible = False`).  A positive bias
means ET is too low to balance the other terms.
''')


RANK_CELL = code('''
et_skill = et_product_skill(bal, min_coverage=0.75)
et_skill.to_csv(DATA_DIR / "et_product_skill.csv")
bal_plot = with_et_product(bal, PLOT_ET)
print(f"Lowest RMSE here: {et_skill.index[0]};  used in the balance plots: {PLOT_ET} "
      f"(rank {et_skill.index.get_loc(PLOT_ET) + 1} of {int(et_skill['eligible'].sum())} eligible)")
et_skill.round(3)
''')

PER_MODEL_CELL = code('''
bp.plot_per_model_cumulative(bal, DOMAIN_LABEL, fig_dir=FIG_DIR); plt.show()
bp.plot_monthly_divergence(bal, f"{DOMAIN_LABEL} — monthly residual by calendar month, per ET product",
                           save=FIG_DIR / "monthly_divergence_by_model.png"); plt.show()
''')

TUNING_MD = md('''
### Tunable lateral-flux terms

$$\\text{flux}_t + \\sum_k \\alpha_k\\,x_{k,t} + c \\approx \\Delta S_t$$

where $x_k$ are TWS head differences between adjacent mascon blocks (cm).  The
fit is on **monthly** residuals with an intercept $c$ that absorbs a constant
ET-product bias, and the reported improvement is relative to that bias-only
null.  (The earlier version regressed cumulative residuals on cumulative head
differences; since the head differences have a non-zero mean, that regressor
is nearly a straight line and α mostly fitted each product's drift.)  A real
lateral flux should give α of the **same sign for every ET product**.
''')


def tuning_cells(x1, x2, lab1, lab2, beta_le_0=True, x1_sign=None):
    """``x1_sign`` (+1/−1): sign α must have for flow from higher to lower storage."""
    expected = f',\n               expected_sign={{"{x1}": {x1_sign:+d}}}' if x1_sign else ""
    bounds = "bounds=([-np.inf, -np.inf], [np.inf, 0])" if beta_le_0 else "bounds=None"
    c1 = code(f'''
results_1p, plot_1p = per_model_fits(bal, ["{x1}"])
summarize_fits(results_1p, "1-parameter: α × ({lab1})"{expected})
bp.plot_tuned_cumulative(results_1p, plot_1p, f"Tuned balance: flux + α·({lab1}) vs ΔS",
                         save=FIG_DIR / "tuned_alpha_cumulative.png"); plt.show()
bp.plot_alpha_sensitivity(bal, results_1p, "{x1}", title=f"Monthly RMSE vs α ({lab1})",
                          save=FIG_DIR / "rmse_vs_alpha.png"); plt.show()
''')
    c2 = code(f'''
results_2p, plot_2p = per_model_fits(bal, ["{x1}", "{x2}"], {bounds})
summarize_fits(results_2p, "2-parameter: α × ({lab1}) + β × ({lab2}){', β ≤ 0' if beta_le_0 else ''}"{expected})
bp.plot_tuned_cumulative(results_2p, plot_2p, f"Tuned balance: flux + α·({lab1}) + β·({lab2}) vs ΔS",
                         save=FIG_DIR / "tuned_2param_cumulative.png"); plt.show()
bp.plot_rmse_heatmap(bal, results_2p, "{x1}", "{x2}", title=f"Monthly RMSE surface: α ({lab1}) vs β ({lab2})",
                     save=FIG_DIR / "rmse_2d_heatmap.png"); plt.show()
''')
    return [c1, c2]


def save_cell(qin: bool, lateral: bool = True):
    """``lateral=False`` for a notebook without the lateral-flux fits."""
    src = f'write_outputs(bal, DATA_DIR, GEOM_TAG, USE_BLOCKS, qin={"q_mohembo" if qin else "None"})\n'
    if lateral:
        src += '''results_1p.to_csv(DATA_DIR / "lateral_flux_1p.csv", index=False)
results_2p.to_csv(DATA_DIR / "lateral_flux_2p.csv", index=False)
'''
    return code(src)


def write(name, cells):
    nb = nbf.v4.new_notebook()
    nb["cells"] = cells
    nb["metadata"].update(KERNEL)
    p = OUT / name
    nbf.write(nb, p)
    print("wrote", p)


# ---------------------------------------------------------------------------
# 1 — NE block
# ---------------------------------------------------------------------------
def build_1block_ne():
    cells = [
        md('''
# Mass Balance — GRACE-aligned (NE mascon block)

Monthly water budget over the single JPL mascon block that holds most of the
Okavango Delta (NE quadrant, ~61 % of the delta polygon).

$$Q_{in} + P - ET - \\Delta S = Q_{out} + G \\;(\\text{residual})$$

All spatial reductions (ET, CHIRPS, GRACE) use the same block footprint.  The
pipeline lives in `src/` (`grace_blocks`, `et_products`, `precip`, `discharge`,
`balance`, `lateral_flux`, `balance_plots`); this notebook only chooses the
geometry and calls it.
'''),
        md("## 1 — Setup"), setup_cell("grace_1block_ne"), DELTA_CELL,
        md("## 2 — Discover GRACE mascon blocks"), DISCOVER_CELL,
        code('''
USE_BLOCKS = [b for b in delta_blocks if b["quadrant"] == "NE"]
NE_BLOCK = USE_BLOCKS[0]
DOMAIN_LABEL = "NE block"
NW_BLOCK = neighbour_block(NE_BLOCK, blocks, "W")     # delta-adjacent NW block
SE_BLOCK = neighbour_block(NE_BLOCK, blocks, "S")
print("Domain :", describe(NE_BLOCK))
print("West   :", describe(NW_BLOCK))
print("South  :", describe(SE_BLOCK))
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS, PROXY_COLOUR: [NW_BLOCK, SE_BLOCK]},
              legend={DOMAIN_COLOUR: "Domain: NE block", PROXY_COLOUR: "Lateral-flux proxies: NW and SE blocks"},
              ref_gdf=gdf, center=(centroid.y, centroid.x), ref_name="Delta polygon")
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md("## 4 — Monthly ET over the NE block"), ET_CELL, ET_DIAG_MD, ET_DIAG_CELL,
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        with_heading(GRACE_MD, "## 6 — GRACE TWS over the domain"), GRACE_CELL,
        md("### Adjacent-block TWS differences (lateral-flux proxies)"),
        code('''
df_nw_ne = tws_difference(GRACE_NC, NW_BLOCK, NE_BLOCK, "NW_NE_diff_cm")
df_ne_se = tws_difference(GRACE_NC, NE_BLOCK, SE_BLOCK, "NE_SE_diff_cm")
bp.plot_tws_pair(df_nw_ne, df_nw_ne.columns[0], df_nw_ne.columns[1], "NW_NE_diff_cm", "NW", "NE",
                 "GRACE TWS: NW and NE blocks"); plt.show()
bp.plot_tws_pair(df_ne_se, df_ne_se.columns[0], df_ne_se.columns[1], "NE_SE_diff_cm", "NE", "SE",
                 "GRACE TWS: NE and SE blocks"); plt.show()
'''),
        md("## 7 — Mohembo inflow"), MOHEMBO_CELL,
        with_heading(BALANCE_MD, "## 8 — Mass-balance assembly"),
        balance_cell(True, '"NW_NE_diff_cm": df_nw_ne["NW_NE_diff_cm"], "NE_SE_diff_cm": df_ne_se["NE_SE_diff_cm"]',
                     "Qin + P − ET − ΔS  (= Qout + G)"),
        md("## 9 — Per-ET-product diagnostics"), PER_MODEL_CELL, rank_md(DELTA_RANK_NOTE), RANK_CELL,
        plots_md("## 10 — Mass-balance plots"), PLOTS_CELL,
        with_heading(TUNING_MD, "## 11 — Tunable lateral-flux terms"),
        *tuning_cells("NW_NE_diff_cm", "NE_SE_diff_cm", "S_NW − S_NE", "S_NE − S_SE"),
        md("## 12 — Save outputs"), save_cell(True),
    ]
    write("mass_balance_grace_1block_ne.ipynb", cells)


# ---------------------------------------------------------------------------
# 2 — two east blocks
# ---------------------------------------------------------------------------
def build_2east():
    cells = [
        md('''
# Mass Balance — GRACE-aligned (2 east mascon blocks)

Monthly water budget over the **NE + SE** mascon blocks (~94 % of the delta
polygon).  The NW and SW blocks (1.6 % and 4.7 % of the delta) are excluded
from the domain but used as lateral-flux proxies.

$$Q_{in} + P - ET - \\Delta S = Q_{out} + G \\;(\\text{residual})$$

Pipeline: `src/` modules; see the NE-block notebook for the same structure.
'''),
        md("## 1 — Setup"), setup_cell("grace_2block_east"), DELTA_CELL,
        md("## 2 — Discover GRACE mascon blocks"), DISCOVER_CELL,
        code('''
USE_BLOCKS = [b for b in delta_blocks if b["quadrant"].endswith("E")]
NE_BLOCK = [b for b in USE_BLOCKS if b["quadrant"] == "NE"][0]
SE_BLOCK = [b for b in USE_BLOCKS if b["quadrant"] == "SE"][0]
DOMAIN_LABEL = "NE+SE blocks"
NW_BLOCK = neighbour_block(NE_BLOCK, blocks, "W")
SW_BLOCK = neighbour_block(SE_BLOCK, blocks, "W")
for lab, b in [("NE", NE_BLOCK), ("SE", SE_BLOCK), ("NW", NW_BLOCK), ("SW", SW_BLOCK)]:
    print(f"{lab}: {describe(b)}")
aligned = abs(NE_BLOCK["lon0"] - SE_BLOCK["lon0"]) < 1e-6 and abs(NE_BLOCK["lon1"] - SE_BLOCK["lon1"]) < 1e-6
print("NE and SE share the same longitude extent:", aligned)
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS, PROXY_COLOUR: [NW_BLOCK, SW_BLOCK]},
              legend={DOMAIN_COLOUR: "Domain: NE + SE blocks", PROXY_COLOUR: "Lateral-flux proxies: NW and SW blocks"},
              ref_gdf=gdf, center=(centroid.y, centroid.x), ref_name="Delta polygon")
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md("## 4 — Monthly ET over the 2-block domain"), ET_CELL, ET_DIAG_MD, ET_DIAG_CELL,
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        with_heading(GRACE_MD, "## 6 — GRACE TWS over the domain"), GRACE_CELL,
        md("### Adjacent-block TWS differences (lateral-flux proxies)"),
        code('''
df_nw_ne = tws_difference(GRACE_NC, NW_BLOCK, NE_BLOCK, "NW_NE_diff_cm")
df_sw_se = tws_difference(GRACE_NC, SW_BLOCK, SE_BLOCK, "SW_SE_diff_cm")
bp.plot_tws_pair(df_nw_ne, df_nw_ne.columns[0], df_nw_ne.columns[1], "NW_NE_diff_cm", "NW", "NE",
                 "GRACE TWS: NW and NE blocks"); plt.show()
bp.plot_tws_pair(df_sw_se, df_sw_se.columns[0], df_sw_se.columns[1], "SW_SE_diff_cm", "SW", "SE",
                 "GRACE TWS: SW and SE blocks"); plt.show()
'''),
        md("## 7 — Mohembo inflow"), MOHEMBO_CELL,
        with_heading(BALANCE_MD, "## 8 — Mass-balance assembly"),
        balance_cell(True, '"NW_NE_diff_cm": df_nw_ne["NW_NE_diff_cm"], "SW_SE_diff_cm": df_sw_se["SW_SE_diff_cm"]',
                     "Qin + P − ET − ΔS  (= Qout + G)"),
        md("## 9 — Per-ET-product diagnostics"), PER_MODEL_CELL, rank_md(DELTA_RANK_NOTE), RANK_CELL,
        plots_md("## 10 — Mass-balance plots"), PLOTS_CELL,
        with_heading(TUNING_MD, "## 11 — Tunable lateral-flux terms"),
        *tuning_cells("NW_NE_diff_cm", "SW_SE_diff_cm", "S_NW − S_NE", "S_SW − S_SE", beta_le_0=False),
        md("## 12 — Save outputs"), save_cell(True),
    ]
    write("mass_balance_grace_2east.ipynb", cells)


# ---------------------------------------------------------------------------
# 3 — dry control (merges the former dry_pixel notebook: same block)
# ---------------------------------------------------------------------------
DRY_LATERAL_MD = md('''
## 10 — Test for lateral flow

The dry cell has no river inflow, so subsurface flow across its edges is one
possible reason for $P - ET - \\Delta S \\neq 0$.  That flow is not measured.  By
Darcy's law it scales with the head difference across an edge, so this section
tests whether TWS differences with two neighbouring blocks explain the residual:

* **North: SE delta block** ($S_N$), the nearby water source.  Does water move
  south into the dry cell?
* **South: the next block** ($S_S$).  Does water leave the dry cell southward?

These neighbours are not part of the budget in sections 2–9.  The test is weak:

* It assumes north–south flow and ignores the east and west edges.
* TWS anomaly is not head.  It includes soil moisture and surface water, and is
  relative to each block's own mean, so only *changes* in flow can be detected.
* Neighbouring mascons share climate and GRACE leakage, so they can correlate
  without any flow between them.
''')

DRY_LATERAL_MAP_CELL = code('''
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS, PROXY_COLOUR: [SE_BLOCK, SOUTH_BLOCK]},
              legend={DOMAIN_COLOUR: "Domain: dry control cell",
                      PROXY_COLOUR: "Neighbours used to test for lateral flow"},
              ref_gdf=gdf, ref_name="Delta polygon")
m.save(str(FIG_DIR / "lateral_flow_test_map.html"))
display(m)
''')

DRY_FIT_MD = md('''
### Fit

$$P - ET + \\alpha\\,(S_N - S_{DC}) + \\beta\\,(S_{DC} - S_S) + c \\approx \\Delta S$$

The fit is on **monthly** values, one ET product at a time.  The intercept $c$
absorbs a constant ET bias, and the improvement is relative to that bias-only null.

Water moving from higher to lower storage requires **α > 0** (inflow from the
north) and **β < 0** (outflow to the south).  A real lateral flux should therefore
give α > 0 for **every** ET product and clearly lower the RMSE; a consistent but
negative α is not evidence of flow.  β is constrained to ≤ 0, so its sign is not
evidence either.
''')


def build_dry_control():
    cells = [
        md('''
# Mass Balance — Dry Control Cell (south of the SE delta block)

Water budget for the single mascon block immediately **south of the SE delta
block**, deep in the Kalahari.  It is the null / control case: with no river
inflow and (ideally) no lateral exchange,

$$P - ET \\approx \\Delta S ,$$

so the residual $P - ET - \\Delta S$ should be ~0 with no seasonal signature.
(This notebook supersedes `mass_balance_grace_dry_pixel.ipynb`, which analysed
the identical block.)  Pipeline: `src/` modules.
'''),
        md("## 1 — Setup"),
        setup_cell("grace_dry_control"),
        DELTA_CELL,
        md("## 2 — Discover GRACE mascon blocks & select the dry control cell"), DISCOVER_CELL,
        code('''
SE_BLOCK = [b for b in delta_blocks if b["quadrant"] == "SE"][0]
NE_BLOCK = [b for b in delta_blocks if b["quadrant"] == "NE"][0]
DRY_BLOCK = neighbour_block(SE_BLOCK, blocks, "S")
SOUTH_BLOCK = neighbour_block(DRY_BLOCK, blocks, "S")
USE_BLOCKS = [DRY_BLOCK]
DOMAIN_LABEL = "Dry control cell"
print("SE (delta)  :", describe(SE_BLOCK))
print("Dry control :", describe(DRY_BLOCK), f" intersects delta: {DRY_BLOCK['intersects_ref']}")
print("South       :", describe(SOUTH_BLOCK) if SOUTH_BLOCK else None)
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS}, legend={DOMAIN_COLOUR: "Domain: dry control cell"},
              center=(DRY_BLOCK["clat"], DRY_BLOCK["clon"]), zoom_start=6, fit=False)
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md("## 4 — Monthly ET over the dry control block"), ET_CELL, ET_DIAG_MD, ET_DIAG_CELL,
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        with_heading(GRACE_MD, "## 6 — GRACE TWS over the domain"), GRACE_CELL,
        md("### TWS differences with the neighbouring blocks\n\nUsed only in the lateral-flow test (section 10)."),
        code('''
df_n_dc = tws_difference(GRACE_NC, SE_BLOCK, DRY_BLOCK, "N_DC_diff_cm")
df_dc_s = tws_difference(GRACE_NC, DRY_BLOCK, SOUTH_BLOCK, "DC_S_diff_cm")
bp.plot_tws_pair(df_n_dc, df_n_dc.columns[0], df_n_dc.columns[1], "N_DC_diff_cm", "North (SE delta)", "Dry control",
                 "GRACE TWS: SE delta block and dry control cell"); plt.show()
bp.plot_tws_pair(df_dc_s, df_dc_s.columns[0], df_dc_s.columns[1], "DC_S_diff_cm", "Dry control", "South",
                 "GRACE TWS: dry control cell and south block"); plt.show()
'''),
        with_heading(BALANCE_MD, "## 7 — Mass-balance assembly"),
        balance_cell(False, '"N_DC_diff_cm": df_n_dc["N_DC_diff_cm"], "DC_S_diff_cm": df_dc_s["DC_S_diff_cm"]',
                     "P − ET − ΔS  (should be ≈ 0 for a closed cell)"),
        md("## 8 — Per-ET-product diagnostics"), PER_MODEL_CELL, rank_md(DRY_RANK_NOTE), RANK_CELL,
        plots_md("## 9 — Mass-balance plots"), PLOTS_CELL,
        DRY_LATERAL_MD, DRY_LATERAL_MAP_CELL, DRY_FIT_MD,
        *tuning_cells("N_DC_diff_cm", "DC_S_diff_cm", "S_N − S_DC", "S_DC − S_S", x1_sign=+1),
        md("## 11 — Save outputs"), save_cell(False),
        md("## 12 — Compare with the delta blocks (TWS)"),
        code('''
tws_cmp = {"NE (delta core)": block_tws(GRACE_NC, NE_BLOCK),
           "SE (downstream delta)": block_tws(GRACE_NC, SE_BLOCK),
           "Dry control": block_tws(GRACE_NC, DRY_BLOCK)}
bp.plot_tws_series(tws_cmp, "GRACE TWS: delta blocks vs dry control cell", save=FIG_DIR / "tws_vs_delta_blocks.png")
plt.show()
for k, s in tws_cmp.items():
    print(f"{k:24s} std = {s.std():.2f} cm")
print(f"Dry control has {tws_cmp['Dry control'].std() / tws_cmp['NE (delta core)'].std():.0%} of the NE block's TWS variability")
'''),
        md("## 13 — Seasonality"),
        code('''
clim = monthly_climatology(bal_plot.closure(), {"P_mm": "P", "ET_mm": "ET", "dS_mm": "ΔS", "resid_mm": "resid"})
bp.plot_climatology(clim, ["P", "ET", "ΔS", "resid"], ["steelblue", "#e6550d", "0.3", "grey"],
                    f"Dry control cell — monthly climatology (closure months, ET = {PLOT_ET})", save=FIG_DIR / "climatology.png")
plt.show()
print(clim[[c for c in clim.columns if c.endswith("_mean")]].round(1).to_string())
'''),
        md("## 14 — Summary"),
        code('''
d = bal.closure()
print("═" * 60); print("DRY CONTROL CELL SUMMARY"); print("═" * 60)
print(f"Block: {describe(DRY_BLOCK)}   area {block_area_m2_/1e6:,.0f} km²")
print(f"Closure months: {len(d)} of {len(bal.df)}")
print("Mean annual fluxes (closure months, median ET):")
for c, lab in [("P_mm", "P"), ("ET_mm", "ET"), ("dS_mm", "ΔS"), ("resid_mm", "P − ET − ΔS")]:
    print(f"  {lab:12s} {d[c].mean() * 12:+7.0f} mm/yr")
print(f"P/ET = {d['P_mm'].mean() / d['ET_mm'].mean():.2f}  (≈ 1 expected for a closed dry cell)")
'''),
    ]
    write("mass_balance_grace_dry_control.ipynb", cells)


# ---------------------------------------------------------------------------
# 4 — Aral Sea
# ---------------------------------------------------------------------------
def build_aral():
    cells = [
        md('''
# Mass Balance — Aral Sea (GRACE mascon)

Sanity check of the method on a region with a large, well-known storage
trend.  The Aral basin is **endorheic**: no surface water leaves the domain, but
what irrigation leaves of the Amu Darya and Syr Darya flows in.  With
$Q_{in}$ the river and groundwater inflow to the domain and $Q_{out} \\approx 0$,

$$P - ET - \\Delta S = Q_{out} - Q_{in} \\approx -Q_{in} ,$$

so the residual should be **negative**, and its size is the water reaching the
domain from outside.  No discharge data are used here (`qin=None`), so only the
residual's sign and order of magnitude can be checked, not its value.

Only blocks that overlap the historical lake bounding box by at least
`MIN_OVERLAP` are used, so the domain is not dominated by desert far from the
lake.  Pipeline: `src/` modules (WaPOR is Africa-only and is skipped).
'''),
        md("## 1 — Setup"),
        code('''
import sys
from pathlib import Path
sys.path.insert(0, str(Path("..").resolve()))

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display
from shapely.geometry import box as shapely_box

from src.gee_utils import ee_init
from src.grace_blocks import (discover_blocks, describe, neighbour_block, block_area_m2, blocks_union,
                              block_tws, domain_tws, ee_geometry, block_map,
                              DOMAIN_COLOUR, PROXY_COLOUR, SECONDARY_COLOUR, EXCLUDED_COLOUR, REF_COLOUR)
from src.et_products import compute_et_products, et_wide, summarize
from src.precip import compute_chirps
from src.balance import (assemble_balance, et_product_skill, monthly_climatology, with_et_product,
                         write_outputs)
from src import balance_plots as bp

plt.rcParams.update({"font.size": 14})   # base text size; titles, legends and ticks in bp scale with it

GRACE_NC = Path("../data/grace_subsaharan_out/GRCTellus.JPL.200204_202507.GLO.RL06.3M.MSCNv04CRI.nc")
assert GRACE_NC.exists()

# Historical (pre-1960) Aral Sea extent
ARAL_LAT_MIN, ARAL_LAT_MAX = 43.0, 46.8
ARAL_LON_MIN, ARAL_LON_MAX = 58.2, 61.5
aral_poly = shapely_box(ARAL_LON_MIN, ARAL_LAT_MIN, ARAL_LON_MAX, ARAL_LAT_MAX)
MIN_OVERLAP = 0.10          # keep blocks covering ≥ 10 % of the bbox

START = "2002-04-01"
END = pd.Timestamp.today().normalize().replace(day=1).strftime("%Y-%m-%d")   # last complete month
GEOM_TAG = "grace_aral_sea"
FIG_DIR = Path("../figures/mass_balance") / GEOM_TAG     # figures and maps
DATA_DIR = FIG_DIR / "data"                               # CSVs (incl. cached Earth Engine products)
DATA_DIR.mkdir(parents=True, exist_ok=True)
# ── Earth Engine products: False = use the CSVs cached in DATA_DIR (computed if
#    missing); True = force a recompute (~20 min) ──
RUN_EE = False

# ── ET product in the balance plots: the same in every mass-balance notebook.
#    Chosen on the dry control cell, the only domain whose balance should close ──
PLOT_ET = "FLDAS_Evap"
DOMAIN_LABEL = "Aral Sea blocks"
print(f"Window : {START} → {END}")


def tws_trend(s: pd.Series) -> float:
    """Least-squares linear trend of a monthly TWS series (cm/yr)."""
    s = s.dropna()
    x_yr = (s.index - s.index[0]).days / 365.25
    return float(np.polyfit(x_yr, s.values, 1)[0])
'''),
        md("## 2 — Discover GRACE mascon blocks covering the Aral Sea"),
        code('''
blocks = discover_blocks(GRACE_NC, ref_geom=aral_poly, pad_deg=6.0)
print(f"Discovered {len(blocks)} blocks; those intersecting the Aral bbox:")
for b in [b for b in blocks if b["intersects_ref"]]:
    print(f"  {describe(b)}  frac_bbox={b['frac_ref']:.1%}")
USE_BLOCKS = [b for b in blocks if b["frac_ref"] >= MIN_OVERLAP]
print(f"\\nSelected (≥ {MIN_OVERLAP:.0%} overlap): {[b['block_id'] for b in USE_BLOCKS]}  "
      f"covering {sum(b['frac_ref'] for b in USE_BLOCKS):.0%} of the bbox")
import folium
ARAL_CENTER = ((ARAL_LAT_MIN + ARAL_LAT_MAX) / 2, (ARAL_LON_MIN + ARAL_LON_MAX) / 2)
# Label every full-size block with its ID (thin rows/columns at the window edge are left unlabelled)
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS}, center=ARAL_CENTER, zoom_start=5, fit=False,   # overview of all blocks
              legend={DOMAIN_COLOUR: f"Domain: blocks covering ≥ {MIN_OVERLAP:.0%} of the bbox",
                      REF_COLOUR: "Aral Sea bbox (historical)"},
              labels={b["block_id"]: b["block_id"] for b in blocks if b["n_pixels"] >= 20})
folium.Rectangle(bounds=[[ARAL_LAT_MIN, ARAL_LON_MIN], [ARAL_LAT_MAX, ARAL_LON_MAX]], color=REF_COLOUR, weight=3,
                 fill=False, tooltip="Aral Sea bbox (historical)").add_to(m)
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md('''
## 4 — Monthly ET

`coverage` in the table below is the fraction of the domain's pixels with
valid data, averaged over months.  Each product's area mean over its valid
pixels is applied to the whole domain area, so MOD16, valid on about half the
domain (water and barren pixels are masked), extrapolates from the vegetated
half to the lake and open desert.
'''),
        code('''
df_et = compute_et_products(block_geom, block_area_m2_, START, END,
                            csv_path=DATA_DIR / "et_monthly.csv", run=RUN_EE,
                            gleam_geom=block_union, africa=False)
# SSEBop's last image (May 2022) averages 110 mm here against ~14 mm in other Mays: a bad image,
# so it is masked.  The cached CSV keeps the raw value.
bad = (df_et["dataset"] == "USGS_SSEBop") & (df_et["date"] == "2022-05-01")
df_et.loc[bad, ["et_mm_mean", "et_km3_total"]] = np.nan
print(f"Masked {bad.sum()} SSEBop month (2022-05)")
display(summarize(df_et))
et_mm_wide = et_wide(df_et, "et_mm_mean")
bp.plot_et_products(et_mm_wide, f"Monthly ET over {DOMAIN_LABEL} (area-mean over valid pixels)",
                    save=FIG_DIR / "et_products.png"); plt.show()
'''),
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        md(GRACE_MD["source"].replace("## GRACE", "## 6 — GRACE", 1)), GRACE_CELL,
        code('''
slope = tws_trend(df_tws["TWS_cm"])
print(f"Linear TWS trend (all {df_tws['TWS_cm'].notna().sum()} solutions): "
      f"{slope:+.2f} cm/yr  ({slope / 100 * block_area_m2_ / 1e9:+.2f} km³/yr)")
'''),
        md('''
## 7 — Does the Aral signal stand out from its neighbours?

Mascons are ~3° and regularised, so signal leaks between neighbouring blocks,
and the region has other large storage changes: the north-east Caspian shore
to the west and irrigated land along the Amu Darya to the south.  If the
domain's TWS trend is mostly shared with the surrounding blocks, it cannot be
attributed to the Aral Sea alone.

The ring is every block adjacent (N, E, S or W) to a domain block.  The ring
mean is an **equal-weight** average of the ring blocks, because blocks at the
edge of the discovery window are truncated, which would distort area weights.

**B014 (west) is left out of the ring mean.**  It contains part of the
north-east Caspian shore and loses about 45 cm over the record: its trend
(−2.2 cm/yr) is about three times that of the north and east neighbours
(about −0.65 cm/yr), and the south neighbours barely change.  That loss belongs to the Caspian, not to
the regional background, and including it would pull the ring mean down and
shrink the Aral excess.  B014 stays in the table, the map and the first plot,
and the all-six mean is printed for comparison.
'''),
        code('''
USE_IDS = {b["block_id"] for b in USE_BLOCKS}
RING = {}                                    # block_id → (direction, block)
for b in USE_BLOCKS:
    for direction in "NESW":
        nb = neighbour_block(b, blocks, direction)
        if nb is not None and nb["block_id"] not in USE_IDS:
            RING.setdefault(nb["block_id"], (direction, nb))

# Ring blocks left out of the ring mean, with the reason
RING_EXCLUDE = {"B014": "north-east Caspian shore; its storage loss is the Caspian's, not the regional background"}
# Block IDs depend on the discovery window, so check that B014 is still the west neighbour on the Caspian side
assert RING["B014"][0] == "W" and RING["B014"][1]["lon0"] < 53, "B014 is no longer the Caspian-side west block"

tws_dom = df_tws["TWS_cm"]
ring_tws = {bid: block_tws(GRACE_NC, nb) for bid, (_, nb) in RING.items()}
ring_label = {bid: f"{bid} ({direction})" + (" — excluded" if bid in RING_EXCLUDE else "")
              for bid, (direction, _) in RING.items()}
kept = [bid for bid in RING if bid not in RING_EXCLUDE]
ring_mean = pd.concat({bid: ring_tws[bid] for bid in kept}, axis=1).mean(axis=1)
ring_mean_all = pd.concat(ring_tws, axis=1).mean(axis=1)
excess = (tws_dom - ring_mean).rename("Domain − ring mean")
excl_txt = ", ".join(RING_EXCLUDE)
ring_mean_label = f"Ring mean ({len(kept)} blocks, excl. {excl_txt})"

rows = [{"block": DOMAIN_LABEL, "trend_cm_yr": tws_trend(tws_dom), "std_cm": tws_dom.std(),
         "corr_with_domain": 1.0, "in_ring_mean": False}]
for bid, s in ring_tws.items():
    rows.append({"block": ring_label[bid], "trend_cm_yr": tws_trend(s), "std_cm": s.std(),
                 "corr_with_domain": s.corr(tws_dom), "in_ring_mean": bid not in RING_EXCLUDE})
for lab, s in [(ring_mean_label, ring_mean), (f"Ring mean (all {len(RING)} blocks)", ring_mean_all)]:
    rows.append({"block": lab, "trend_cm_yr": tws_trend(s), "std_cm": s.std(),
                 "corr_with_domain": s.corr(tws_dom), "in_ring_mean": False})
tws_table = pd.DataFrame(rows).set_index("block")
display(tws_table.round(2))
for bid, (direction, nb) in RING.items():
    print(f"  {direction}: {describe(nb)}")
for bid, why in RING_EXCLUDE.items():
    print(f"Excluded from the ring mean: {bid} ({why})")

# Map: domain (green), ring blocks in the mean (orange), excluded ring blocks (red);
# each labelled with its direction and TWS trend
# short labels (the legend says which ring blocks are excluded) so neighbouring labels do not overlap
ring_labels = {bid: f"{bid} ({RING[bid][0]})<br>{tws_trend(ring_tws[bid]):+.2f} cm/yr" for bid in RING}
ring_labels.update({b["block_id"]: f"{b['block_id']}<br>{tws_trend(block_tws(GRACE_NC, b)):+.2f} cm/yr"
                    for b in USE_BLOCKS})
m_ring = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS,
                            PROXY_COLOUR: [RING[bid][1] for bid in kept],
                            EXCLUDED_COLOUR: [RING[bid][1] for bid in RING_EXCLUDE]},
                   legend={DOMAIN_COLOUR: "Domain", PROXY_COLOUR: "Ring blocks in the ring mean",
                           EXCLUDED_COLOUR: f"Ring blocks excluded from the mean ({excl_txt})",
                           REF_COLOUR: "Aral Sea bbox (historical)"},
                   center=ARAL_CENTER, labels=ring_labels)
folium.Rectangle(bounds=[[ARAL_LAT_MIN, ARAL_LON_MIN], [ARAL_LAT_MAX, ARAL_LON_MAX]], color=REF_COLOUR, weight=3,
                 fill=False, tooltip="Aral Sea bbox (historical)").add_to(m_ring)
m_ring.save(str(FIG_DIR / "ring_map.html"))
display(m_ring)

bp.plot_tws_series({DOMAIN_LABEL: tws_dom, **{ring_label[bid]: s for bid, s in ring_tws.items()}},
                   f"GRACE TWS: {DOMAIN_LABEL} and neighbouring blocks",
                   save=FIG_DIR / "tws_domain_vs_neighbours.png"); plt.show()
bp.plot_tws_series({DOMAIN_LABEL: tws_dom, ring_mean_label: ring_mean, excess.name: excess},
                   f"GRACE TWS: {DOMAIN_LABEL} vs ring mean", save=FIG_DIR / "tws_domain_minus_ring.png"); plt.show()
ring_trend, excess_trend = tws_trend(ring_mean), tws_trend(excess)
excess_all = tws_trend(tws_dom - ring_mean_all)
print(f"Domain trend {tws_trend(tws_dom):+.2f} cm/yr = ring mean {ring_trend:+.2f} + excess {excess_trend:+.2f} cm/yr"
      f"   (excl. {excl_txt})")
print(f"Excess over the ring: {excess_trend / 100 * block_area_m2_ / 1e9:+.2f} km³/yr over the domain")
print(f"For comparison, with all {len(RING)} ring blocks: ring mean {tws_trend(ring_mean_all):+.2f}, "
      f"excess {excess_all:+.2f} cm/yr ({excess_all / 100 * block_area_m2_ / 1e9:+.2f} km³/yr)")
'''),
        balance_md(
            "## 8 — Mass-balance assembly",
            "without WaPOR this domain has\nat most 7 products: 6–7 through 2024, 3 in 2025 and 2 in 2026, so no month after\n"
            "December 2024 closes, even though GRACE runs to July 2025."),
        balance_cell(False, "", "P − ET − ΔS  (≈ −Q_in; negative ⇒ storage falls slower than P − ET explains, i.e. water flows in)"),
        md('''
## 9 — Per-ET-product diagnostics

The products disagree by more than a factor of two over this domain, so the
median ET hides most of the uncertainty in the residual.  The table gives each
product's balance over the months where it, P and ΔS are all available.  The
expected residual is negative (river inflow); a positive residual means the
product's ET is too low to account for the storage loss.
'''),
        PER_MODEL_CELL,
        code('''
km3_to_mm = 1e12 / bal.area_m2
d_all = bal.df
rows = []
for prod in bal.et_km3_wide.columns:
    et = bal.et_km3_wide[prod]
    ok = d_all["P_km3"].notna() & d_all["dS_km3"].notna() & et.notna()
    if ok.sum() < 12:
        continue
    P, E, S = d_all.loc[ok, "P_km3"], et[ok], d_all.loc[ok, "dS_km3"]
    rows.append({"product": prod, "months": int(ok.sum()),
                 "P_mm_yr": P.mean() * 12 * km3_to_mm,
                 "ET_mm_yr": E.mean() * 12 * km3_to_mm,
                 "ET_over_P": E.mean() / P.mean(),
                 "resid_mm_yr": (P - E - S).mean() * 12 * km3_to_mm,
                 "resid_km3_yr": (P - E - S).mean() * 12})
per_product = pd.DataFrame(rows).set_index("product").sort_values("ET_mm_yr")
display(per_product.round(2))
n_neg = int((per_product["resid_km3_yr"] < 0).sum())
print(f"{n_neg} of {len(per_product)} products give the expected negative residual (net inflow)")
'''),
        rank_md(ARAL_RANK_NOTE), RANK_CELL,
        plots_md("## 10 — Mass-balance plots"), PLOTS_CELL,
        md("## 11 — Seasonality"),
        code('''
clim = monthly_climatology(bal_plot.closure(), {"P_mm": "P", "ET_mm": "ET", "dS_mm": "ΔS", "resid_mm": "resid"})
bp.plot_climatology(clim, ["P", "ET", "ΔS", "resid"], ["steelblue", "#e6550d", "0.3", "grey"],
                    f"Aral Sea blocks — monthly climatology (closure months, ET = {PLOT_ET})", save=FIG_DIR / "climatology.png"); plt.show()
print(clim[[c for c in clim.columns if c.endswith("_mean")]].round(1).to_string())
'''),
        md('''
## 12 — Summary

The check passes if the residual is negative (water flows into the endorheic
domain) and the storage loss stands out from the neighbouring blocks.  The
closure-month ΔS and the full-record TWS trend are different samples: closure
months exclude the GRACE/GRACE-FO gap and every month after 2024, so the two
need not agree.
'''),
        code('''
d = bal.closure()
ann = lambda c: d[c].mean() * 12
print("═" * 66); print("ARAL SEA — GRACE MASCON WATER BALANCE SUMMARY"); print("═" * 66)
print(f"Domain: {', '.join(describe(b) for b in USE_BLOCKS)}")
print(f"        {block_area_m2_ / 1e6:,.0f} km², {sum(b['frac_ref'] for b in USE_BLOCKS):.0%} of the historical lake bbox")
print(f"Closure months: {len(d)} of {len(bal.df)}  ({d.index.min():%Y-%m} → {d.index.max():%Y-%m})")
print()
print("Mean annual fluxes over closure months (median ET):")
for c_mm, c_km3, lab in [("P_mm", "P_km3", "P"), ("ET_mm", "ET_km3", "ET"),
                         ("dS_mm", "dS_km3", "ΔS"), ("resid_mm", "resid_km3", "P − ET − ΔS")]:
    print(f"  {lab:12s} {ann(c_mm):+7.0f} mm/yr   {ann(c_km3):+7.2f} km³/yr")
print(f"  ET / P = {d['ET_mm'].mean() / d['P_mm'].mean():.2f}")
print()
print("Storage:")
print(f"  Full-record TWS trend:        {slope:+.2f} cm/yr  ({slope / 100 * block_area_m2_ / 1e9:+.2f} km³/yr)")
print(f"  Closure-month mean ΔS:        {ann('dS_mm') / 10:+.2f} cm/yr  ({ann('dS_km3'):+.2f} km³/yr)")
print(f"  Ring-mean trend (excl. {excl_txt}):  {ring_trend:+.2f} cm/yr")
print(f"  Excess over the ring:         {excess_trend:+.2f} cm/yr  ({excess_trend / 100 * block_area_m2_ / 1e9:+.2f} km³/yr)")
print()
resid_ok = ann("resid_km3") < 0
print("Checks:")
print(f"  Residual negative (net inflow)?      {'yes' if resid_ok else 'NO'}  "
      f"(median ET: {ann('resid_km3'):+.2f} km³/yr; per product "
      f"{per_product['resid_km3_yr'].min():+.2f} to {per_product['resid_km3_yr'].max():+.2f}; "
      f"{n_neg}/{len(per_product)} negative)")
print(f"  Storage loss beyond the ring?        {'yes' if excess_trend < 0 else 'NO'}  "
      f"({excess_trend:+.2f} of {tws_trend(tws_dom):+.2f} cm/yr)")
if not resid_ok:
    print("\\nThe median-ET residual has the wrong sign for an endorheic domain with river inflow:")
    print("P − ET exceeds the observed storage change, so median ET is too low to explain the storage")
    print("loss (for example, lake and irrigation evaporation that the products miss).")
'''),
        md("## 13 — Save outputs"),
        code('''
write_outputs(bal, DATA_DIR, GEOM_TAG, USE_BLOCKS)
per_product.to_csv(DATA_DIR / "per_product_balance.csv")
tws_table.to_csv(DATA_DIR / "tws_domain_vs_neighbours.csv")
'''),
    ]
    write("mass_balance_grace_aral_sea.ipynb", cells)


# ---------------------------------------------------------------------------
# 5 — Mingomba (Zambian Copperbelt)
# ---------------------------------------------------------------------------
MINGOMBA_GRACE_MD = md('''
## 7 — GRACE TWS over the domain

Storage comes from the **local JPL netCDF**; all pixels in a mascon share one series.
Each solution is dated by the midpoint of its `time_bounds`.
''')

MINGOMBA_ASSEMBLY_MD = md('''
## 8 — Mass-balance assembly

All terms are placed on a continuous month-start grid.

* **ΔS:** centred difference `(S[t+1] − S[t−1]) / 2`, because a GRACE solution is the
  mean state of its month while P, ET and Q are month totals.
* **GRACE gaps:** a single missing month is interpolated (`fill_tws_gap_months=1`).
  Longer gaps, including the 11 months between the two missions, are left empty.  Hollow
  markers in the ΔS panel show months that depend on an interpolated month.
* **ET:** the median of the available products, used only where at least 4 contribute
  (`min_et_products=4`).  Coverage thins from 6–8 products through 2024 to 4 in 2025 and
  2–3 in 2026.
* **Rivers:** not in this residual (`qin=None`), because the rivers of §4 have one
  long-term mean flow, not a monthly record.  §9 and §12 add an **estimated** monthly
  outflow; §10 and §13 use the long-term mean.
''')

MINGOMBA_RANK_MD = md('''
### ET products ranked by monthly residual

**A reference, not a selection**

* A low RMSE can mean that errors in ET and $Q_{net}$ cancel.
* `PLOT_ET` (FLDAS) was chosen on the dry control cell, which has no rivers.  FLDAS has
  no river flooding, so it may underestimate ET from Lake Bangweulu and its swamps.

**First table**

* RMSE includes the bias.  A positive bias means ET is too low to balance the other terms.
* Every product is scored on the **same months**: those reported by all products that
  cover at least 75 % of the months with the other terms.
* Products below 75 % are listed last (`eligible = False`).

**Second table:** RMSE with no rivers, with a constant $Q_{net}$, and with the Kafue
seasonality.

* The last two remove the same annual total, so the mean residual is almost the same.
  Only the timing differs, and RMSE is computed month by month, so it does change.
* If the borrowed seasonality is right, the last column should be lowest.
* **Result: mixed.**  The seasonality lowers the RMSE for four products, leaves ERA5-Land
  unchanged, and raises it for MOD16 and FLDAS.  So this test does not confirm it.
''')

MINGOMBA_PLOTS_MD = md('''
## 10 — Mass-balance plots

ET here is one product, `PLOT_ET` (FLDAS), as in every mass-balance notebook, not the
median.  Closure months are those where it and every other term exist.
''')

MINGOMBA_Q_MD = md('''
## 9 — Per-ET-product diagnostics, rivers included

$$P - ET - Q_{net} - \\Delta S = \\text{residual}$$

Monthly net river outflow is estimated as $Q_{net}(m) = Q_{FFR} \\; s(m)$:

* $Q_{FFR}$, the **annual total**: net outflow of all rivers crossing the edge (§4,
  Free-Flowing Rivers model).
* $s(m)$, the **seasonality**: share of the annual volume in calendar month $m$ at the
  Kafue gauge at Machiya Ferry (GRDC 1591406, just outside the south edge), over
  complete October–September water years.  The shares sum to 1.

**Limits**

* Every year gets the same $Q_{net}$, so wet and dry years are not distinguished.  The
  gauge has no complete water year in the GRACE period.
* The Kafue is a small part of the total.  The Luapula dominates, and Lake Bangweulu and
  its swamps probably delay and flatten its peak.
''')

MINGOMBA_Q_CELL = code('''
KAFUE_GAUGE = 1591406          # Kafue at Machiya Ferry
daily = pd.read_parquet(GRDC_DAILY)
daily = daily[daily["grdc"] == KAFUE_GAUGE].set_index("date")["q"]
q_share, q_years = gauge_seasonality(daily)
qnet_km3 = q_share * river_budget.loc["TOTAL", "net_out_km3_yr"]          # km³ per calendar month
qnet_tab = pd.DataFrame({"share": q_share, "Q_net_km3": qnet_km3,
                         "Q_net_mm": qnet_km3 * 1e12 / block_area_m2_})
qnet_tab.to_csv(DATA_DIR / "river_net_outflow_monthly.csv")
print(f"Seasonality: {len(q_years)} complete water years, {min(q_years)}–{max(q_years)}")
print(f"Annual total: {qnet_km3.sum():.1f} km³ = {qnet_tab['Q_net_mm'].sum():.0f} mm")
display(qnet_tab.T.round(2))

bal_q = with_net_outflow(bal, qnet_km3)          # residual = P − ET − Q_net − ΔS
fig, ax = plt.subplots(figsize=(9, 3.6))
resid_clim = with_et_product(bal, PLOT_ET).closure().groupby(lambda t: t.month)["resid_mm"].mean()
ax.bar(qnet_tab.index, qnet_tab["Q_net_mm"], color="#0570b0", alpha=0.7, label="Q_net")
ax.plot(resid_clim.index, resid_clim, "o-", color="0.3", label=f"P − ET − ΔS (ET = {PLOT_ET}), mean by month")
ax.axhline(0, lw=0.5, color="0.5")
ax.set_xticks(range(1, 13)); ax.set_xticklabels(bp.MONTH_LABELS)
ax.set_ylabel("mm / month")
ax.set_title("Estimated net river outflow and the residual it should explain")
ax.legend(fontsize="small"); ax.grid(True, axis="y", lw=0.2)
plt.tight_layout()
fig.savefig(FIG_DIR / "river_seasonality.png", dpi=160, bbox_inches="tight")
plt.show()
''')

_per_model = PER_MODEL_CELL.source
assert _per_model.count("(bal, ") == 2 and _per_model.count("monthly residual by") == 1
MINGOMBA_PER_MODEL_CELL = code(_per_model.replace("(bal, ", "(bal_q, ")
                               .replace("monthly residual by", "monthly residual (rivers included) by")
                               .replace("fig_dir=FIG_DIR)", "fig_dir=FIG_DIR, ncols=3)")
                               .replace('"monthly_divergence_by_model.png")', '"monthly_divergence_by_model.png", ncols=3)'))
assert MINGOMBA_PER_MODEL_CELL.source.count("ncols=3") == 2

_et = """                            gleam_geom=block_union)
"""
assert ET_CELL.source.count(_et) == 1
MINGOMBA_ET_CELL = code(ET_CELL.source.replace(_et, _et + """df_v6 = compute_et_products(block_geom, block_area_m2_, START, END, csv_path=DATA_DIR / "et_ssebop_v6.csv",
                            run=RUN_EE, datasets=[SSEBOP_V6])
df_et = pd.concat([df_et, df_v6], ignore_index=True)
"""))

MINGOMBA_SSEBOP_MD = md('''
**Two SSEBop versions**

| Product | Version | Sensor | Period | In the ET median |
|---|---|---|---|---|
| `USGS_SSEBop` | v5 | MODIS | 2003 – May 2022 | yes |
| `SSEBop_v6` | v6 | VIIRS | Feb 2012 – present | no, so that SSEBop is not counted twice |

v6 is a different record, not a continuation of v5, so the two are not joined.
''')

_bal = balance_cell(False, '', "P − ET − ΔS  (= net outflow; positive expected)").source
_min = "min_et_products=4)         # ET median needs ≥ 4 products"
assert _bal.count(_min) == 1
MINGOMBA_BALANCE_CELL = code(_bal.replace(
    _min, 'min_et_products=4,         # ET median needs ≥ 4 products\n'
          '                       not_in_median=("SSEBop_v6",))      # v5 is already in the median'))

MINGOMBA_CUM_MD = md('''
**Why these panels and the annual budget (§13) can rank products differently**

* **Cancelling errors.**  A cumulative line stays close to ∑ΔS when errors of opposite
  sign cancel, within a year or between years.  Individual months can still be wrong.
* **Missing months.**  The panels sum the months available, and most months lost to GRACE
  gaps are in the dry season.  §13 gives every calendar month the same weight.
* **Different periods and scales.**  Products cover different periods, and each panel has
  its own vertical scale.
''')

_rank = "et_skill = et_product_skill(bal, min_coverage=0.75)"
assert _rank in RANK_CELL.source and RANK_CELL.source.endswith("et_skill.round(3)")
MINGOMBA_RANK_CELL = code(RANK_CELL.source.replace(_rank, _rank.replace("(bal,", "(bal_q,"))
                          .replace("bal_plot = with_et_product(bal, PLOT_ET)",
                                   "bal_plot = with_et_product(bal, PLOT_ET)          # without rivers, for §10")
                          .replace("et_skill.round(3)", '''display(et_skill.round(3))

bal_const = with_net_outflow(bal, pd.Series(qnet_km3.sum() / 12, index=range(1, 13)))
rmse = pd.DataFrame({lab: et_product_skill(b, min_coverage=0.75)["rmse_common_km3"] for lab, b in
                     [("no rivers", bal), ("constant Q_net", bal_const), ("Kafue seasonality", bal_q)]})
rmse = rmse.loc[et_skill.index[et_skill["eligible"]]]
rmse.to_csv(DATA_DIR / "et_product_rmse_by_river_term.csv")
print("RMSE of the monthly residual (km³/month), same months throughout:")
display(rmse.round(2))'''))


KAFUE_CHECK_MD = md('''
### Check: upper Kafue, gauged and modelled

The Kafue is the only river here with gauges to test the modelled flows.

* **Pairs.**  Five GRDC gauges on the main stem, each with the model reach at the same
  place (catchment areas within 5 %).
* **Period.**  Means over 1971–2000.  The gauge uses its complete October–September water
  years; the model gives one long-term mean.
* **Machiya Ferry** is ~17 km south of the mascon, so it is paired with the reach where
  the Kafue leaves the mascon.
''')

KAFUE_CHECK_CELL = code('''
KAFUE_GAUGES = {1591481: ("Reglan Farm", 5163, 1240763), 1591480: ("Wusakili", 9088, 1248769),      # upstream
                1591471: ("Mpatamato", 12001, 1255401), 1591470: ("Ndubeni", 18509, 1257973),
                1591406: ("Machiya Ferry", 23065, 1260187)}      # GRDC no: (name, km², model reach NOID)
grdc = pd.read_parquet(GRDC_DAILY)
reach_tab = pd.concat([rivers_in_domain, reaches]).drop_duplicates("NOID").set_index("NOID")
rows = []
for no, (name, km2, noid) in KAFUE_GAUGES.items():
    yearly = complete_water_years(grdc[grdc["grdc"] == no].set_index("date")["q"]).groupby("water_year").mean()
    yearly = yearly.loc[1971:2000]
    rows.append({"gauge": name, "gauge_km2": km2, "model_km2": reach_tab.loc[noid, "UPLAND_SKM"],
                 "years": len(yearly), "gauged_m3s": yearly.mean(), "gauged_std": yearly.std(),
                 "modelled_m3s": reach_tab.loc[noid, "DIS_AV_CMS"]})
kafue_check = pd.DataFrame(rows).set_index("gauge")
assert (kafue_check["model_km2"] / kafue_check["gauge_km2"] - 1).abs().max() < 0.05, "a gauge is on the wrong reach"
kafue_check["model / gauge − 1 (%)"] = 100 * (kafue_check["modelled_m3s"] / kafue_check["gauged_m3s"] - 1)
kafue_check.to_csv(DATA_DIR / "kafue_gauge_check.csv")
display(kafue_check.round(1))

x = np.arange(len(kafue_check))
fig, ax = plt.subplots(figsize=(9, 4.2))
ax.bar(x - 0.2, kafue_check["gauged_m3s"], 0.38, yerr=kafue_check["gauged_std"], capsize=3, color="#9ecae1",
       ecolor="0.35", label="Gauged (GRDC); bars show the year-to-year standard deviation")
ax.bar(x + 0.2, kafue_check["modelled_m3s"], 0.38, color="#08306b", label="Modelled (Free-Flowing Rivers)")
ax.set_xticks(x)
ax.set_xticklabels([f"{g}\\n{r.gauge_km2:,.0f} km², {r.years:.0f} yr" for g, r in kafue_check.iterrows()])
ax.set_ylabel("Mean discharge 1971–2000 (m³/s)")
ax.set_xlabel("upstream → downstream")
ax.set_title("Upper Kafue: gauged and modelled discharge")
ax.legend(fontsize="small", loc="upper left"); ax.grid(True, axis="y", lw=0.2)
plt.tight_layout()
fig.savefig(FIG_DIR / "kafue_gauged_vs_modelled.png", dpi=160, bbox_inches="tight")
plt.show()
''')

MINGOMBA_RIVER_CELLS = [
    md('''
## 4 — Rivers crossing the domain edge

**Source.**  Free-Flowing Rivers v1 ([Grill et al. 2019](https://doi.org/10.1038/s41586-019-1111-9)),
read from Earth Engine (`WWF/HydroSHEDS/v1/FreeFlowingRivers`).  River lines come from
HydroSHEDS (~500 m).  Fields used:

| Field | Meaning |
|---|---|
| `NOID`, `NDOID` | id of the reach, and of the next reach downstream |
| `UPLAND_SKM` | upstream catchment area (km²) |
| `DIS_AV_CMS` | mean naturalised discharge 1971–2000 (m³/s), **modelled** by WaterGAP v2.2, not gauged |
| `BB_NAME` | name of the main river the reach belongs to (often blank) |

**Method.**
1. Fetch every reach near the mascon edge, with no size cutoff.
2. Check that the lines are drawn downstream, so that the last vertex is the outlet.
3. A reach is **out** if it starts inside and ends outside, **in** if the reverse.
   Reaches with both ends on the same side carry no net flow across and are dropped.
4. Net outflow = Σ out − Σ in.  A river that weaves over the edge is counted at every
   crossing, so the repeats cancel.
5. Check the geometry: area draining out − area draining in must equal the mascon area.
'''),
    code('''
# Step 1 — fetch the reaches (cached as GeoJSON; RUN_EE = True refetches)
EDGE_TOL_M = 1000          # search distance around the edge; the in/out test below uses the exact edge
assert len(USE_BLOCKS) == 1
domain_box = box(*HOME_BLOCK["geometry"].bounds)
assert domain_box.symmetric_difference(HOME_BLOCK["geometry"]).area < 1e-9      # the mascon is a lon/lat box


def fetch_reaches(path, region, extra_filter=None):
    if RUN_EE or not path.exists():
        fc = ee.FeatureCollection("WWF/HydroSHEDS/v1/FreeFlowingRivers").filterBounds(region)
        if extra_filter is not None:
            fc = fc.filter(extra_filter)
        fc = fc.select(["NOID", "NDOID", "UPLAND_SKM", "DIS_AV_CMS", "RIV_ORD", "BB_NAME"])
        gpd.GeoDataFrame.from_features(fc.getInfo()["features"], crs=4326).to_file(path, driver="GeoJSON")
    return gpd.read_file(path)


edge_line = ee.Geometry.LineString([list(c) for c in domain_box.exterior.coords], None, False)
reaches = fetch_reaches(DATA_DIR / "ffr_edge_reaches.geojson", edge_line.buffer(EDGE_TOL_M))
rivers_in_domain = fetch_reaches(DATA_DIR / "ffr_domain_rivers.geojson",       # for the map only
                                 ee.Geometry.Rectangle(list(domain_box.bounds), None, False),
                                 ee.Filter.lte("RIV_ORD", 5))                  # mean flow ≥ 10 m³/s
assert reaches["NOID"].is_unique and (reaches.geom_type == "LineString").all()
print(f"Reaches within {EDGE_TOL_M} m of the edge: {len(reaches)}")
'''),
    code('''
# Step 2 — are the lines drawn downstream?  The end of each reach should be the start of reach NDOID.
reaches["start"] = [Point(g.coords[0]) for g in reaches.geometry]
reaches["end"] = [Point(g.coords[-1]) for g in reaches.geometry]
start_of = reaches.set_index("NOID")["start"]
linked = reaches[reaches["NDOID"].isin(start_of.index)]
gap_deg = np.array([e.distance(start_of[n]) for e, n in zip(linked["end"], linked["NDOID"])])
print(f"Reaches whose downstream neighbour is also in the set: {len(linked)};  "
      f"end meets the neighbour's start: {(gap_deg < 1e-6).sum()}")
assert len(linked) > 0 and (gap_deg < 1e-6).all(), "lines are not all drawn downstream"
'''),
    code('''
# Step 3 — mark each reach as in or out
starts_in = np.array([domain_box.contains(p) for p in reaches["start"]])
ends_in = np.array([domain_box.contains(p) for p in reaches["end"]])
reaches["direction"] = np.select([starts_in & ~ends_in, ~starts_in & ends_in], ["out", "in"], default="none")
print(reaches["direction"].value_counts().to_string())

crossings = reaches[reaches["direction"] != "none"].copy()
where = [g.intersection(domain_box.exterior).centroid for g in crossings.geometry]
crossings["lon"], crossings["lat"] = [p.x for p in where], [p.y for p in where]
w, s, e, n = domain_box.bounds
crossings["edge"] = [min([(abs(x - w), "W"), (abs(x - e), "E"), (abs(y - s), "S"), (abs(y - n), "N")])[1]
                     for x, y in zip(crossings["lon"], crossings["lat"])]

# River labels.  BB_NAME calls both the Luapula and the Chambeshi "Congo" (they are its
# headwaters), so those two are named by hand from the edge they cross.
BY_HAND = {("Congo", "N"): "Luapula", ("Congo", "E"): "Chambeshi", ("Kafue", "W"): "Kafue headwaters"}
crossings["BB_NAME"] = crossings["BB_NAME"].fillna("").str.strip()
crossings["river"] = [BY_HAND.get((b, d), b or f"unnamed, {d} edge")
                      for b, d in zip(crossings["BB_NAME"], crossings["edge"])]
crossings["sign"] = crossings["direction"].map({"out": 1, "in": -1})

cols = ["river", "direction", "edge", "lon", "lat", "UPLAND_SKM", "DIS_AV_CMS", "BB_NAME", "NOID", "NDOID"]
crossings = crossings.sort_values("DIS_AV_CMS", ascending=False)
crossings[cols].to_csv(DATA_DIR / "river_crossings.csv", index=False)
print(f"\\nAll {len(crossings)} crossings are in river_crossings.csv; those above 2 m³/s:")
display(crossings.loc[crossings["DIS_AV_CMS"] > 2, cols].round(2))
'''),
    code('''
# Step 4 — net outflow, in m³/s, km³/yr and mm/yr over the mascon
SEC_PER_YEAR = 365.25 * 86400
to_km3 = lambda q_m3s: q_m3s * SEC_PER_YEAR / 1e9
to_mm = lambda q_m3s: q_m3s * SEC_PER_YEAR / block_area_m2_ * 1000

flow = crossings.assign(out_m3s=crossings["DIS_AV_CMS"].where(crossings["sign"] > 0, 0),
                        in_m3s=crossings["DIS_AV_CMS"].where(crossings["sign"] < 0, 0))
river_budget = flow.groupby("river").agg(edges=("edge", lambda x: "/".join(sorted(set(x)))),
                                         crossings=("NOID", "size"), out_m3s=("out_m3s", "sum"),
                                         in_m3s=("in_m3s", "sum"))
river_budget.loc["TOTAL"] = ["", len(crossings), flow["out_m3s"].sum(), flow["in_m3s"].sum()]
river_budget["net_out_m3s"] = (river_budget["out_m3s"] - river_budget["in_m3s"]).astype(float)
river_budget["net_out_km3_yr"] = to_km3(river_budget["net_out_m3s"])
river_budget["net_out_mm_yr"] = to_mm(river_budget["net_out_m3s"])
river_budget = river_budget.sort_values("net_out_m3s", key=abs, ascending=False)
river_budget = pd.concat([river_budget.drop("TOTAL"), river_budget.loc[["TOTAL"]]])
river_budget.to_csv(DATA_DIR / "river_net_outflow.csv")
net_outflow_mm = river_budget.loc["TOTAL", "net_out_mm_yr"]
display(river_budget.round(1))

# Step 5 — checks
net_area = (crossings["sign"] * crossings["UPLAND_SKM"]).sum()
area_err = net_area / (block_area_m2_ / 1e6) - 1
print(f"Catchment area out − in: {net_area:,.0f} km²;  mascon: {block_area_m2_ / 1e6:,.0f} km²  ({area_err:+.1%})")
assert abs(area_err) < 0.02, "a river crossing is missing or has the wrong direction"

print(f"\\nModelled net river outflow: {river_budget.loc['TOTAL', 'net_out_km3_yr']:.1f} km³/yr = {net_outflow_mm:.0f} mm/yr")
'''),
    code('''
# Map: rivers with mean flow ≥ 10 m³/s, and the crossings above 2 m³/s (red = out, blue = in)
m = folium.Map(tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
               attr="Esri")
folium.GeoJson(domain_box.__geo_interface__, style_function=lambda f: {"color": DOMAIN_COLOUR, "weight": 3,
                                                                     "fillOpacity": 0.05}).add_to(m)
folium.GeoJson(rivers_in_domain[["NOID", "DIS_AV_CMS", "UPLAND_SKM", "geometry"]].to_json(),
               style_function=lambda f: {"color": "#4292c6", "weight": 1 + f["properties"]["DIS_AV_CMS"] ** 0.5 / 8},
               tooltip=folium.GeoJsonTooltip(["NOID", "DIS_AV_CMS", "UPLAND_SKM"])).add_to(m)
for _, r in crossings[crossings["DIS_AV_CMS"] > 2].iterrows():
    folium.CircleMarker([r["lat"], r["lon"]], radius=3 + r["DIS_AV_CMS"] ** 0.5 / 2.5, weight=1.5,
                        color="#cb181d" if r["direction"] == "out" else "#08519c", fill=True, fill_opacity=0.6,
                        tooltip=f"{r['river']}: {r['direction']}, {r['DIS_AV_CMS']:.0f} m³/s, "
                                f"{r['UPLAND_SKM']:,.0f} km²").add_to(m)
folium.CircleMarker([site.y, site.x], radius=5, color="black", fill=True, fill_opacity=1,
                    tooltip="Mingomba Project").add_to(m)
m.fit_bounds([[s, w], [n, e]])
m.save(str(FIG_DIR / "river_crossings_map.html"))
display(m)
'''),
    KAFUE_CHECK_MD, KAFUE_CHECK_CELL,
    md('''
**How far to trust this**

* **Geometry:** checked above.
* **Kafue flows:** agree with the gauges.
* **Luapula flows:** not checked, and they dominate the total.  No Luapula or Chambeshi
  gauge record is available here.  The Luapula drains Lake Bangweulu and its swamps, where
  evaporation is large; if the model underestimates it, the net outflow is too high.
'''),
]


_cum_call = 'save=FIG_DIR / "cumulative_sums.png")'
assert _cum_call in PLOTS_CELL.source
MINGOMBA_PLOTS_CELL = code(PLOTS_CELL.source.replace(
    _cum_call, 'save=FIG_DIR / "cumulative_sums.png",\n'
               '                   qnet_out_km3_month=river_budget.loc["TOTAL", "net_out_km3_yr"] / 12)'))


MINGOMBA_TYPE_MD = md('''
### The same budget, by type of ET product

| Group | Products | Main inputs |
|---|---|---|
| Thermal satellite | SSEBop v5 and v6, WaPOR v3 | Land surface temperature (MODIS for v5; VIIRS for v6 and WaPOR), plus weather data |
| Microwave satellite | GLEAM v4.2a | Microwave soil moisture and vegetation optical depth, plus weather and rainfall data |
| Optical satellite | MOD16, PML v2.2a | MODIS vegetation and surface reflectance, plus reanalysis weather |
| Land or water-balance model | FLDAS, ERA5-Land, TerraClimate | Weather and rainfall data; no satellite measurement of ET or surface temperature |

* **No product is based on remote sensing alone.**  All need weather data such as
  radiation, humidity or reference ET.  SSEBop comes closest, because surface temperature
  sets the fraction of reference ET.
* **The weather data** are reanalyses or gridded observations, not free-running global
  climate models.
* **The groups are simplified.**  Each product is placed by the input that mainly sets its
  ET signal.
''')

MINGOMBA_TYPE_CELL = code('''
ET_TYPE = {"USGS_SSEBop": "Thermal satellite", "SSEBop_v6": "Thermal satellite", "WaPORv3_AETI": "Thermal satellite",
           "GLEAM_v42a": "Microwave satellite",
           "MOD16A2GF_v61": "Optical satellite", "PML_v2_landET": "Optical satellite",
           "FLDAS_Evap": "Land or water-balance model", "ERA5Land_totalET": "Land or water-balance model",
           "TerraClimate_aet": "Land or water-balance model"}
TYPE_COLOUR = {"Thermal satellite": "#ec4647", "Microwave satellite": "#00b894",
               "Optical satellite": "#f2a600", "Land or water-balance model": "#257de0"}
by_type = order.drop("median")          # the median mixes the groups
assert set(by_type.index) == set(ET_TYPE), "give every ET product a type"

fig, ax = plt.subplots(figsize=(10, 4.8))
ax.barh(by_type.index, by_type, height=0.7, color=[TYPE_COLOUR[ET_TYPE[k]] for k in by_type.index])
for i, (k, v) in enumerate(by_type.items()):
    ax.text(v + 5, i, f"{v:.0f}  {ET_TYPE[k].split()[0].lower() if 'satellite' in ET_TYPE[k] else 'model'}",
            va="center", fontsize="small", color="0.3", zorder=5,
            bbox=dict(fc="white", ec="none", pad=1.5))
ax.axvline(net_outflow_mm, color="#191919", lw=1.8, ls="--")
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in TYPE_COLOUR.values()]
handles.append(plt.Line2D([], [], color="#191919", lw=1.8, ls="--"))
ax.legend(handles, [*TYPE_COLOUR, f"Modelled net river outflow ({net_outflow_mm:.0f} mm/yr)"],
          fontsize="small", loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False)
ax.set_xlim(0, by_type.max() * 1.18)
ax.set_xlabel("P − ET − ΔS (mm / year); a longer bar means lower ET")
ax.set_title(f"{DOMAIN_LABEL} — annual residual by type of ET product")
ax.grid(True, axis="x", lw=0.2); ax.set_axisbelow(True)
ax.spines[["top", "right"]].set_visible(False)
plt.tight_layout()
fig.savefig(FIG_DIR / "annual_residual_by_et_type.png", dpi=160, bbox_inches="tight")
plt.show()
print("SSEBop v6 (from 2012) and WaPOR (from 2018) cover shorter periods than the others.")
''')


MINGOMBA_PRECIP_MD = md('''
### Other rainfall products

Rainfall is the largest term, so it is tested like ET.

| Product | Based on | Note |
|---|---|---|
| CHIRPS v2 | Satellite infrared and rain gauges | The $P$ in §8–§13; due to end after December 2026 |
| CHIRPS v3 | The same, with more gauges | Replaces v2 |
| ERA5-Land | ERA5 reanalysis, no African rain gauges | The most independent of the three |

§14 repeats the annual budget with each of them.
''')

MINGOMBA_PRECIP_CELL = code('''
P_PRODUCTS = {"CHIRPS v2": df_chirps}
for name, csv in (("CHIRPS v3", "precip_chirps_v3.csv"), ("ERA5-Land", "precip_era5_land.csv")):
    P_PRODUCTS[name] = compute_precip(name, block_geom, block_area_m2_, START, END, csv_path=DATA_DIR / csv, run=RUN_EE)
P_COLOUR = {"CHIRPS v2": "#257de0", "CHIRPS v3": "#f2a600", "ERA5-Land": "#00b894"}

p_wide = pd.DataFrame({k: d.set_index("date")["ppt_mm_mean"] for k, d in P_PRODUCTS.items()}).dropna()
by_year = p_wide.groupby(p_wide.index.year)
p_annual = by_year.sum()[(by_year.size() == 12)]          # complete years only
p_annual.index.name = "year"
p_annual.to_csv(DATA_DIR / "precip_annual_by_product.csv")
tab = pd.DataFrame({"mean (mm/yr)": p_annual.mean(), "std of years (mm/yr)": p_annual.std(),
                    "minus CHIRPS v2 (mm/yr)": p_annual.mean() - p_annual["CHIRPS v2"].mean(),
                    "r with CHIRPS v2, yearly": p_annual.corr()["CHIRPS v2"]})
print(f"Complete years {p_annual.index.min()}–{p_annual.index.max()}")
display(tab.round(2))

fig, axes = plt.subplots(1, 2, figsize=(13, 4), width_ratios=[1.6, 1])
p_clim = p_wide.groupby(p_wide.index.month).mean()
for k, c in P_COLOUR.items():
    axes[0].plot(p_annual.index, p_annual[k], "o-", ms=4, lw=1.8, color=c, label=k)
    axes[1].plot(p_clim.index, p_clim[k], "o-", ms=4, lw=1.8, color=c, label=k)
axes[0].set_ylabel("mm / year"); axes[0].set_title("Annual rainfall (axis does not start at 0)")
axes[0].xaxis.set_major_locator(plt.MaxNLocator(integer=True))
axes[1].set_xticks(range(1, 13)); axes[1].set_xticklabels(bp.MONTH_LABELS)
axes[1].set_ylabel("mm / month"); axes[1].set_title("Mean by month")
axes[0].legend(fontsize="small")
for ax in axes:
    ax.grid(True, axis="y", lw=0.2); ax.spines[["top", "right"]].set_visible(False)
fig.suptitle(f"{DOMAIN_LABEL} — three rainfall products")
plt.tight_layout()
fig.savefig(FIG_DIR / "precip_products.png", dpi=160, bbox_inches="tight")
plt.show()
''')

MINGOMBA_PRECIP_NOTE = md('''
**Similar means hide different histories.**  ERA5-Land and CHIRPS v2 have almost the same
long-term mean, but ERA5-Land is about 75 mm/yr lower in 2003–2011 and higher in
2015–2025.  The choice of rainfall therefore matters most for ET products with short,
recent records (SSEBop v6 and WaPOR).
''')

MINGOMBA_P_ET_MD = md('''
## 14 — The annual budget with other rainfall

The chart of §13, repeated with CHIRPS v3 and ERA5-Land as $P$.

* **Bars:** $P - ET - \\Delta S$, in the same order as §13.  The gap between a bar and the
  dashed line is the closure error.
* **What changes:** only $P$.  $Q_{net}$ and $\\Delta S$ are the same as in §13.
* **First table:** closure error (mm/yr) for every rainfall and ET pair.
* **Second table:** RMSE of the monthly residual, for the ET products with at least 75 %
  coverage, on the same months throughout.

**Consistent pairs are not independent tests.**  FLDAS is forced with CHIRPS v2 and
ERA5-Land ET with ERA5-Land rainfall.  A model's ET follows its own rainfall, so part of
any rainfall error cancels.

**Do not pick the pair nearest the line as the best one.**  An error in $Q_{net}$ shifts
every bar by the same amount, and errors in $P$ and ET can cancel.
''')

MINGOMBA_P_ET_CELL = code('''
bal_p = {k: with_precip(bal, d, k) for k, d in P_PRODUCTS.items()}
has_p = pd.concat([b.df["P_km3"].notna() for b in bal_p.values()], axis=1).all(axis=1)


def closure_error(b, et):
    \"\"\"P − ET − Q_net − ΔS in mm/yr, over months where every rainfall product exists.\"\"\"
    d = (b if et == "median" else with_et_product(b, et)).closure()
    return annual(d[has_p.reindex(d.index)], "resid_mm") - net_outflow_mm


p_et = pd.DataFrame({k: {et: closure_error(b, et) for et in summary.index} for k, b in bal_p.items()})
p_et = p_et.sort_values("CHIRPS v2", ascending=False)
p_et.index.name = "ET source"
p_et.to_csv(DATA_DIR / "closure_by_precip_and_et.csv")

display(p_et.round(0))

others = [k for k in p_et.columns if k != "CHIRPS v2"]          # CHIRPS v2 is the chart in §13
fig, axes = plt.subplots(1, len(others), figsize=(13, 4.6), sharex=True, sharey=True)
for ax, k in zip(axes, others):
    bars = (p_et[k] + net_outflow_mm).reindex(order.index)          # P − ET − ΔS, in the order of §13
    ax.barh(bars.index, bars, color=["#e6550d" if e == PLOT_ET else "0.6" for e in bars.index])
    ax.axvline(net_outflow_mm, color="#08306b", lw=2, ls="--",
               label=f"Modelled net river outflow ({net_outflow_mm:.0f} mm/yr)")
    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlabel("P − ET − ΔS (mm / year)")
    ax.set_title(f"P = {k}")
    ax.grid(True, axis="x", lw=0.2)
axes[-1].legend(loc="upper right", fontsize="small")
fig.suptitle(f"{DOMAIN_LABEL} — annual residual by ET source ({PLOT_ET} in orange)")
plt.tight_layout()
fig.savefig(FIG_DIR / "annual_residual_by_precip.png", dpi=160, bbox_inches="tight")
plt.show()

p_rmse = pd.DataFrame({k: et_product_skill(with_net_outflow(b, qnet_km3), min_coverage=0.75)
                       .query("eligible")["rmse_common_km3"] for k, b in bal_p.items()})
p_rmse = p_rmse.sort_values("CHIRPS v2")
p_rmse.to_csv(DATA_DIR / "et_product_rmse_by_precip.csv")
print("RMSE of the monthly residual, rivers included (km³/month):")
display(p_rmse.round(2))
''')


def build_mingomba():
    setup = setup_cell("grace_mingomba")
    src = setup.source
    for old, new in (
        ('DELTA_SHP = Path("../data/regions/Delta_UCB_WGS84/Delta_UCB_WGS84.shp")\n',
         'KAFUE_GPKG = Path.home() / "Projects/Mingomba/data/derived/hydrobasins_kafue.gpkg"   # optional outline\n'),
        ("assert DELTA_SHP.exists() and GRACE_NC.exists()", "assert GRACE_NC.exists()"),
        ("from src.discharge import load_mohembo_monthly\n", ""),
        ("from src.lateral_flux import per_model_fits, summarize_fits\n", ""),
        ("from src.balance import (", "from src.discharge import complete_water_years, gauge_seasonality\nfrom src.balance import ("),
        ("with_et_product,\n", "with_et_product,\n                         with_net_outflow, with_precip,\n"),
        ("import compute_chirps\n", "import compute_chirps, compute_precip\n"),
        ("import compute_et_products, et_wide, summarize", "import SSEBOP_V6, compute_et_products, et_wide, summarize"),
        ("# ── Time window ──", 'GRDC_DAILY = Path.home() / "Projects/Mingomba/data/derived/grdc_daily.parquet"   # daily gauges, §4 and §9\n\n'
                                "# ── Time window ──"),
        ("import matplotlib.pyplot as plt\n",
         "import matplotlib.pyplot as plt\nimport ee\nimport folium\nfrom shapely.geometry import Point, box\n"),
        ("describe, neighbour_block, block_area_m2", "describe, block_area_m2"),
        ("block_tws, domain_tws, tws_difference,", "domain_tws,"),
        ("                              DOMAIN_COLOUR, PROXY_COLOUR, SECONDARY_COLOUR, EXCLUDED_COLOUR, REF_COLOUR)",
         "                              DOMAIN_COLOUR)"),
    ):
        assert old in src, old
        src = src.replace(old, new, 1)
    cells = [
        md('''
# Mass Balance — Mingomba (Zambian Copperbelt)

Monthly water budget over the JPL mascon that holds the Mingomba Project
(Chililabombwe District, Zambia).

$$P - ET - \\Delta S = Q_{net} + G \\;(\\text{residual})$$

* **Scale.**  The mascon is ~3° wide, so this is a regional budget, not one for the site
  or the mine.  It spans the upper Kafue headwaters, Lake Bangweulu and part of the
  Luapula basin.
* **Rivers.**  No gauge measures the flow across the mascon's edges during the GRACE
  period, so the residual is the net outflow by rivers ($Q_{net}$) and groundwater ($G$).
  The region exports water, so it should be **positive**.
* **Related.**  GRACE storage maps of the wider region: `grace_mascons_mingomba.ipynb`.

| Sections | Content |
|---|---|
| 1–3 | Setup, the mascon, its Earth Engine geometry |
| 4 | Rivers crossing the edge: modelled net outflow $Q_{net}$ |
| 5–7 | ET (nine products), rainfall (three products), GRACE storage |
| 8–12 | Monthly balance, per-product diagnostics, plots, seasonality |
| 13–14 | Annual budget by ET product, then with other rainfall |
'''),
        md("## 1 — Setup"), code(src),
        code('''
site = Point(27 + 50 / 60 + 21 / 3600, -(12 + 16 / 60 + 28 / 3600))      # 27°50'21"E, 12°16'28"S
kafue = None
if KAFUE_GPKG.exists():
    lev4 = gpd.read_file(KAFUE_GPKG, layer="lev04").to_crs(epsg=4326)
    kafue = lev4[lev4.contains(site)][["geometry"]]      # the level-4 basin that holds the site
print("Kafue outline:", "found" if kafue is not None else "not found (map drawn without it)")
'''),
        md("## 2 — Discover GRACE mascon blocks"),
        code('''
blocks = discover_blocks(GRACE_NC, ref_geom=site.buffer(0.05), pad_deg=8.0)
HOME_BLOCK = next(b for b in blocks if b["geometry"].contains(site))
USE_BLOCKS = [HOME_BLOCK]
DOMAIN_LABEL = "Mingomba mascon"
print("Domain :", describe(HOME_BLOCK))
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS},
              legend={DOMAIN_COLOUR: "Domain: Mingomba's mascon"},
              ref_gdf=kafue, center=(site.y, site.x), ref_name="Kafue basin")
folium.CircleMarker([site.y, site.x], radius=6, color="black", fill=True, fill_opacity=1,
                    tooltip="Mingomba Project").add_to(m)
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        *MINGOMBA_RIVER_CELLS,
        md("## 5 — Monthly ET over the Mingomba mascon"), MINGOMBA_ET_CELL, MINGOMBA_SSEBOP_MD,
        md("## 6 — Precipitation"), CHIRPS_CELL, MINGOMBA_PRECIP_MD, MINGOMBA_PRECIP_CELL, MINGOMBA_PRECIP_NOTE,
        MINGOMBA_GRACE_MD, GRACE_CELL,
        MINGOMBA_ASSEMBLY_MD,
        MINGOMBA_BALANCE_CELL,
        MINGOMBA_Q_MD, MINGOMBA_Q_CELL, MINGOMBA_PER_MODEL_CELL, MINGOMBA_CUM_MD, MINGOMBA_RANK_MD, MINGOMBA_RANK_CELL,
        MINGOMBA_PLOTS_MD, MINGOMBA_PLOTS_CELL,
        md('''
**Cumulative plot.**  $Q_{net}$ is the constant long-term outflow from §4.  If the rivers
explain the long-term drift, ∑(P − ET − Q_net) follows ∑ΔS.  Judge the trend only: within
a year the two differ because this $Q_{net}$ has no seasons.
'''),
        md("## 11 — Save outputs"), save_cell(False, lateral=False),
        md('''
## 12 — Seasonality

* **$Q_{net}$:** the monthly net river outflow from §9.  It is the same every year, so it
  has no error bar.
* **Residual:** $P - ET - Q_{net} - \\Delta S$.
'''),
        code('''
d = with_et_product(bal_q, PLOT_ET).closure().assign(Qnet_mm=lambda x: -x["Qin_mm"])      # rivers included
clim = monthly_climatology(d, {"P_mm": "P", "ET_mm": "ET", "Qnet_mm": "Q_net", "dS_mm": "ΔS", "resid_mm": "resid"})
bp.plot_climatology(clim, ["P", "ET", "Q_net", "ΔS", "resid"], ["steelblue", "#e6550d", "#08306b", "0.3", "grey"],
                    f"Mingomba mascon — monthly climatology (closure months, ET = {PLOT_ET})",
                    save=FIG_DIR / "climatology.png")
plt.show()
print(clim[[c for c in clim.columns if c.endswith("_mean")]].round(1).to_string())
'''),
        md('''
## 13 — Annual water budget, rivers included

$$P - ET - Q_{net} - \\Delta S = \\text{closure error}$$

* **$Q_{net}$:** the modelled net river outflow from §4.
* **Sign:** positive means ET is too low or $P$ too high; negative the reverse.  Errors in
  the modelled flow and net groundwater flow $G$ also end up here.
* **Chart:** the same budget before $Q_{net}$ is removed.  The gap between a bar and the
  dashed line is the closure error.
* **Annual values:** the sum of the twelve calendar-month means, so months lost to GRACE
  gaps do not tilt them towards one season.

**An order-of-magnitude check.**  The flows are a 1971–2000 mean from a global model, the
other terms cover 2002–2025, and the Luapula, which dominates, has not been checked
against a gauge.
'''),
        code('''
def annual(d, col):
    \"\"\"mm/yr from calendar-month means.\"\"\"
    return d.groupby(d.index.month)[col].mean().sum()


rows = {"median": bal} | {m: with_et_product(bal, m) for m in bal.et_km3_wide.columns}
summary = pd.DataFrame({k: {"months": len(b.closure()),
                            **{lab: annual(b.closure(), c) for c, lab in
                               [("P_mm", "P"), ("ET_mm", "ET"), ("dS_mm", "ΔS"), ("resid_mm", "P − ET − ΔS")]}}
                        for k, b in rows.items()}).T
summary["runoff ratio"] = summary["P − ET − ΔS"] / summary["P"]
summary["Q_net"] = net_outflow_mm
summary["closure error"] = summary["P"] - summary["ET"] - summary["Q_net"] - summary["ΔS"]
summary = summary[["months", "P", "ET", "Q_net", "ΔS", "closure error", "P − ET − ΔS", "runoff ratio"]]
summary.index.name = "ET source"
summary.to_csv(DATA_DIR / "annual_balance_by_product.csv")
display(summary.round({"months": 0, "P": 0, "ET": 0, "ΔS": 0, "P − ET − ΔS": 0, "runoff ratio": 2,
                       "Q_net": 0, "closure error": 0}))

order = summary["P − ET − ΔS"].sort_values(ascending=False)
fig, ax = plt.subplots(figsize=(10, 4.5))
ax.barh(order.index, order, color=["#e6550d" if k == PLOT_ET else "0.6" for k in order.index])
ax.axvline(net_outflow_mm, color="#08306b", lw=2, ls="--",
           label=f"Modelled net river outflow ({net_outflow_mm:.0f} mm/yr)")
ax.axvline(0, color="k", lw=0.8)
ax.set_xlabel("P − ET − ΔS (mm / year)")
ax.set_title(f"{DOMAIN_LABEL} — annual residual by ET source ({PLOT_ET} in orange)")
ax.legend(loc="upper right", fontsize="small")
ax.grid(True, axis="x", lw=0.2)
plt.tight_layout()
fig.savefig(FIG_DIR / "annual_residual_vs_runoff.png", dpi=160, bbox_inches="tight")
plt.show()
'''),
        MINGOMBA_TYPE_MD, MINGOMBA_TYPE_CELL,
        MINGOMBA_P_ET_MD, MINGOMBA_P_ET_CELL,
    ]
    write("mass_balance_grace_mingomba.ipynb", cells)


if __name__ == "__main__":
    BUILDERS = {"ne": build_1block_ne, "2east": build_2east, "dry": build_dry_control, "aral": build_aral,
                "mingomba": build_mingomba}
    for w in sys.argv[1:] or BUILDERS:
        BUILDERS[w]()
