# Installing TileBack

TileBack is a single Python file with no runtime dependencies. Installation only
puts the `tileback` command on your PATH and writes the sample inventory.

## Prerequisites (check these first, they are not installed by any script)

| Requirement | Notes |
| --- | --- |
| Python 3.9 or newer | `python3 --version` - developed and verified on 3.11 |
| `pip` for that interpreter | `python3 -m pip --version` |
| A terminal | Colour is optional; `--no-color` and `NO_COLOR` are supported |

No system packages are needed: no compilers, no database, no `libsqlite3-dev`,
no service to start.

## Package manager

`pip`, driven by the committed `requirements.txt` (and `pyproject.toml` for the
console-script entry point). Do not mix in conda/poetry/pipenv.

## Step 1 - install (one command, it exits when done)

```bash
bash install.sh
```

`install.sh` runs, in order, as an unprivileged user:

1. `pip install --upgrade pip setuptools wheel` (stale tooling silently breaks
   editable installs; if the machine is offline this step warns and continues
   with the installed tooling)
2. `pip install -r requirements.txt` - the test runner only, TileBack itself has
   no runtime dependencies
3. `pip install --no-build-isolation -e .` - installs the `tileback` command
4. `python3 tileback.py seed` - writes the sample inventory if the data file is
   missing (idempotent, so re-running the installer is safe)
5. an import self-check, then a summary

It never starts a long-running process, so it is safe to run from CI.

## Step 2 - seed the sample data (already done by step 1)

```bash
python3 tileback.py seed
```

Safe to re-run at any time: existing tesserae are left alone and the line reports
how many were added. To start from an empty inventory instead, delete
`tileback_data.json`.

## Step 3 - run it

```bash
tileback                      # numbered interactive menu
tileback --help               # every subcommand with an example
tileback inventory list
tileback grout list
tileback area estimate --width 1.2 --height 0.8
```

Without installing, the same commands work as `python3 tileback.py ...` (every line
of code lives in that one file). Run `bash demo.sh` for the recorded end-to-end
walk-through.

## Step 4 - run the tests

```bash
python3 -m pytest
```

Expected: `35 passed`. The suite writes only to pytest's temporary directories; it
never touches your real inventory and needs no network.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `tileback: command not found` | Use `python3 tileback.py ...`, or re-run `bash install.sh` and check `python3 -m pip show tileback`. |
| `No data file at ... - starting with an empty inventory` | Expected on first use; the file is created on the first save (`inventory add` or `tileback seed`). |
| `... is not valid JSON` | The data file was edited by hand. Fix it, or delete it and run `tileback seed`. |
| Garbled colour codes in a log | Set `NO_COLOR=1` or pass `--no-color`. |
| `ModuleNotFoundError: pytest` | `python3 -m pip install -r requirements.txt`. |
