#!/usr/bin/env bash
# TileBack end-to-end demo: runs every capability non-interactively and exits 0.
# Nothing here needs the network, a config file or a human at the keyboard.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

# Nothing in this demo may wait for a keypress, even when it runs in a
# terminal: stdin comes from /dev/null so the bare menu closes itself.
exec </dev/null

step() { printf '\n=== %s ===\n' "$1"; }
run() { printf '\n$ %s\n' "$*"; "$@"; }
refused() {
  printf '\n$ %s\n' "$*"
  if "$@"; then
    echo "!! expected this to be refused with a non-zero exit code"
    exit 1
  else
    echo "(refused with exit code $? - as designed)"
  fi
}

step "TileBack $(python3 -c 'import tileback; print(tileback.VERSION)') - standard library only"

step "Seed the sample inventory (idempotent)"
run "$PYTHON" tileback.py seed

step "The numbered main menu (bare invocation, non-interactive)"
run "$PYTHON" tileback.py

step "List the inventory: alphabetical rows plus a total quantity"
run "$PYTHON" tileback.py inventory list

step "Add, update and remove a tessera without drawing the menu"
"$PYTHON" tileback.py inventory remove --name "Demo Teal" --yes >/dev/null 2>&1 || true
run "$PYTHON" tileback.py inventory add --name "Demo Teal" --color '#3F8F7B' --size 15 --qty 180
run "$PYTHON" tileback.py inventory update --name "Demo Teal" --qty 240
run "$PYTHON" tileback.py inventory remove --name "Demo Teal" --yes

step "Grout mix reference: every built-in recipe"
run "$PYTHON" tileback.py grout list

step "One recipe in detail: parts, working time, consistency"
run "$PYTHON" tileback.py grout ratio --recipe standard

step "Area estimator from a surface size"
run "$PYTHON" tileback.py area estimate --width 1.2 --height 0.8

step "Area estimator from a tessera count (count, size, joint gap, waste)"
run "$PYTHON" tileback.py area estimate --count 400 --size 20 --joint 3 --waste 10

step "Same count with no waste, for comparison"
run "$PYTHON" tileback.py area estimate --count 400 --size 20 --joint 3 --waste 0

step "Validation: bad input is one line and a non-zero exit"
refused "$PYTHON" tileback.py area estimate --width -1 --height 0.8
refused "$PYTHON" tileback.py area estimate --count 400 --size 20 --joint 0 --waste 10
refused "$PYTHON" tileback.py inventory add --name Cobalt --color '#0047AB' --size 10 --qty 5
refused "$PYTHON" tileback.py grout ratio --recipe unicorn

step "The inventory is unchanged after every refused command"
run "$PYTHON" tileback.py inventory list

printf '\nDemo complete - the data file beside the script holds the inventory.\n'
