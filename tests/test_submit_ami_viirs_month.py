"""Calendar month submission leaves a self-contained CERES-format configuration."""

import runpy
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest
import yaml

from sarb_aod.config.loader import PROFILE_DIR_ENV, PROFILE_ENV, load_config, read_yaml
from sarb_aod.paths import cam_namelist, output_path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/submit_ami_viirs_month.py"
PROFILE = "ami-viirs-noaa20-ceres.yaml"


@pytest.fixture
def viirs_ami(tmp_path, monkeypatch):
    profile_dir = tmp_path / "profiles"
    profile_dir.mkdir()
    profile = read_yaml(ROOT / "config/profiles" / PROFILE)
    profile["paths"]["data_root"] = "${TEST_VIIRS_DATA_ROOT}"
    archive = tmp_path / "archive"
    profile["paths"]["granule_dir"] = str(archive / "{file_token}/{year}/{doy}")
    (profile_dir / PROFILE).write_text(yaml.safe_dump(profile))
    env_bin = tmp_path / "env/bin"
    env_bin.mkdir(parents=True)
    for name in ("sarb-aod", "python"):
        binary = env_bin / name
        binary.touch(mode=0o755)
    monkeypatch.setenv(PROFILE_DIR_ENV, str(profile_dir))
    monkeypatch.setenv("SARB_AOD_ENV", str(env_bin.parent))
    monkeypatch.setenv(PROFILE_ENV, "unrelated-profile")
    monkeypatch.setenv("TEST_VIIRS_DATA_ROOT", str(tmp_path / "products"))
    return archive


@pytest.mark.parametrize(
    ("argv", "start", "end", "qsub_available"),
    [
        ([], date(2026, 6, 1), date(2026, 6, 30), False),
        (["2026", "07"], date(2026, 7, 1), date(2026, 7, 31), True),
        (["2024", "2"], date(2024, 2, 1), date(2024, 2, 29), False),
    ],
)
def test_viirs_month_submission(tmp_path, monkeypatch, viirs_ami, argv, start, end, qsub_available):
    for day_number in range(1, end.day + 1):
        day = start.replace(day=day_number)
        for algorithm, token in (("DB", "002"), ("DT", "021")):
            directory = viirs_ami / token / f"{day:%Y/%j}"
            directory.mkdir(parents=True)
            (directory / f"AER{algorithm}_L2_VIIRS_NOAA20.A{day:%Y%j}.0000.{token}.123.nc").touch()

    commands = []

    def submit(command, *, cwd, check):
        assert cwd == ROOT
        assert not check
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(shutil, "which", lambda name: "/bin/qsub" if qsub_available else None)
    monkeypatch.setattr(subprocess, "run", submit)
    assert runpy.run_path(str(SCRIPT))["main"](argv) == 0
    assert len(commands) == 1
    command = commands[0]
    if not qsub_available:
        assert command[0] == "/bin/bash"
        assert command[4] == read_yaml(ROOT / "config/ami_grid_engine.yaml")["settings"]
        command = command[5:]
    assert command[:5] == ["qsub", "-terse", "-q", "scf.q", "-N"]
    assert command[5:10] == [f"noaa20_{start:%Y%m}", "-t", f"1-{end.day}", "-tc", "4"]
    assert command[-2] == str(ROOT / "scripts/ami_grid.sh")
    config_file = Path(command[-1])
    assert config_file.parent == Path(command[command.index("-o") + 1])

    environment = dict(item.split("=", 1) for item in command[command.index("-v") + 1].split(","))
    assert environment[PROFILE_ENV] == ""
    monkeypatch.setenv(PROFILE_ENV, environment[PROFILE_ENV])
    monkeypatch.delenv("TEST_VIIRS_DATA_ROOT")
    monkeypatch.delenv(PROFILE_DIR_ENV)
    config = load_config(config_file)
    assert (config.period.start, config.period.end) == (start, end)
    assert config.paths.archive_read_only
    assert config.grid.streams["noaa20_dt"].collection == "2.1"
    assert config.grid.streams["noaa20_db"].collection == "2"
    assert config.stage.products["AERDT_L2_VIIRS_NOAA20"] == ["2.1"]
    assert config.output.naming == "ceres"
    assert config.output.stem == "auto"
    expected = f"viirs_noaa20_db002_dt021_l2_{start:%Y%m}_f09_3hr_gls_rho05_ceres"
    assert config.name == expected
    first = output_path(config, datetime(start.year, start.month, 1))
    assert first.name == f"CER_AOD-3hr-f09_VIIRS-NOAA20.{start:%Y%m%d}.00000.nc"
    assert first.parent == Path(f"/CERES/sarb/dfillmor/VIIRS/{start:%Y/%m/%d}")
    assert config_file.parent.parent == tmp_path / "products/logs" / expected
    assert cam_namelist(config) == {
        "aod_obs_path": "/CERES/sarb/dfillmor/VIIRS/",
        "aod_obs_template": "%y/%m/%d/CER_AOD-3hr-f09_VIIRS-NOAA20.%y%m%d.%s.nc",
    }


def test_viirs_missing_archive_prevents_submission(monkeypatch, capsys, viirs_ami):
    def submit(*args, **kwargs):
        pytest.fail("qsub must not run with incomplete archive coverage")

    monkeypatch.setattr(subprocess, "run", submit)
    assert runpy.run_path(str(SCRIPT))["main"]([]) == 1
    error = capsys.readouterr().err
    assert "Archive preflight failed on 30 days" in error
    assert "2026-06-01" in error
    assert "2026-06-30" in error


def test_invalid_month_does_not_submit():
    with pytest.raises(SystemExit, match="2"):
        runpy.run_path(str(SCRIPT))["main"](["2026", "13"])
