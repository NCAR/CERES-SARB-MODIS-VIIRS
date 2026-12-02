#!/usr/bin/env python3
"""Check the published NOAA-20 VIIRS files for the default AMI backfill."""

from calendar import monthrange
from pathlib import Path
from stat import S_ISREG

from submit_ami_viirs_backfill import START, THROUGH
from submit_ami_viirs_month import PROFILE, TEMPLATE

from sarb_aod.config.loader import load_config
from sarb_aod.config.schema import Period
from sarb_aod.output_names import output_stem
from sarb_aod.paths import output_path
from sarb_aod.windows import window_bounds


def is_published(path: Path) -> bool:
    try:
        info = path.stat()
    except FileNotFoundError:
        return False
    return S_ISREG(info.st_mode) and info.st_size > 0


def main() -> int:
    config = load_config(TEMPLATE, profile=PROFILE)
    output = config.output.model_copy(update={"stem": output_stem(config)})
    config = config.model_copy(update={"output": output})
    last = THROUGH.replace(day=monthrange(THROUGH.year, THROUGH.month)[1])
    period = Period(start=START, end=last)
    per_day = config.grid.times_per_day
    expected = ((last - START).days + 1) * per_day
    found = missing_days = 0

    print(f"NOAA-20 VIIRS output {START} through {last}", flush=True)
    for day in period.days():
        count = sum(
            is_published(output_path(config, window_bounds(day, window)[0]))
            for window in range(per_day)
        )
        found += count
        if count < per_day:
            missing_days += 1
            if missing_days <= 10:
                print(f"{day}  {count}/{per_day} files")
    if missing_days > 10:
        print(f"{missing_days - 10:,} more days with missing files")

    print(f"{found:,}/{expected:,} expected files present")
    return 0 if found == expected else 1


if __name__ == "__main__":
    raise SystemExit(main())
