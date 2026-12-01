"""Serialize the requested CERES backfill and submit its array once."""

import json
import os
import pwd
import runpy
import shlex
import shutil
import subprocess
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from netCDF4 import Dataset
from test_collocate import aero, batch
from test_submit_ami_viirs_month import viirs_ami

from sarb_aod import pipeline
from sarb_aod.batch import grid_months
from sarb_aod.config.loader import PROFILE_ENV, load_config, read_yaml
from sarb_aod.config.schema import RunConfig
from sarb_aod.evaluation import collocate
from sarb_aod.paths import output_path
from sarb_aod.pipeline import processing_sha256

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/submit_ami_viirs_backfill.py"
DT = "AERDT_L2_VIIRS_NOAA20"
DB = "AERDB_L2_VIIRS_NOAA20"


def archive_file(archive, day, product, token):
    directory = archive / token / f"{day:%Y/%j}"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{product}.A{day:%Y%j}.0000.{token}.123.nc"
    path.touch()
    return path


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


def test_queue_status_uses_configured_grid_engine(tmp_path, monkeypatch):
    checkout = tmp_path / "checkout"
    scripts = checkout / "scripts"
    scripts.mkdir(parents=True)
    for filename in ("queue_ami_viirs_backfill.sh", SCRIPT.name, "submit_ami_viirs_month.py"):
        shutil.copy2(SCRIPT.with_name(filename), scripts)
    scheduler = checkout / "config/ami_grid_engine.yaml"
    scheduler.parent.mkdir()

    old_scheduler = tmp_path / "legacy"
    old_scheduler.mkdir()
    old_qstat = old_scheduler / "qstat"
    old_qstat.write_text("#!/bin/bash\nexit 73\n")
    old_qstat.chmod(0o755)
    monkeypatch.setenv("PATH", f"{old_scheduler}:/usr/bin:/bin")
    monkeypatch.setenv("LOGNAME", "different-account")
    monkeypatch.setenv("SHELLOPTS", "nounset")
    monkeypatch.delenv("MANPATH", raising=False)
    monkeypatch.setenv("SARB_AOD_ENV", sys.prefix)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join((str(tmp_path), str(ROOT))))
    (tmp_path / "numba.py").write_text('raise RuntimeError("Status must work without Numba")\n')

    altair = tmp_path / "altair"
    qstat = altair / "bin/qstat"
    qstat.parent.mkdir(parents=True)
    qstat.write_text('#!/bin/bash\nprintf "%s\\n" "$@" "$MANPATH"\nexit 3\n')
    qstat.chmod(0o755)
    settings = tmp_path / "settings.sh"
    settings.write_text(
        f"export SGE_ROOT={shlex.quote(str(altair))}\n"
        'export PATH="$SGE_ROOT/bin:$PATH"\n'
        'export MANPATH="/ami/man:$MANPATH"\n'
    )
    scheduler.write_text(f"settings: {settings}\n")
    command = [str(scripts / "queue_ami_viirs_backfill.sh"), "--status"]
    result = subprocess.run(command, cwd=tmp_path, text=True, capture_output=True, check=False)
    assert result.returncode == 3, result.stderr
    assert result.stdout.splitlines() == ["-u", pwd.getpwuid(os.getuid()).pw_name, "/ami/man:"]

    qstat.rename(qstat.with_name("qstat-disabled"))
    result = subprocess.run(command, cwd=tmp_path, text=True, capture_output=True, check=False)
    assert result.returncode == 1
    assert "qstat is unavailable in the Grid Engine installation" in result.stderr


def test_backfill_submission_saves_the_manifest_and_job_id(
    tmp_path, monkeypatch, capsys, viirs_ami
):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    no_db = date(2024, 12, 12)
    no_dt = date(2025, 3, 31)
    for offset in range(1522):
        day = date(2022, 4, 1) + timedelta(days=offset)
        if day != no_db:
            archive_file(viirs_ami, day, DB, "002")
        if day != no_dt:
            archive_file(viirs_ami, day, DT, "002")
        if day >= date(2026, 5, 1):
            archive_file(viirs_ami, day, DT, "021")
    archive_file(viirs_ami, date(2022, 4, 1), DB, "021")

    monkeypatch.setattr(
        shutil, "which", lambda name, path=None: "/scheduler/bin/qsub" if path else None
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
            return subprocess.CompletedProcess(
                command, 0, "PATH=/scheduler/bin\0SGE_ROOT=/scheduler\0", ""
            )
        assert cwd == ROOT
        assert env == {"PATH": "/scheduler/bin", "SGE_ROOT": "/scheduler"}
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
    assert command[:5] == [
        str(Path("/scheduler/bin/qsub").resolve()),
        "-terse",
        "-q",
        "scf.q",
        "-N",
    ]
    assert command[5:10] == ["noaa20_202204_202605", "-t", "1-17", "-tc", "4"]
    assert command[-2] == str(ROOT / "scripts/ami_grid_years.sh")
    manifest = Path(command[-1])
    assert manifest.parent == Path(command[command.index("-o") + 1])
    monkeypatch.setenv(PROFILE_ENV, "")
    batches = [Path(path) for path in manifest.read_text().splitlines()]
    configs = [load_config(path) for path in batches]
    assert (configs[0].period.start, configs[-1].period.end) == (
        date(2022, 4, 1),
        date(2026, 5, 31),
    )
    assert len(configs) == 17
    assert configs[0].grid.collection_overrides[DT][date(2022, 4, 1)] == "2"
    assert configs[-1].grid.collection_overrides[DT][date(2026, 4, 30)] == "2"
    assert configs[-1].grid.collection_overrides[DT][date(2026, 5, 1)] == "2.1"
    assert sum(len(config.grid.collection_overrides.get(DT, {})) for config in configs) == 1521
    receipt = json.loads((manifest.parent.parent / "submission.json").read_text())
    assert receipt["job_id"] == "98765"
    assert receipt["state"] == "submitted"
    gaps = (manifest.parent / "archive-gaps.txt").read_text().splitlines()
    assert [gap[:10] for gap in gaps] == [str(no_db), str(no_dt)]
    assert DB in gaps[0]
    assert f"{DT} 2.1" in gaps[1] and f"{DT} 2 " in gaps[1]
    report = capsys.readouterr().out
    assert "021 on 31 days, 002 on 1,490 days" in report
    assert "Array already submitted as 98765" in report
    # A retry can resolve a repaired date and keep choices already recorded.
    archive_file(viirs_ami, no_dt, DT, "002")
    previously_selected = no_dt - timedelta(days=1)
    archive_file(viirs_ami, previously_selected, DT, "021")
    retry = next(path for config, path in zip(configs, batches) if no_dt in config.period.days())
    assert main(["--refresh-batch", str(retry)]) == 0
    refreshed = load_config(retry)
    assert refreshed.grid.collection_overrides[DT][no_dt] == "2"
    assert refreshed.grid.collection_overrides[DT][previously_selected] == "2"
    assert len(calls) == 1


def test_mixed_collection_batch_reuses_matching_days_and_summarizes(
    tmp_path, monkeypatch, viirs_ami
):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    script = runpy.run_path(str(SCRIPT))
    first, second = date(2026, 5, 1), date(2026, 5, 2)
    _, raw = script["campaign_configs"](first, first)[0]
    raw["period"]["end"] = second.isoformat()
    raw["paths"]["output"] = str(tmp_path / "{day}/{stem}.{yyyymmdd}.{sssss}.nc")
    base = RunConfig.model_validate(raw)

    for day in (first, second):
        archive_file(viirs_ami, day, DB, "002")
        archive_file(viirs_ami, day, DT, "002")
        dt021 = archive_file(viirs_ami, day, DT, "021")

    reads = []

    def read(path, recipes, **kwargs):
        (recipe,) = recipes
        reads.append((path, recipe.collection))
        day = datetime.strptime(path.name.split(".")[1][1:], "%Y%j").date()
        pixels = batch([0.2] * 3, time=f"{day}T00:00:00Z")
        return {recipe.stream_id: replace(pixels, stream_id=recipe.stream_id)}

    monkeypatch.setattr(pipeline, "read_granule", read)
    original = list(grid_months(base))[0]
    assert original.passed and original.processed_days == 2
    dt021.unlink()
    [settings], gaps = script["report_archive"]([(base, raw)])
    assert not gaps
    config = RunConfig.model_validate(settings)

    reads.clear()
    mixed = list(grid_months(config))[0]
    assert mixed.passed and mixed.summary_path.is_file()
    assert mixed.resumed_days == mixed.processed_days == 1
    assert [(path.name.split(".")[0], collection) for path, collection in reads] == [
        (DT, "2"),
        (DB, "2"),
    ]
    for day, collection in zip(mixed.days, ["2.1", "2"], strict=True):
        with Dataset(day.files[0]) as dataset:
            assert json.loads(dataset.product_collections) == {DT: collection, DB: "2"}
    assert list(grid_months(config))[0].resumed_days == 2

    def observations(_, day):
        rows = aero([f"{day}T00:00:00Z", f"{day}T00:01:00Z"], [0.1, 0.3])
        return rows if day in (first, second) else rows.iloc[:0]

    monkeypatch.setattr(collocate, "read_cached_day", observations)
    monkeypatch.setattr(collocate, "read_granule", read)
    l2 = collocate.build_matchups(config, level="l2", output_dir=tmp_path)
    assert l2.frame.query("stream == 'noaa20_dt'").collection.tolist() == ["2.1", "2"]
    for pairing in ("default", "daily"):
        grid = collocate.build_matchups(config, level="grid", pairing=pairing, output_dir=tmp_path)
        assert [json.loads(value)["noaa20_dt"] for value in grid.frame.collection] == ["2.1", "2"]
