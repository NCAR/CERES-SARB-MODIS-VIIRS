# AMI production and portable monthly driver

The completed [March 2000–March 2022 CERES-format MODIS C7 reprocessing](AMI_MODIS_C7_CERES_REPROCESSING.md)
is published in `/CERES/sarb/dfillmor/MODIS/YYYY/MM/DD/` as of November 14,
2026. Its 64,528 files retain their original NetCDF provenance. The campaign's
`ami-modis-c7-ceres` profile uses this output location; its summaries, logs,
evaluation and plot products remain below `/CERES/sarb/dfillmor/MODIS_VIIRS`.
The [November 14 cleanup](AMI_OUTPUT_CLEANUP_20261114.md) retired all old MODIS
and VIIRS grid trees and duplicate AMI MODIS exports. The completed deployment
and recovery sections below retain their historical dates and paths.

The authorized [April 2000–March 2022 MODIS C7 campaign](AMI_MODIS_C7_CAMPAIGN.md)
uses 22 annual jobs, explicit missing-data outputs and no despeckling.

The [NOAA-20 VIIRS launch-to-present campaign](AMI_NOAA20_CAMPAIGN.md) covers
November 18, 2017–October 18, 2026, using only NOAA-20
DT/DB. From May 2026 it uses DT 021 with DB 002 to include the recent record.
Initial six-month array 5063353 is finished with gaps. October 19 recovery
uses three-month configs and preserves completed output; see the campaign
page for the selected tasks and unresolved archive-input failures.

## July 2008 C7 deployment

The production root is `/CERES/sarb/dfillmor/MODIS_VIIRS`. The tracked
`config/runs/modis_c7_l2_200807_f09_3hr_gls_rho05.yaml` selects Terra/Aqua C7,
GLS rho 0.5, and supplied combined-product diagnostics. Its default
`ami-modis-c7` profile reads `/ASDC_archive/MODIS/{platform}/C7/{year}/{doy}`
with an aerosol-product filename filter. See [configuration naming](../config/README.md)
and [C7 interpretation](MODIS_C7.md). Archive staging is disabled; no Earthdata
credentials or network downloads are required for this test.

Develop/test/review on the Mac, commit and push `main`, then pull on AMI:

```bash
cd "$HOME/CERES-SARB-MODIS-VIIRS"
git pull --ff-only origin main
"$HOME/miniforge3/envs/sarb-aod/bin/python" -m pip install --no-deps --no-build-isolation -e .
```

Remote commands and jobs must use Bash; the account's default shell is tcsh.
The separate `sarb-aod` conda environment was cloned offline from the existing
`davinci` environment (Python 3.13.14, numpy 2.4.6, numba 0.65.1, netCDF4
1.7.4). Its scientific package pins match `environment.yml`; DAVINCI's
original environment is not changed. A fresh installation elsewhere can use
`conda env create -f environment.yml`. Invoke environment binaries directly.

Run `show-config` before submission. The job script uses one worker and limits
threaded numerical libraries to one thread, matching a serial Grid Engine slot:

```bash
# The vendor setup reads optional variables such as MANPATH; source without nounset.
set +u
source /SPG_ops/utils/altair/current/default/common/settings.sh
SARB_RUN=config/runs/modis_c7_l2_200807_f09_3hr_gls_rho05.yaml
SARB_LOG=/CERES/sarb/dfillmor/MODIS_VIIRS/logs/modis_c7_l2_200807_f09_3hr_gls_rho05
mkdir -p "$SARB_LOG"
"$HOME/miniforge3/envs/sarb-aod/bin/sarb-aod" show-config -c "$SARB_RUN"
qsub -N sarb_c7_smoke -o "$SARB_LOG" scripts/ami_grid.sh "$SARB_RUN" 2008-07-01
```

After checking the smoke job's exit status and eight validated files, choose
one monthly submission. A serial monthly job writes the numeric summary and
metrics directly:

```bash
qsub -N sarb_c7_july -o "$SARB_LOG" scripts/ami_grid.sh "$SARB_RUN"
```

Alternatively, a day array runs at most four serial tasks concurrently; each
task occupies one scheduler slot on its assigned host. This avoids assuming
that the site's round-robin `make` parallel environment provides colocated
cores. Array indices map to the inclusive configured period; July has 31 days:

```bash
qsub -N sarb_c7_july -t 1-31 -tc 4 -o "$SARB_LOG" scripts/ami_grid.sh "$SARB_RUN"
```

When every array task has succeeded, submit the serial monthly command to
validate/resume the existing days and generate the monthly summary and metrics.
Its resume-only timing is not fresh processing throughput. Record the IDs
returned by `qsub`, inspect `qstat -u dfillmor`, and check `qacct -j <job_id>`
plus logs. A submitted or disappeared job is not proof of success. The script
uses `scf.q` and an explicit two-hour walltime per job/task; interrupted work is
resumable. Multi-year production, external acquisition, AERONET validation, and
plot deployment remain separate work.

## Completed July test

The 2026-10-11 [July C7 operational test](validation/ami_c7_200807.md) passed:
9,829 granules, 31 days, 248 validated NetCDF files, 1,355,006,280 bytes
(1.2619 GiB). The array processed 30 fresh days plus one resumed day in
514.150 s with at most four concurrent serial tasks. The monthly validation
and summary pass also succeeded. These C7 files include additional native
combined-product diagnostics and are larger than the earlier C6.1 files below.
Scientific C7 validation and multi-year production remain separate tasks.

## Submit a month of NOAA-20 VIIRS gridding

From the AMI checkout, use the existing `sarb-aod` Python environment. The
default month is June 2026. Supply a year followed by a month to select a
different calendar month.

```bash
~/miniforge3/envs/sarb-aod/bin/python scripts/submit_ami_viirs_month.py
```

The launcher checks for both Level-2 retrievals each day before submitting
one serial task per UTC day to `scf.q`, with up to four running concurrently.
It prints the job ID, first output filename, and directory containing the
resolved run configuration and Grid Engine logs. Site scheduler settings
are in [config/ami_grid_engine.yaml](../config/ami_grid_engine.yaml).

The NOAA-20 publication recipe uses Deep Blue 002 and Dark Target 021 as
specified for the record from May 2018. The June array targets 240 three-hour
f09 NetCDF files with the merged AOD field `AOD_mean`. The publication profile
writes the grids to `/CERES/sarb/dfillmor/VIIRS/YYYY/MM/DD/`. The first June
file is

```text
/CERES/sarb/dfillmor/VIIRS/2026/06/01/CER_AOD-3hr-f09_VIIRS-NOAA20.20260601.00000.nc
```

## NOAA-20 VIIRS backfill from April 2022 through May 2026

The launcher uses Deep Blue 002 and checks the Dark Target archive for
each UTC day. It selects Dark Target 021 when matching granules are
available and falls back to 002 otherwise. Each day uses one Dark Target
collection and records it in the NetCDF provenance. Output goes under
`/CERES/sarb/dfillmor/VIIRS/YYYY/MM/DD/`. One Grid Engine array runs 17
serial tasks in `scf.q`, with up to four tasks running concurrently.
Each task covers three calendar months, and the last covers April and May
2026. The complete interval contains 1,522 days and 12,176 three-hour windows.

From the AMI checkout, submit the array with the archive check included.
The queue script works from AMI's default tcsh prompt and loads the configured
Grid Engine settings. Use `--status` to list your queued and running jobs or
`--check-archive` for a read-only coverage report.

```bash
./scripts/queue_ami_viirs_backfill.sh --submit
./scripts/queue_ami_viirs_backfill.sh --status
```

The preflight reports coverage by Dark Target collection and dates with
missing or inaccessible inputs. The launcher saves the date-specific
collection choices in the batch YAML next to the manifest, archive gaps,
Grid Engine logs and submission receipt under
`/CERES/sarb/dfillmor/MODIS_VIIRS/logs/`. Repeating the same submission
reports its recorded job. The monthly driver reuses completed days whose
processing provenance matches the selected collections and reports failed
dates in its monthly metrics. Both retrieval products are required each day.
After a failed task exits, use `--refresh-batch /path/to/batch-NN.yaml` on
the launcher to check for newly available Dark Target collections on unresolved
dates. The refresh updates that batch YAML and preserves existing choices.
Then retry with its saved manifest and task index.

On November 30, 2026 at 23:52 UTC, Grid Engine accepted replacement array
`5391859.1-17:1`. The preflight found Dark Target 021 for 931 days, 002 for
589 days, and four dates with missing or inaccessible DT or DB inputs. The
manifest and `archive-gaps.txt` are in the submission directory.

```text
/CERES/sarb/dfillmor/MODIS_VIIRS/logs/viirs_noaa20_db002_dt021_or_002_l2_202204_202605_f09_3hr_gls_rho05_ceres/submit-20261130T235203Z-fsn_ct4r
```

Check for the expected published files from the AMI checkout.

```bash
cd "$HOME/CERES-SARB-MODIS-VIIRS"
"$HOME/miniforge3/envs/sarb-aod/bin/python" scripts/check_ami_viirs_backfill.py
```

The script reports how many of the 12,176 expected files are present and
lists up to ten dates with missing or empty files.

### Published files and bundle

The December 1, 2026 AMI check at `7d62942` found **12,128 of 12,176**
expected files. All eight three-hour windows were missing on each of these
six UTC dates, for 48 missing files.

- 2024-06-21
- 2024-12-12
- 2024-12-13
- 2025-03-31
- 2025-04-12
- 2025-12-14

Bundle the available April 2022–May 2026 files on AMI.

```bash
cd "$HOME/CERES-SARB-MODIS-VIIRS"
./scripts/bundle_ami_viirs_backfill.sh /CERES/sarb/dfillmor
```

The script creates
`/CERES/sarb/dfillmor/VIIRS_NOAA20_20220401-20260531.tar` and preserves
the `VIIRS/YYYY/MM/DD/` paths inside the archive.

## September 2020 NOAA-20-only gridding

`config/runs/viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05.yaml` selects only
NOAA-20 DT and DB, both Collection 002. The `ami-viirs-noaa20` profile reads
`/ASDC_archive/VIIRS/J1/002/2020/{doy}` with exact aerosol-product and collection
filters. This profile is specific to NOAA-20. It does not stage or modify inputs.

A bounded inventory on 2026-10-11 found 3,981 DT and 4,259 DB granules across
all 30 September dates, totaling 80,122,985,210 bytes. No duplicate acquisition
keys were found. Collection 021 directories contained other products but no
September NOAA-20 aerosol files. This is an archive inventory, not an independent
CMR completeness audit. See [daily counts](validation/ami_noaa20_202009_inventory.tsv).

AMI DT headers report product v2.0.1 (filename token `002`); DB reports v2.0.0.
This run is intentionally distinct from the laptop mixed-sensor baseline's DT
Collection 021. Three DT and three DB samples from September 1, 8 and 30 were
read successfully using the catalog fields. DT QA-selected land/ocean AOD
matched the native `Optical_Depth_Land_And_Ocean`; named wavelength dimensions,
coverage-attribute times and expected-error uncertainties use the existing
VIIRS reader. Shared field maps do not imply equal scientific retrievals across
versions. [Sample evidence](validation/ami_noaa20_002_reader_probe.json) records
the inspected paths, versions, dimensions and retained counts.

An additional September 8 19:36 UTC overpass read retained 29,965 DT pixels
(27,567 land, 2,398 ocean; AOD -0.05 to 4.828) and 34,110 DB pixels (32,435
land, 1,675 ocean; AOD 0.00625 to 3.93706), with finite uncertainties throughout.
This checks land, ocean and high-AOD data; it is not a scientific validation.

The run keeps retrieval-team QA, UTC leap-second handling, f09, eight three-hour
windows/day, GLS rho 0.5, Birge inflation, minimum one pixel and final nonnegative
cell means. Edge granules are disabled, matching the existing baseline. Expected
output is 240 CAM7 files under
`/CERES/sarb/dfillmor/MODIS_VIIRS/grids/viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05`.
Full config, source collections, code revision and runtime environment are
recorded in NetCDF metadata. Only the `grid` command is submitted; evaluation
and plots are deferred.

After committing/pushing on the Mac and pulling on AMI, use the existing Bash
wrapper. Each array task grids one day with one CPU slot; at most four run together:

```bash
source /SPG_ops/utils/altair/current/default/common/settings.sh
SARB_RUN=config/runs/viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05.yaml
SARB_LOG=/CERES/sarb/dfillmor/MODIS_VIIRS/logs/viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05
mkdir -p "$SARB_LOG"
"$HOME/miniforge3/envs/sarb-aod/bin/sarb-aod" show-config -c "$SARB_RUN"
qsub -q scf.q -N noaa20_c2_202009 -t 1-30 -tc 4 -o "$SARB_LOG" scripts/ami_grid.sh "$SARB_RUN"
```

The wrapper requests a two-hour limit per task. Array execution only grids and
validates its daily files; it does not run plots or AERONET evaluation.

### September submission record

Submitted **2026-10-11 20:26:34 UTC**, array **5034005.1-30:1**,
`noaa20_c2_202009`, `scf.q`, concurrency four, one slot per task and `h_rt=7200`.
The deployed clean source revision is
`11cd1410977114cac1b5ddef362f3fc77577bf2f`. Preflight discovery matched all
30 daily inventory counts exactly (8,240 granules), and actual Collection 002
catalog recipes read the September 8 19:36 DT/DB samples successfully.

- Config SHA-256: `4b7e478acbfb2b22c5fa10d1bb62ed5c1cd0f34b285aaeb0db42b41779eae200`.
- Processing SHA-256: `1dd872ae13a6698d73f14da8036f04f05b2c654428751af8e430d3388c97c3cf`.
- At 20:26:52 UTC, tasks 1–4 were running on four compute nodes, with tasks
  5–30 queued. Their logs recorded the expected clean revision and Python 3.13.14.
- Logs are `logs/viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05/noaa20_c2_202009.o5034005.<task>`
  beneath the production root.
- First four tasks completed with `failed=0`, `exit_status=0`, and walltimes
  47.0–48.4 seconds, producing 32 files; tasks 5–8 started next. The September 1
  00:00 file (3,453,829 bytes) passed the CAM7 contract validator and explicit
  checks for the two NOAA-20 streams, Collection 002, processing hash, clean
  source revision, full config/source YAML, development-agent and runtime metadata.

Completion checked on 2026-10-11: all 30 array tasks have `failed=0` and
`exit_status=0`. The last task ended at 20:32:49.825 UTC, 375.382 seconds after
the first started. All 240 expected files passed contract and processing-provenance
validation, with no empty windows. Output size is 828,918,960 bytes (0.7720 GiB).
The original processing revision and hash agree across the files.

The subsequent authorized interactive plotting uses the tracked
`config/plots/viirs_noaa20_c2_202009_regional_summary.yaml` at `65f556d`.
See [the completion and plot-delivery record](validation/ami_noaa20_202009_plots.md).

## Monthly behavior and recovery

The driver splits the inclusive run period at calendar-month boundaries,
including leap days and partial first/last months. It runs days concurrently
within each month and yields results in month order. Each daily worker receives
the original configuration: the run name, CAM filenames, full configuration
hash, and processing hash are unchanged by chunking. Only the numeric monthly
summarizer receives a copy with the month-specific period.

Valid existing files with matching processing provenance are resumed. A corrupt
or stale day is regenerated by the existing daily pipeline. `--overwrite`
requests regeneration. A failed day marks its month failed, retains successful
outputs, records the error, and permits later months to continue. Rerun the same
command to finish missing work. Exit status is 0 when every month succeeds, 1
when a month fails, and 2 for configuration or orchestration errors.

Each successful month writes its numeric TSV through `paths.summary`. A JSON
metrics file beside it replaces the suffix with `.metrics.json`; it records
elapsed time, grid time, processed/resumed/failed day counts, fresh-work
throughput, validated output-file count and bytes, hashes, and per-day failures.
Resume-only months report no fresh-granule throughput. Output counts/bytes cover
successful days; any partial files from a failed day remain on disk but are not
counted as validated output. Failed months do not create a new numeric summary;
the current JSON status is authoritative if an older summary already exists.

Use distinct `{start}` and `{end}` fields in `paths.summary`, for example the
default `summary_{start}_{end}.tsv`. The driver checks all monthly summary,
metrics, and CAM output paths for collisions before starting any work.

## Measured storage

Read-only measurements of the audited staged manifests and completed CAM files
on the development Mac give the following sizes with the current companion and
per-stream diagnostics:

| Input selection / output run | L2 granules | L2 bytes | CAM files | CAM bytes |
|---|---:|---:|---:|---:|
| July 2008 MODIS C6.1, four streams | 9,518 | 25,414,542,845 | 248 | 1,051,764,528 |
| September 2020 mixed baseline, eight streams | 25,597 | 188,063,167,419 | 240 | 1,444,254,240 |

Manifest-advertised sizes equal the observed file sizes for these selections.
The full September staging set, including NOAA-20 DB v2.1 for comparison,
contains 29,856 granules totaling 229,185,820,680 bytes (213.45 GiB).

Current MODIS files occupy 4,240,986 bytes each (4.04 MiB), and mixed files occupy
6,017,726 bytes each (5.74 MiB). At eight files/day this projects to **11.53 GiB
per 365-day MODIS run** or **16.36 GiB per 365-day mixed run**, excluding plots,
evaluation tables, summaries, and temporary files. Multiply by retained
processing variants. Inputs are shared between runs; their monthly volume
depends on sensors, collections, and available granules, so the two observed
months are examples rather than a uniform multi-year archive estimate.

## Measured development throughput

Fresh, isolated one-day outputs were generated under the repository's
`.cache/batch-benchmark` using `grid_months(..., workers=1)` and the same
processing definitions as the existing GLS ρ = 0.5 campaigns. Existing
campaign files were not changed. The recorded measurements are in
[`validation/batch_benchmark.tsv`](validation/batch_benchmark.tsv):

| Day / selection | Input granules processed | Grid seconds | Total seconds | Granules/second |
|---|---:|---:|---:|---:|
| 2008-07-01 MODIS | 310 | 5.165 | 5.298 | 60.02 |
| 2020-09-08 mixed | 865 | 25.354 | 25.503 | 34.12 |

Each produced eight validated files. These are macOS arm64 development results
with previously accessed local inputs and other campaign jobs running; they
are not AMI performance claims. AMI throughput and memory capacity must be
measured with its confirmed filesystem and worker allocation. Monthly metrics
make that measurement repeatable without changing the science configuration.
