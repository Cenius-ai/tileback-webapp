#!/usr/bin/env bash
# TileBack installer: dependencies -> editable install -> demo data, then exit.
# Run as an unprivileged user. No system packages are installed here.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

# 1. Refresh packaging tooling first: old pip silently fails editable installs.
if ! "${PYTHON}" -m pip install --upgrade pip setuptools wheel; then
  echo "note: could not refresh pip/setuptools/wheel (offline?) - continuing with the installed tooling" >&2
fi

# 2. Project dependencies (test runner only; TileBack itself is stdlib-only).
"${PYTHON}" -m pip install -r requirements.txt

# 3. Install the `tileback` console command from this checkout.
"${PYTHON}" -m pip install --no-build-isolation -e .

# 4. Create the sample inventory if the data file is missing (idempotent).
"${PYTHON}" tileback.py seed

# 5. Cheap self-check: an incomplete install fails here, not at first use.
"${PYTHON}" -c "import tileback; print('TileBack ' + tileback.VERSION + ' installed')"

cat <<'DONE'

Setup complete. Start the tool with either:
  tileback                      # numbered interactive menu
  python3 tileback.py --help    # every direct subcommand
Try the recorded walk-through with:
  bash demo.sh
DONE
