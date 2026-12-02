#!/bin/bash
# Bundle the available April 2022–May 2026 NOAA-20 publication files.
set -euo pipefail

cd -- "${1:?Supply the directory that contains VIIRS}"
archive=VIIRS_NOAA20_20220401-20260531.tar
if [[ -e "$archive" || -L "$archive" ]]; then
    printf '%s already exists\n' "$archive" >&2
    exit 1
fi

staged=$(mktemp "./.$archive.XXXXXX")
trap 'rm -f -- "$staged"' EXIT

find VIIRS -mindepth 4 -maxdepth 4 -type f -size +0c \
    \( -path 'VIIRS/2022/0[4-9]/*' -o -path 'VIIRS/2022/1[0-2]/*' \
       -o -path 'VIIRS/202[345]/*' -o -path 'VIIRS/2026/0[1-5]/*' \) \
    -name 'CER_AOD-3hr-f09_VIIRS-NOAA20.????????.?????.nc' -print0 |
    tar -cf "$staged" --null -T -

# Publish the completed archive atomically and keep any existing archive.
ln -- "$staged" "$archive"
printf 'Created %s/%s\n' "$PWD" "$archive"
