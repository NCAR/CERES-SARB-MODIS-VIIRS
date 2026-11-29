#!/usr/bin/env python3
"""Plan or submit the NOAA-20 VIIRS CERES backfill in three-month batches."""

from __future__ import annotations

import argparse
import calendar
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

import yaml
from submit_ami_viirs_month import GRID_ENGINE, PROFILE, REPO, TEMPLATE, archive_gaps

from sarb_aod.batch import month_periods
from sarb_aod.config.loader import PROFILE_ENV, read_yaml, resolve_raw
from sarb_aod.config.schema import Period, RunConfig
from sarb_aod.errors import ConfigurationError
from sarb_aod.paths import output_path

START = date(2022, 4, 1)
THROUGH = date(2026, 5, 1)


def month_value(value: str) -> date:
    try:
        return date.fromisoformat(f"{value}-01")
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use YYYY-MM for a calendar month.") from error


def campaign_configs(start: date, through: date) -> list[tuple[RunConfig, dict[str, Any]]]:
    last = through.replace(day=calendar.monthrange(through.year, through.month)[1])
    months = month_periods(Period(start=start, end=last))
    raw = resolve_raw(TEMPLATE, profile=PROFILE)
    raw.pop("profile", None)
    raw["name"] = f"viirs_noaa20_db002_dt021_l2_{start:%Y%m}_{through:%Y%m}_f09_3hr_gls_rho05_ceres"
    configs = []
    for index in range(0, len(months), 3):
        group = months[index : index + 3]
        settings = {
            **raw,
            "period": {"start": group[0].start.isoformat(), "end": group[-1].end.isoformat()},
        }
        configs.append((RunConfig.model_validate(settings), settings))
    return configs


def report_archive(configs: list[tuple[RunConfig, dict[str, Any]]]) -> list[str]:
    gaps = []
    for index, (config, _) in enumerate(configs, 1):
        print(f"Checking archive for task {index:2d}", flush=True)
        missing = archive_gaps(config)
        for problem in missing:
            print(f"  {problem}", flush=True)
        gaps.extend(missing)
    print(f"Archive check found {len(gaps)} days with missing or inaccessible inputs.", flush=True)
    return gaps


def scheduler_environment(settings: str) -> dict[str, str]:
    if shutil.which("qsub") is not None:
        return os.environ.copy()
    result = subprocess.run(
        ["/bin/bash", "-c", 'source "$1" >/dev/null && env -0', "bash", settings],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise ConfigurationError(
            f"Could not initialize Grid Engine from {settings} ({result.stderr.strip()})"
        )
    environment = dict(entry.split("=", 1) for entry in result.stdout.split("\0") if entry)
    if shutil.which("qsub", path=environment.get("PATH")) is None:
        raise ConfigurationError(f"qsub is unavailable after sourcing {settings}")
    return environment


def record_submission(path: Path, record: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def submit(configs: list[tuple[RunConfig, dict[str, Any]]], prefix: Path) -> int:
    first, _ = configs[0]
    last, _ = configs[-1]
    log_root = first.paths.data_root / "logs" / first.name
    log_root.mkdir(parents=True, exist_ok=True)
    receipt = log_root / "submission.json"
    with (log_root / ".submit.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if receipt.is_file():
            previous = json.loads(receipt.read_text())
            if previous["state"] != "rejected":
                print(f"Skipped {shlex.join(previous['command'])}", flush=True)
                if previous.get("job_id"):
                    print(
                        f"Array already submitted as {previous['job_id']}. See {receipt}",
                        flush=True,
                    )
                    return 0
                print(
                    f"Submission outcome unconfirmed. Check Grid Engine and {receipt}",
                    file=sys.stderr,
                )
                return 1

        scheduler = read_yaml(GRID_ENGINE)
        environment = scheduler_environment(scheduler["settings"])
        gaps = report_archive(configs)
        planned_days = (last.period.end - first.period.start).days + 1
        if len(gaps) == planned_days:
            raise ConfigurationError("Every requested day has an archive gap.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        log_dir = Path(tempfile.mkdtemp(prefix=f"submit-{stamp}-", dir=log_root))
        if gaps:
            (log_dir / "archive-gaps.txt").write_text("\n".join(gaps) + "\n", encoding="utf-8")
        run_files = []
        for index, (_, settings) in enumerate(configs, 1):
            run_file = log_dir / f"batch-{index:02d}.yaml"
            run_file.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")
            run_files.append(run_file)
        manifest = log_dir / "manifest.txt"
        manifest.write_text("".join(f"{path}\n" for path in run_files), encoding="utf-8")
        command = [
            "qsub",
            "-terse",
            "-q",
            scheduler["queue"],
            "-N",
            f"noaa20_{first.period.start:%Y%m}_{last.period.end:%Y%m}",
            "-t",
            f"1-{len(configs)}",
            "-tc",
            "4",
            "-o",
            str(log_dir),
            "-v",
            f"SARB_AOD_REPO={REPO},SARB_AOD_ENV={prefix},{PROFILE_ENV}=",
            str(REPO / "scripts/ami_grid_years.sh"),
            str(manifest),
        ]
        record: dict[str, Any] = {"state": "submitting", "command": command, "logs": str(log_dir)}
        record_submission(receipt, record)
        print(f"Logs and batch configurations {log_dir}", flush=True)
        print(shlex.join(command), flush=True)
        try:
            result = subprocess.run(
                command, cwd=REPO, env=environment, check=False, capture_output=True, text=True
            )
        except OSError:
            record["state"] = "rejected"
            record_submission(receipt, record)
            raise
        diagnostics = result.stdout + result.stderr
        (log_dir / "qsub.log").write_text(diagnostics, encoding="utf-8")
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        matches = re.findall(r"(?m)^([0-9]+)(?:\.[0-9]+-[0-9]+:[0-9]+)?\s*$", result.stdout)
        if result.returncode == 0 and len(matches) == 1:
            record.update(state="submitted", job_id=matches[0])
        elif result.returncode and "Job was rejected because" in diagnostics:
            record["state"] = "rejected"
        else:
            record["state"] = "unconfirmed"
        record_submission(receipt, record)
        if record["state"] != "submitted":
            print(
                f"Grid Engine submission {record['state']}. See {log_dir / 'qsub.log'}",
                file=sys.stderr,
            )
            return 1
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--start", type=month_value, default=START, help="First month (default 2022-04)"
    )
    parser.add_argument(
        "--through", type=month_value, default=THROUGH, help="Last month (default 2026-05)"
    )
    parser.add_argument(
        "--check-archive", action="store_true", help="Check archive metadata during a dry run"
    )
    parser.add_argument("--submit", action="store_true", help="Submit the array to Grid Engine")
    args = parser.parse_args(argv)
    if args.through < args.start:
        parser.error("--through must be on or after --start")
    try:
        configs = campaign_configs(args.start, args.through)
        days = 0
        for index, (config, _) in enumerate(configs, 1):
            period = config.period
            count = (period.end - period.start).days + 1
            days += count
            print(f"Task {index:2d}  {period.start} through {period.end}  {count} days", flush=True)
        first, _ = configs[0]
        print(
            f"{len(configs)} serial array tasks, up to four at once. "
            f"{days:,} days and {days * first.grid.times_per_day:,} expected files.",
            flush=True,
        )
        print(
            f"First output {output_path(first, datetime.combine(args.start, time()))}", flush=True
        )
        if not args.submit:
            if args.check_archive:
                report_archive(configs)
            return 0
        prefix = Path(os.environ.get("SARB_AOD_ENV", sys.prefix)).expanduser().resolve()
        if any(not os.access(prefix / "bin" / name, os.X_OK) for name in ("python", "sarb-aod")):
            parser.error("Use the sarb-aod environment's Python to launch this script.")
        return submit(configs, prefix)
    except (ConfigurationError, OSError, ValueError) as error:
        print(f"VIIRS backfill failed ({error})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
