"""Tests for the result-reporting helpers in src.gee_utils (no network: CLI and EE are faked)."""
import subprocess
from types import SimpleNamespace

import src.gee_utils as g


def _fake_run(stdout="", stderr="", returncode=0):
    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)
    return run


def test_list_bucket_folders_names_only(monkeypatch):
    listing = "gs://b/34s563/\ngs://b/34s5637598_20230913/\ngs://b/tile.cog.tif\n"
    monkeypatch.setattr(g.subprocess, "run", _fake_run(stdout=listing))
    assert g.list_bucket_folders("b", names_only=True) == ["34s563", "34s5637598_20230913"]
    # default still returns the raw lines
    assert g.list_bucket_folders("b") == listing.strip().split("\n")


def test_list_bucket_folders_names_only_empty_bucket(monkeypatch):
    monkeypatch.setattr(g.subprocess, "run", _fake_run(stdout=""))
    assert g.list_bucket_folders("b", names_only=True) == []


def test_upload_reports_task_id_on_success(monkeypatch):
    monkeypatch.setattr(g.subprocess, "run",
                        _fake_run(stdout="Started upload task with ID: ABC123\n"))
    res = g.upload_to_gee("gs://b/x.cog.tif", "projects/p/assets/f")
    assert res["ok"] is True
    assert res["returncode"] == 0
    assert res["task_id"] == "ABC123"


def test_upload_reports_failure(monkeypatch):
    monkeypatch.setattr(g.subprocess, "run",
                        _fake_run(stderr="Cannot overwrite asset", returncode=1))
    res = g.upload_to_gee("gs://b/x.cog.tif", "projects/p/assets/f")
    assert res["ok"] is False
    assert res["returncode"] == 1
    assert res["task_id"] is None


def test_upload_reports_missing_cli(monkeypatch):
    def run(cmd, **kwargs):
        raise FileNotFoundError("earthengine")
    monkeypatch.setattr(g.subprocess, "run", run)
    res = g.upload_to_gee("gs://b/x.cog.tif", "projects/p/assets/f")
    assert res["ok"] is False
    assert res["returncode"] is None


def _fake_ee(assets, get_asset=None, delete=None):
    data = SimpleNamespace(
        listAssets=lambda params: {"assets": assets},
        getAsset=get_asset or (lambda asset_id: {}),
        deleteAsset=delete or (lambda asset_id: None),
    )
    return SimpleNamespace(data=data)


def test_asset_sizes_uses_listing_then_getasset(monkeypatch):
    assets = [
        {"name": "p/a", "type": "IMAGE", "sizeBytes": str(2 * 1024 ** 2)},
        {"name": "p/b", "type": "IMAGE"},
        {"name": "p/c", "type": "FOLDER"},
    ]
    full = {"p/b": {"sizeBytes": "1048576"}, "p/c": {}}
    monkeypatch.setattr(g, "ee", _fake_ee(assets, get_asset=lambda i: full[i]))
    assert g.asset_sizes("p") == {"p/a": 2 * 1024 ** 2, "p/b": 1048576, "p/c": None}


def test_delete_all_subfolders_reports_failures(monkeypatch):
    assets = [
        {"name": "p/empty", "type": "FOLDER"},
        {"name": "p/full", "type": "FOLDER"},
        {"name": "p/img", "type": "IMAGE"},
    ]

    def delete(asset_id):
        if asset_id == "p/full":
            raise RuntimeError("folder not empty")

    monkeypatch.setattr(g, "ee", _fake_ee(assets, delete=delete))
    assert g.delete_all_subfolders("p") == {"deleted": ["p/empty"], "failed": ["p/full"]}
