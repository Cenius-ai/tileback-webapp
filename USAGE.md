# Using TileBack

TileBack has three capabilities and two ways to reach them: the numbered
interactive menu and the direct subcommands. Both print the same thing - the menu is
just a front end for the same command functions, so anything you can click through you
can also script.

```
tileback                      # interactive menu
tileback <group> <action>     # scriptable, same output
```

Results go to stdout, warnings and errors to stderr, one plain line each.

## 1. The interactive menu

```bash
$ tileback
TileBack - mosaic tesserae, grout mixes and area estimates
==============================================================
20 tesserae stored, 3855 pieces - data file: tileback_data.json

  1. Inventory        List, add, update and remove tessera colors
  2. Grout ratio      Built-in grout mixes with ratio, working time and consistency
  3. Area estimator   Tile and grout needs from a surface or a tessera count
  4. Quit             Leave TileBack

Direct commands: tileback --help  |  tileback inventory list  |  tileback grout list  |  tileback area estimate --help

Choose 1-4: _
```

* With an empty inventory the second line reads
  `No tesserae yet - press 1 to add your first color` and item 1 opens the add prompt.
* Item 1 opens a sub-menu: list, add, update, remove, back. Prompts ask for one field
  at a time; a bad value prints one line and returns to the sub-menu without changing
  anything.
* Item 2 prints the whole recipe table, then asks for a recipe key and prints that
  recipe's detail block (blank returns to the menu).
* Item 3 asks which mode you want (surface size, or tessera count) and shows an
  example of each input set before asking for the numbers.
* Item 4 quits, and so does an empty line at the main prompt. Anything that is not
  a number re-prompts with `Enter a number from 1 to 4` instead of quitting.
* When stdin is not a terminal the menu prints and closes immediately instead of
  waiting for input, so a piped run can never hang.

## 2. Tessera color inventory

```bash
tileback inventory add --name Cobalt --color '#0047AB' --size 10 --qty 250
tileback inventory list
tileback inventory update --name Cobalt --qty 300
tileback inventory remove --name Cobalt          # asks y/N
tileback inventory remove --name Cobalt --yes    # no prompt
```

* `--color` accepts `#RRGGBB` or a free color name (`cobalt blue`).
* `--size` is millimetres (greater than 0, at most 200).
* `--qty` is a whole number (1 or more).
* Names are unique, matched case-insensitively. A duplicate prints
  `'Cobalt' is already in the inventory ...`, exits 1, and writes nothing.
* `list` sorts alphabetically and ends with the total:
  `20 tesserae, 3855 pieces in total`. An empty inventory explains the add command.
* `update` takes any of `--color/--size/--qty`; at least one is required. The
  confirmation line repeats the new row and the new total.
* `remove` confirms first. On a pipe (`echo | tileback inventory remove --name X`)
  it refuses with `re-run with --yes` instead of blocking.
* Everything is saved to `tileback_data.json` beside the script.

## 3. Grout mix reference

```bash
tileback grout list
tileback grout ratio --recipe standard
```

Four built-in recipes - `standard`, `fine`, `wide-joint`, `fast-set` - each with
cement:sand:water parts, a working time in minutes, a consistency note and what batch
it suits:

| Key | Parts | Working time | Suits |
| --- | --- | --- | --- |
| `standard` | 1:3:0.5 | 30 min | Everyday glass and ceramic tesserae, 2-6 mm joints |
| `fine` | 1:2:0.45 | 20 min | Micro mosaic, tesserae under 10 mm, 1-2 mm joints |
| `wide-joint` | 1:2.5:0.55 | 40 min | Smalti and stone panels, joints wider than 6 mm |
| `fast-set` | 1:3:0.6 | 12 min | Small repairs and patching under 0.2 m2 |

An unknown key prints one line listing the valid keys and exits 1. The table is read
only - nothing here is stored or editable.

## 4. Pattern area estimator

Surface mode - you know the panel size in metres:

```bash
tileback area estimate --width 1.2 --height 0.8
```

```
  width         1.2 m
  height        0.8 m
  area          0.96 m2
```

Tessera mode - you know how many tesserae the pattern uses:

```bash
tileback area estimate --count 400 --size 20 --joint 3 --waste 10
```

```
  tessera count 400
  tessera size  20 mm
  joint gap     3 mm
  waste         10%
  covered area  0.23 m2
  tesserae with waste  440
  grout volume  1.12 kg
  grout mix     Standard sanded grout - 1:3:0.5  cement:sand:water, 30 min working time
```

* Inputs are echoed before the results so a transcript is self-explanatory.
* Waste percent raises both the covered area and the tessera count (10% of 400 ->
  440).
* Covered area includes the joints: each tessera occupies `size + joint` square.
* Grout volume assumes 10 mm joint depth and 1.6 g/cm3 grout density, and is reported
  in kg for the area including waste.
* The mix is chosen from the joint gap; `--recipe fine` (any built-in key) overrides
  it.
* Non-positive or absurd values are refused with one line naming the field and exit
  code 2, and no result block is printed:
  `width must be greater than zero`, `Joint gap must be greater than zero (millimetres)`.

## 5. Scripting recipes

```bash
# How many pieces are on the shelf?
tileback inventory list | tail -1

# Quote a 0.9 x 0.6 m splashback with 10% waste
tileback area estimate --count 900 --size 15 --joint 2 --waste 10

# Is anything out of the ordinary in the store file?
tileback inventory list 2>/dev/null   # warnings are on stderr, results on stdout
```

Exit codes: `0` success, `1` refused (duplicate/unknown/unconfirmed), `2` bad input.
Every message is one plain ASCII line, so pipes and logs stay clean.
