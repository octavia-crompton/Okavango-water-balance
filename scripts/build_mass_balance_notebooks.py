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
MINGOMBA_ET_COVERAGE = "product coverage thins\nfrom 6–8 products through 2024 to 4 in 2025 and 2–3 in 2026."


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


def tuning_cells(x1, x2, lab1, lab2, beta_le_0=True):
    bounds = "bounds=([-np.inf, -np.inf], [np.inf, 0])" if beta_le_0 else "bounds=None"
    c1 = code(f'''
results_1p, plot_1p = per_model_fits(bal, ["{x1}"])
summarize_fits(results_1p, "1-parameter: α × ({lab1})")
bp.plot_tuned_cumulative(results_1p, plot_1p, f"Tuned balance: flux + α·({lab1}) vs ΔS",
                         save=FIG_DIR / "tuned_alpha_cumulative.png"); plt.show()
bp.plot_alpha_sensitivity(bal, results_1p, "{x1}", title=f"Monthly RMSE vs α ({lab1})",
                          save=FIG_DIR / "rmse_vs_alpha.png"); plt.show()
''')
    c2 = code(f'''
results_2p, plot_2p = per_model_fits(bal, ["{x1}", "{x2}"], {bounds})
summarize_fits(results_2p, "2-parameter: α × ({lab1}) + β × ({lab2}){', β ≤ 0' if beta_le_0 else ''}")
bp.plot_tuned_cumulative(results_2p, plot_2p, f"Tuned balance: flux + α·({lab1}) + β·({lab2}) vs ΔS",
                         save=FIG_DIR / "tuned_2param_cumulative.png"); plt.show()
bp.plot_rmse_heatmap(bal, results_2p, "{x1}", "{x2}", title=f"Monthly RMSE surface: α ({lab1}) vs β ({lab2})",
                     save=FIG_DIR / "rmse_2d_heatmap.png"); plt.show()
''')
    return [c1, c2]


def save_cell(qin: bool):
    return code(f'''
write_outputs(bal, DATA_DIR, GEOM_TAG, USE_BLOCKS, qin={"q_mohembo" if qin else "None"})
results_1p.to_csv(DATA_DIR / "lateral_flux_1p.csv", index=False)
results_2p.to_csv(DATA_DIR / "lateral_flux_2p.csv", index=False)
''')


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
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS, PROXY_COLOUR: [SE_BLOCK, SOUTH_BLOCK]},
              legend={DOMAIN_COLOUR: "Domain: dry control cell",
                      PROXY_COLOUR: "Flux proxies: SE delta block (north), block to the south"},
              ref_gdf=gdf, center=(centroid.y - 2, centroid.x), ref_name="Delta polygon")
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md("## 4 — Monthly ET over the dry control block"), ET_CELL, ET_DIAG_MD, ET_DIAG_CELL,
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        with_heading(GRACE_MD, "## 6 — GRACE TWS over the domain"), GRACE_CELL,
        md("### Adjacent-block TWS differences (subsurface-flow proxies)"),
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
        with_heading(TUNING_MD, "## 10 — Tunable lateral-flux terms"),
        *tuning_cells("N_DC_diff_cm", "DC_S_diff_cm", "S_N − S_DC", "S_DC − S_S"),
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
MINGOMBA_RANK_NOTE = '''**This is a reference, not a selection.**  The residual here is mostly river runoff,
so it should be positive rather than zero, and the lowest RMSE does not mark the best
product.  `PLOT_ET` was chosen on the dry control cell, where the balance should
close.  FLDAS has no river flooding, so it may underestimate ET from Lake Bangweulu
and its swamps, which lie in this mascon.'''


def build_mingomba():
    setup = setup_cell("grace_mingomba")
    src = setup.source
    for old, new in (
        ('DELTA_SHP = Path("../data/regions/Delta_UCB_WGS84/Delta_UCB_WGS84.shp")\n',
         'KAFUE_GPKG = Path.home() / "Projects/Mingomba/data/derived/hydrobasins_kafue.gpkg"   # optional outline\n'),
        ("assert DELTA_SHP.exists() and GRACE_NC.exists()", "assert GRACE_NC.exists()"),
        ("from src.discharge import load_mohembo_monthly\n", ""),
        ("import matplotlib.pyplot as plt\n", "import matplotlib.pyplot as plt\nfrom shapely.geometry import Point\n"),
    ):
        assert old in src, old
        src = src.replace(old, new, 1)
    cells = [
        md('''
# Mass Balance — Mingomba (Zambian Copperbelt)

Monthly water budget over the single JPL mascon that holds the Mingomba Project
(Chililabombwe District, Zambia).  The mascon is ~3° wide, so this is a regional
budget, not one for the site or the mine: it spans the upper Kafue headwaters and,
to the north and east, Lake Bangweulu and part of the Luapula basin.

$$P - ET - \\Delta S = Q_{out} - Q_{in} + G \\;(\\text{residual})$$

No gauge measures the river flow across the mascon's edges during the GRACE
period, so `qin=None` and the residual is the **net** outflow by rivers and
groundwater.  This is a wet region that exports water, so the residual should be
**positive** and of the order of the local runoff (§13).

Pipeline: `src/` modules, as in the other mass-balance notebooks.  The GRACE
storage maps of the wider region are in `grace_mascons_mingomba.ipynb`.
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
WEST_BLOCK = neighbour_block(HOME_BLOCK, blocks, "W")      # Kafue headwaters
SOUTH_BLOCK = neighbour_block(HOME_BLOCK, blocks, "S")
USE_BLOCKS = [HOME_BLOCK]
DOMAIN_LABEL = "Mingomba mascon"
print("Domain :", describe(HOME_BLOCK))
print("West   :", describe(WEST_BLOCK))
print("South  :", describe(SOUTH_BLOCK))
import folium
m = block_map(blocks, {DOMAIN_COLOUR: USE_BLOCKS, PROXY_COLOUR: [WEST_BLOCK, SOUTH_BLOCK]},
              legend={DOMAIN_COLOUR: "Domain: Mingomba's mascon", PROXY_COLOUR: "Lateral-flux proxies: W and S blocks"},
              ref_gdf=kafue, center=(site.y, site.x), ref_name="Kafue basin")
folium.CircleMarker([site.y, site.x], radius=6, color="black", fill=True, fill_opacity=1,
                    tooltip="Mingomba Project").add_to(m)
m.save(str(FIG_DIR / "study_area_map.html"))
display(m)          # embedded in the output; an IFrame to the saved file does not render in VS Code
'''),
        md("## 3 — Earth Engine geometry + area"), EE_GEOM_CELL,
        md("## 4 — Monthly ET over the Mingomba mascon"), ET_CELL,
        md("## 5 — CHIRPS precipitation"), CHIRPS_CELL,
        with_heading(GRACE_MD, "## 6 — GRACE TWS over the domain"), GRACE_CELL,
        md("### Adjacent-block TWS differences (lateral-flux proxies)"),
        code('''
df_w_m = tws_difference(GRACE_NC, WEST_BLOCK, HOME_BLOCK, "W_M_diff_cm")
df_m_s = tws_difference(GRACE_NC, HOME_BLOCK, SOUTH_BLOCK, "M_S_diff_cm")
bp.plot_tws_pair(df_w_m, df_w_m.columns[0], df_w_m.columns[1], "W_M_diff_cm", "West", "Mingomba",
                 "GRACE TWS: west and Mingomba blocks"); plt.show()
bp.plot_tws_pair(df_m_s, df_m_s.columns[0], df_m_s.columns[1], "M_S_diff_cm", "Mingomba", "South",
                 "GRACE TWS: Mingomba and south blocks"); plt.show()
'''),
        with_heading(balance_md(et_coverage=MINGOMBA_ET_COVERAGE), "## 7 — Mass-balance assembly"),
        balance_cell(False, '"W_M_diff_cm": df_w_m["W_M_diff_cm"], "M_S_diff_cm": df_m_s["M_S_diff_cm"]',
                     "P − ET − ΔS  (= net outflow; positive expected)"),
        md("## 8 — Per-ET-product diagnostics"), PER_MODEL_CELL, rank_md(MINGOMBA_RANK_NOTE), RANK_CELL,
        plots_md("## 9 — Mass-balance plots"), PLOTS_CELL,
        with_heading(TUNING_MD, "## 10 — Tunable lateral-flux terms"),
        *tuning_cells("W_M_diff_cm", "M_S_diff_cm", "S_W − S_M", "S_M − S_S", beta_le_0=False),
        md("## 11 — Save outputs"), save_cell(False),
        md("## 12 — Seasonality"),
        code('''
clim = monthly_climatology(bal_plot.closure(), {"P_mm": "P", "ET_mm": "ET", "dS_mm": "ΔS", "resid_mm": "resid"})
bp.plot_climatology(clim, ["P", "ET", "ΔS", "resid"], ["steelblue", "#e6550d", "0.3", "grey"],
                    f"Mingomba mascon — monthly climatology (closure months, ET = {PLOT_ET})",
                    save=FIG_DIR / "climatology.png")
plt.show()
print(clim[[c for c in clim.columns if c.endswith("_mean")]].round(1).to_string())
'''),
        md('''
## 13 — Summary: is the residual a plausible runoff?

The annual residual of each ET product is compared with long-term runoff depth
(mean discharge over catchment area) at three nested gauges on the upper Kafue.
It is an order-of-magnitude check only: the gauge records end before or just
after GRACE begins, their catchments cover a small part of the mascon, and the
residual is *net* of river inflow from outside it.

Annual values average the twelve calendar-month means, so months lost to GRACE
gaps do not tilt them towards one season.
'''),
        code('''
# Long-term mean runoff depth (mm/yr) over complete water years of GRDC daily discharge, 1952–2004
GAUGE_RUNOFF = {"Kafue at Mpatamato (12,001 km²)": 241, "Kafue at Ndubeni (18,509 km²)": 226,
                "Kafue at Machiya Ferry (23,065 km²)": 199}


def annual(d, col):
    \"\"\"mm/yr from calendar-month means.\"\"\"
    return d.groupby(d.index.month)[col].mean().sum()


rows = {"median": bal} | {m: with_et_product(bal, m) for m in bal.et_km3_wide.columns}
summary = pd.DataFrame({k: {"months": len(b.closure()),
                            **{lab: annual(b.closure(), c) for c, lab in
                               [("P_mm", "P"), ("ET_mm", "ET"), ("dS_mm", "ΔS"), ("resid_mm", "P − ET − ΔS")]}}
                        for k, b in rows.items()}).T
summary["runoff ratio"] = summary["P − ET − ΔS"] / summary["P"]
summary.index.name = "ET source"
summary.to_csv(DATA_DIR / "annual_balance_by_product.csv")
display(summary.round({"months": 0, "P": 0, "ET": 0, "ΔS": 0, "P − ET − ΔS": 0, "runoff ratio": 2}))
print("Gauged runoff, upper Kafue (mm/yr):")
for k, v in GAUGE_RUNOFF.items():
    print(f"  {k:38s} {v}")

order = summary["P − ET − ΔS"].sort_values()
fig, ax = plt.subplots(figsize=(10, 4.5))
ax.barh(order.index, order, color=["#e6550d" if k == PLOT_ET else "0.6" for k in order.index])
lo, hi = min(GAUGE_RUNOFF.values()), max(GAUGE_RUNOFF.values())
ax.axvspan(lo, hi, color="#0570b0", alpha=0.25, label=f"Gauged runoff, upper Kafue ({lo}–{hi} mm/yr)")
ax.axvline(0, color="k", lw=0.8)
ax.set_xlabel("P − ET − ΔS (mm / year)")
ax.set_title(f"{DOMAIN_LABEL} — annual residual by ET source ({PLOT_ET} in orange)")
ax.legend(loc="lower right", fontsize="small")
ax.grid(True, axis="x", lw=0.2)
plt.tight_layout()
fig.savefig(FIG_DIR / "annual_residual_vs_runoff.png", dpi=160, bbox_inches="tight")
plt.show()
'''),
    ]
    write("mass_balance_grace_mingomba.ipynb", cells)


if __name__ == "__main__":
    BUILDERS = {"ne": build_1block_ne, "2east": build_2east, "dry": build_dry_control, "aral": build_aral,
                "mingomba": build_mingomba}
    for w in sys.argv[1:] or BUILDERS:
        BUILDERS[w]()
