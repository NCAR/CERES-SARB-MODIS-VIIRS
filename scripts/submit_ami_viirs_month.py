#!/usr/bin/env python3
"""Submit one month of NOAA-20 VIIRS AOD gridding on AMI."""

from __future__ import annotations

import argparse
import calendar
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, time, timezone
from pathlib import Path

import yaml

from sarb_aod.config.loader import PROFILE_ENV, read_yaml, resolve_raw
from sarb_aod.config.schema import RunConfig
from sarb_aod.errors import ConfigurationError
from sarb_aod.paths import output_path

REPO = Path(__file__).resolve().parents[1]
PROFILE = "ami-viirs-noaa20-ceres"
TEMPLATE = REPO / "config/runs/viirs_noaa20_db002_dt021_l2_202609_f09_3hr_gls_rho05_ceres.yaml"
GRID_ENGINE = REPO / "config/ami_grid_engine.yaml"


def archive_gaps(config: RunConfig) -> list[str]:
    """Check the same daily granule coverage that the gridding workers require."""
    from sarb_aod.pipeline import discover_granules, stream_recipes

    recipes = stream_recipes(config)
    gaps = []
    for day in config.period.days():
        try:
            discover_granules(config, day, recipes)
        except (OSError, ValueError) as error:
            gaps.append(f"{day}: {error}")
    return gaps


def check_archive(config: RunConfig) -> None:
    gaps = archive_gaps(config)
    if gaps:
        raise ConfigurationError(
            f"Archive preflight failed on {len(gaps)} days:\n" + "\n".join(gaps)
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, nargs="?", default=2026, help="UTC year (default: 2026)")
    parser.add_argument("month", type=int, nargs="?", default=6, help="UTC month (default: 6)")
    args = parser.parse_args(argv)
    try:
        first = date(args.year, args.month, 1)
    except ValueError as error:
        parser.error(str(error))
    days = calendar.monthrange(first.year, first.month)[1]
    last = first.replace(day=days)
    prefix = Path(os.environ.get("SARB_AOD_ENV", sys.prefix)).expanduser().resolve()
    if any(not os.access(prefix / "bin" / name, os.X_OK) for name in ("python", "sarb-aod")):
        parser.error("Use the sarb-aod environment's Python to launch this script.")

    try:
        raw = resolve_raw(TEMPLATE, profile=PROFILE)
        raw.pop("profile", None)
        raw["period"] = {"start": first.isoformat(), "end": last.isoformat()}
        config = RunConfig.model_validate(raw)
        catalog = config.load_catalog()
        db = config.grid.streams["noaa20_db"]
        dt = config.grid.streams["noaa20_dt"]
        db_token = catalog.collection(db.product, db.collection).file_token
        dt_token = catalog.collection(dt.product, dt.collection).file_token
        run_name = f"viirs_noaa20_db{db_token}_dt{dt_token}_l2_{first:%Y%m}_f09_3hr_gls_rho05_ceres"
        raw["name"] = run_name
        config = config.model_copy(update={"name": run_name})
        scheduler = read_yaml(GRID_ENGINE)

        print(f"Checking NOAA-20 archive coverage for {first} through {last}", flush=True)
        check_archive(config)
        log_root = config.paths.data_root / "logs" / run_name
        log_root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        log_dir = Path(tempfile.mkdtemp(prefix=f"submit-{stamp}-", dir=log_root))
        run_file = log_dir / f"{run_name}.yaml"
        run_file.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

        command = [
            "qsub",
            "-terse",
            "-q",
            scheduler["queue"],
            "-N",
            f"noaa20_{first:%Y%m}",
            "-t",
            f"1-{days}",
            "-tc",
            "4",
            "-o",
            str(log_dir),
            "-v",
            f"SARB_AOD_REPO={REPO},SARB_AOD_ENV={prefix},{PROFILE_ENV}=",
            str(REPO / "scripts/ami_grid.sh"),
            str(run_file),
        ]
        if shutil.which("qsub") is None:
            command = [
                "/bin/bash",
                "-c",
                'source "$1" && shift && exec "$@"',
                "bash",
                scheduler["settings"],
                *command,
            ]
        print(f"First CAM7 file {output_path(config, datetime.combine(first, time()))}", flush=True)
        print(f"Logs and run configuration {log_dir}", flush=True)
        print(shlex.join(command), flush=True)
        return subprocess.run(command, cwd=REPO, check=False).returncode
    except (ConfigurationError, OSError, ValueError) as error:
        print(f"VIIRS submission failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
