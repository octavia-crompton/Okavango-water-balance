"""block_map: legend, fit-to-blocks and labels (folium only, no network)."""
import pytest

folium = pytest.importorskip("folium")
from shapely.geometry import box

from src.grace_blocks import (block_map, DOMAIN_COLOUR, PROXY_COLOUR, REF_COLOUR)


def _block(bid, lon0, lat0, lon1, lat1):
    return {"block_id": bid, "lon0": lon0, "lat0": lat0, "lon1": lon1, "lat1": lat1,
            "clon": (lon0 + lon1) / 2, "clat": (lat0 + lat1) / 2, "quadrant": "NE", "n_pixels": 36,
            "geometry": box(lon0, lat0, lon1, lat1)}


BLOCKS = [_block("B1", 20, -20, 23, -17), _block("B2", 23, -20, 26, -17), _block("B3", 40, 10, 43, 13)]


def test_legend_lists_each_role():
    m = block_map(BLOCKS, {DOMAIN_COLOUR: [BLOCKS[0]], PROXY_COLOUR: [BLOCKS[1]]},
                  legend={DOMAIN_COLOUR: "Domain: B1", PROXY_COLOUR: "Proxy: B2",
                          REF_COLOUR: "Some bbox"})
    html = m.get_root().render()
    assert "Domain: B1" in html and "Proxy: B2" in html and "Some bbox" in html


def test_fit_bounds_cover_highlighted_blocks_only():
    m = block_map(BLOCKS, {DOMAIN_COLOUR: [BLOCKS[0]], PROXY_COLOUR: [BLOCKS[1], None]})
    html = m.get_root().render()
    assert "fitBounds" in html
    assert "[[-20, 20], [-17, 26]]" in html.replace(".0", "")   # B1 ∪ B2, not the far-away B3


def test_fit_false_keeps_fixed_view():
    m = block_map(BLOCKS, {DOMAIN_COLOUR: [BLOCKS[0]]}, fit=False)
    assert "fitBounds" not in m.get_root().render()


def test_labels_use_dark_text():
    m = block_map(BLOCKS, {PROXY_COLOUR: [BLOCKS[1]]}, labels={"B2": "B2 (E)"})
    html = m.get_root().render()
    assert "B2 (E)" in html and "color:#222" in html
