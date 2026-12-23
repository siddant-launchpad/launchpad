#!/usr/bin/env bash
# Make a new service from a template: templates/render.sh python-api orders ../orders
# A service = the shared files + the template's own files, with __SERVICE__ replaced by its name.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
template=${1:?template} name=${2:?service name} dest=${3:?target folder}
[[ $template != shared && -d $here/$template ]] || { echo "unknown template: $template" >&2; exit 1; }
[[ $name =~ ^[a-z][a-z0-9-]{1,28}[a-z0-9]$ ]] || { echo "bad name: 3-30 of a-z, 0-9 and -, starting with a letter" >&2; exit 1; }
[[ -z $(ls -A "$dest" 2>/dev/null) ]] || { echo "$dest is not empty" >&2; exit 1; }
mkdir -p "$dest"
cp -r "$here/shared/." "$here/$template/." "$dest/"
find "$dest" -name __pycache__ -prune -exec rm -rf {} +
grep -rlZ __SERVICE__ "$dest" | xargs -0 sed -i "s/__SERVICE__/$name/g"
