"""Serialize the requested CERES backfill and submit its array once."""

import importlib
import json
import runpy
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from sarb_aod.config.loader import PROFILE_DIR_ENV, load_config, read_yaml
from sarb_aod.paths import output_path
from sarb_aod.pipeline import processing_sha256

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/submit_ami_viirs_backfill.py"


def test_backfill_dates_and_ceres_processing(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    script = runpy.run_path(str(SCRIPT))
    configs = [
        config for config, _ in script["campaign_configs"](script["START"], script["THROUGH"])
    ]
    assert len(configs) == 17
    days = [day for config in configs for day in config.period.days()]
    assert days == [date(2022, 4, 1) + timedelta(days=offset) for offset in range(1522)]
    assert (configs[-1].period.start, configs[-1].period.end) == (
        date(2026, 4, 1),
        date(2026, 5, 31),
    )
    assert all(config.grid.times_per_day == 8 for config in configs)
    assert all(config.grid.missing_products == "error" for config in configs)
    assert all(config.grid.streams["noaa20_dt"].collection == "2.1" for config in configs)
    assert all(config.grid.streams["noaa20_db"].collection == "2" for config in configs)
    assert all(config.paths.archive_read_only for config in configs)
    june_recipe = load_config(script["TEMPLATE"])
    assert {processing_sha256(config) for config in configs} == {processing_sha256(june_recipe)}
    assert output_path(configs[0], datetime(2022, 4, 1)) == Path(
        "/CERES/sarb/dfillmor/VIIRS/2022/04/01/CER_AOD-3hr-f09_VIIRS-NOAA20.20220401.00000.nc"
    )


def test_backfill_submission_saves_the_manifest_and_job_id(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    name = "ami-viirs-noaa20-ceres.yaml"
    profile = read_yaml(ROOT / "config/profiles" / name)
    profile["paths"]["data_root"] = str(tmp_path / "products")
    (profiles / name).write_text(yaml.safe_dump(profile))
    monkeypatch.setenv(PROFILE_DIR_ENV, str(profiles))
    prefix = tmp_path / "env"
    (prefix / "bin").mkdir(parents=True)
    for executable in ("python", "sarb-aod"):
        (prefix / "bin" / executable).touch(mode=0o755)
    monkeypatch.setenv("SARB_AOD_ENV", str(prefix))
    monkeypatch.setattr(
        shutil, "which", lambda name, path=None: "/scheduler/bin/qsub" if path else None
    )
    monthly = importlib.import_module("submit_ami_viirs_month")
    gap = "2024-12-12: no Deep Blue granules"
    monkeypatch.setattr(
        monthly,
        "archive_gaps",
        lambda config: [gap] if date(2024, 12, 12) in config.period.days() else [],
    )
    calls = []
    setup_calls = []

    def submit(command, *, cwd=None, env=None, check, capture_output, text):
        assert capture_output and text and not check
        if command[0] == "/bin/bash":
            assert command[4] == read_yaml(ROOT / "config/ami_grid_engine.yaml")["settings"]
            setup_calls.append(command)
            if len(setup_calls) == 1:
                return subprocess.CompletedProcess(
                    command, 1, "", "settings temporarily unavailable"
                )
            return subprocess.CompletedProcess(command, 0, "PATH=/scheduler/bin\0", "")
        assert cwd == ROOT
        assert env == {"PATH": "/scheduler/bin"}
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "98765.1-17:1\n", "")

    monkeypatch.setattr(subprocess, "run", submit)
    main = runpy.run_path(str(SCRIPT))["main"]
    assert main([]) == 0
    assert main(["--check-archive"]) == 0
    assert not calls and not setup_calls
    assert not (tmp_path / "products").exists()
    assert main(["--submit"]) == 1
    assert not list((tmp_path / "products").rglob("submission.json"))
    assert main(["--submit"]) == 0
    assert main(["--submit"]) == 0
    assert len(setup_calls) == 2
    assert len(calls) == 1
    command = calls[0]
    assert command[:5] == ["qsub", "-terse", "-q", "scf.q", "-N"]
    assert command[5:10] == ["noaa20_202204_202605", "-t", "1-17", "-tc", "4"]
    assert command[-2] == str(ROOT / "scripts/ami_grid_years.sh")
    manifest = Path(command[-1])
    assert manifest.parent == Path(command[command.index("-o") + 1])
    configs = [load_config(path) for path in manifest.read_text().splitlines()]
    assert (configs[0].period.start, configs[-1].period.end) == (
        date(2022, 4, 1),
        date(2026, 5, 31),
    )
    assert len(configs) == 17
    receipt = json.loads((manifest.parent.parent / "submission.json").read_text())
    assert receipt["job_id"] == "98765"
    assert receipt["state"] == "submitted"
    assert (manifest.parent / "archive-gaps.txt").read_text().splitlines() == [gap]
    assert "Array already submitted as 98765" in capsys.readouterr().out
