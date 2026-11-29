# Configuration naming and deployment

Track all production run and machine-profile YAML files in this repository.
Run filenames describe processing, not the machine:

```text
<sensors>_<collections>_l2_<YYYYMM>_<grid>_<cadence>_<weighting>.yaml
modis_c7_l2_200807_f09_3hr_gls_rho05.yaml
viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05.yaml
```

The filename stem is the run ID and output-directory name. A smoke test uses
the same YAML with `grid --day YYYY-MM-DD`; it does not need a duplicate config.
Existing C6.1/VIIRS campaign names remain stable so their recorded provenance
and output paths continue to work. Name future collection/version comparisons
explicitly; mixed-sensor runs must identify each selected collection in the
config and distinguish alternatives in the run name.

Profiles describe machine paths and input layout. `ami-modis-c7` reads the
existing AMI C7 archive and writes beneath `/CERES/sarb/dfillmor/MODIS_VIIRS`:

```text
grids/<run>/YYYY/MM/DD/MODIS_VIIRS_AOD_3hr_f09.YYYYMMDD.SSSSS.nc
summaries/<run>/summary_YYYYMMDD_YYYYMMDD.tsv
summaries/<run>/summary_YYYYMMDD_YYYYMMDD.metrics.json
evaluation/<run>/
plots/<run>/
logs/<run>/
```

The March 2000–March 2022 CERES-format MODIS campaign selects
`ami-modis-c7-ceres`. Since November 14, 2026, its NetCDF output template is:

```text
/CERES/sarb/dfillmor/MODIS/{year}/{month}/{day}/{stem}.{yyyymmdd}.{sssss}.nc
```

Its summaries, logs, evaluation and plots retain their locations under
`/CERES/sarb/dfillmor/MODIS_VIIRS`; the profile's `data_root` continues to name
that support-product tree. The original `ami-modis-c7` profile still describes
historical runs. See the [completion and relocation record](../docs/AMI_MODIS_C7_CERES_REPROCESSING.md).

The top-level directory is general; the current AOD-specific filename stem
continues to identify the current CAM product. Additional future quantities
can define their own contracts. Source archive files are not copied into this
tree or changed. `stage` is disabled by `archive_read_only: true`; `grid`
discovers archive inputs directly using the configured basename filter. Staging
`audit` checks download manifests and is not an inventory of the AMI archive.

The NOAA-20-only `ami-viirs-noaa20` profile maps that platform to the archive's
`J1/{file_token}/{year}/{doy}` directories. Its September run explicitly uses
Collection 002 for both DT (product v2.0.1) and DB (v2.0.0). Do not use this
profile for SNPP or MODIS. September Collection 021 aerosol files were absent
from AMI at the 2026-10-11 inventory; the laptop baseline still uses DT 021.

The NOAA-20 publication run and monthly launcher use `ami-viirs-noaa20-ceres`.
This profile writes CERES grids to
`/CERES/sarb/dfillmor/VIIRS/{year}/{month}/{day}/` and puts support products
under `/CERES/sarb/dfillmor/MODIS_VIIRS`.

Use `-p mac` to override machine paths for local C7 development data. The generic
`ami` profile remains suitable for a separately staged tree with an explicitly
set `SARB_AOD_DATA_ROOT`; it is not the mixed-product archive profile.

Develop on the laptop, test/review, commit and push `main`, then on AMI run
`git -C "$HOME/CERES-SARB-MODIS-VIIRS" pull --ff-only origin main`.
Invoke conda commands in Bash, and use the environment's binaries directly for
jobs. Site-only config fixes may be made remotely when needed, but bring them
back to the laptop and commit them before continuing production. Do not hide
effective production settings in untracked YAML or shell edits.
