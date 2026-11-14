# AMI legacy MODIS/VIIRS output cleanup

David authorized removing the superseded MODIS output on November 14, 2026,
then explicitly included the old VIIRS output because it is being reprocessed.
The cleanup is complete. It removed **74,136 legacy NetCDF files** and
**266 duplicate MODIS export archives**, totaling **408,585,532,488 file bytes
(380.52 GiB)**. This is the sum of removed file sizes, not a measurement of
filesystem free-space change.

## Removed output

All four grid directories below were under
`/CERES/sarb/dfillmor/MODIS_VIIRS/grids/`:

| Run | NetCDF files | File bytes |
| --- | ---: | ---: |
| `modis_c7_l2_200004_202203_f09_3hr_gls_rho05` | 64,528 | 359,174,721,152 |
| `modis_c7_l2_200807_f09_3hr_gls_rho05` | 248 | 1,355,006,280 |
| `viirs_noaa20_c2_c21_l2_201711_202610_f09_3hr_gls_rho05` | 9,120 | 31,517,598,240 |
| `viirs_noaa20_c2_l2_202009_f09_3hr_gls_rho05` | 240 | 828,918,960 |

The first MODIS tree includes the March 2000 supplement despite its older
April 2000 run name. The second is the separate July 2008 trial. Every old
MODIS cell-window file had a nonempty replacement in the published CERES record.
The remaining VIIRS campaign files covered November 18, 2017–December 31,
2020; the separate September 2020 trial overlapped that record. David authorized
their removal while VIIRS is being reprocessed; replacement VIIRS completeness
was not assessed by this cleanup.

The 266 `.tar.zst` archives under
`MODIS_VIIRS/exports/modis_monthly_20261019/<MODIS run>/` were also removed,
totaling 15,709,287,856 bytes. Their 266 manifests, export receipts and scripts
were retained. The now-empty `MODIS_VIIRS/grids/` directory was removed.

## Publication and retained records

The current **64,528 MODIS files** remain in
`/CERES/sarb/dfillmor/MODIS/YYYY/MM/DD/`, totaling 340,796,454,184 bytes.
The MODIS cleanup matched the complete published before/after inventory of
file devices, inodes, sizes and modification times. The subsequent VIIRS
cleanup was limited to its two named legacy trees and confirmed the published
MODIS file count and first/last file metadata again. No numerical arrays were
loaded for these deletion checks.

The laptop still holds all 266 historical MODIS monthly archives under
`~/Data/MODIS_VIIRS/archives/`. Their current filenames and sizes match the
removed AMI exports. The [October download record](validation/ami_modis_20261019_download.json)
separately records the archive and member SHA-256 verification performed then;
those full checksums were not recomputed for this cleanup.

`MODIS_VIIRS` retains submission/processing logs, monthly summaries and metrics,
AERONET evaluation products, plots, export manifests/receipts, and the AERONET
and Cartopy caches. The raw Level-2 archive inputs were outside all deletion
targets. Historical run configs and dated inventories remain as records; use
the CERES campaign's `ami-modis-c7-ceres` profile for the current MODIS product.

## Verification evidence

The [combined cleanup receipt](validation/ami_legacy_output_20261114_cleanup.json)
contains the inventories, exact removal targets, counts/bytes, local-backup
comparison and publication checks. The remote receipts remain under
`/CERES/sarb/dfillmor/MODIS_VIIRS/logs/modis_c7_l2_200003_202203_f09_3hr_gls_rho05_ceres/`:

- `superseded_modis_cleanup_20261114_preflight.json`
- `superseded_modis_cleanup_20261114.json`
- `superseded_viirs_cleanup_20261114_preflight.json`
- `superseded_viirs_cleanup_20261114.json`

This task changes documentation and evidence only. The unchanged numerical
source passed all 1,101 offline tests and typing/format checks in Task 5.17;
the existing whole-tree isort and unrelated monthly-work review findings remain
recorded in the implementation plan. Cleanup receipt arithmetic, local links,
staged whitespace and final remote state checks passed. The required
`codex review --uncommitted` with the staged cleanup scope found no issues.
