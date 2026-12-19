"""Registry behaviour of src.figures (no figures written outside tmp_path)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import src.figures as F


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "FIGURES_DIR", tmp_path)
    monkeypatch.setattr(F, "REGISTRY_FILE", tmp_path / "registry.txt")
    return tmp_path / "registry.txt"


def _entries(path):
    return [l for l in path.read_text().splitlines() if l and not l.startswith("#")]


def test_saving_again_replaces_the_entry(registry):
    fig, ax = plt.subplots()
    F.save_figure(fig, "a/one.png", source="nb.ipynb", description="first")
    F.save_figure(fig, "a/two.png", source="nb.ipynb")
    F.save_figure(fig, "a/one.png", source="nb.ipynb", description="second")
    plt.close(fig)
    lines = _entries(registry)
    assert [F._entry_name(l) for l in lines] == ["a/two.png", "a/one.png"]
    assert lines[-1].endswith("second")


def test_compact_keeps_latest_per_figure(registry):
    registry.write_text("# header\n"
                        "t1 | x.png | 150 dpi | 1 bytes | /var/T/ipykernel_1/1.py | old\n"
                        "t2 | y.png | 150 dpi | 1 bytes | nb.ipynb | y\n"
                        "t3 | x.png | 150 dpi | 1 bytes | nb.ipynb | new\n")
    assert F.compact_registry() == 1
    lines = registry.read_text().splitlines()
    assert lines[0] == "# header"
    assert [l.split(" | ")[0] for l in lines[1:]] == ["t2", "t3"]


def test_kernel_temp_files_are_not_reported_as_source(monkeypatch):
    monkeypatch.setenv("JPY_SESSION_NAME", "/proj/notebooks/demo.ipynb")
    assert F._is_kernel_temp_file("/var/folders/j3/T/ipykernel_60231/656710598.py")
    assert not F._is_kernel_temp_file("/proj/scripts/make_fig.py")


def test_relative_ignores_case_of_project_root():
    from pathlib import Path
    swapped_root = str(F.PROJECT_ROOT).swapcase()
    if not Path(swapped_root).exists():
        pytest.skip("case-sensitive filesystem")
    assert F._relative(swapped_root + "/notebooks/demo.ipynb") == "notebooks/demo.ipynb"
