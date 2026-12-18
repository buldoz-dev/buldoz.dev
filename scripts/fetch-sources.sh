#!/bin/sh
# Check out the code repositories at the revisions pinned in REVS, into
# $BULDOZ_SOURCES (default: .sources in this repository). Anonymous HTTPS:
# the repositories are public. Then build with BULDOZ_SOURCES pointing there.
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
dest=${BULDOZ_SOURCES:-$root/.sources}
mkdir -p "$dest"

grep -v '^[[:space:]]*#' "$root/REVS" | while read -r repo rev; do
    [ -n "${repo:-}" ] || continue
    dir=$dest/$repo
    if [ ! -d "$dir/.git" ]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "https://github.com/buldoz-dev/$repo.git"
    fi
    git -C "$dir" fetch -q --depth 1 origin "$rev"
    git -C "$dir" -c advice.detachedHead=false checkout -q --force FETCH_HEAD
    echo "$repo $(git -C "$dir" rev-parse HEAD)"
done

echo "sources in $dest: build with BULDOZ_SOURCES=$dest"
