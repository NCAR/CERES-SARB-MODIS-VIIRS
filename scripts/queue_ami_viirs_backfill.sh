#!/bin/bash
# Run the backfill launcher from any AMI login shell.
set -euo pipefail

script_dir=$(dirname -- "${BASH_SOURCE[0]}")
export SARB_AOD_ENV=${SARB_AOD_ENV:-"$HOME/miniforge3/envs/sarb-aod"}
exec "$SARB_AOD_ENV/bin/python" "$script_dir/submit_ami_viirs_backfill.py" "$@"
