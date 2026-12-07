#!/usr/bin/env python3
"""TileBack - a standard-library command-line tool for mosaic makers.

TileBack keeps a tessera color inventory, serves a built-in grout mix
reference and estimates how much tile and grout a pattern needs. Every
capability is reachable both from the numbered interactive menu and from a
direct subcommand, and both paths run through the same command functions so
their output is identical.

Standard library only: no third-party packages, no network access.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence

PROG = "tileback"
VERSION = "1.0.0"

DATA_FILENAME = "tileback_data.json"
DOCUMENT_VERSION = 1
DATA_PATH_ENV = "TILEBACK_DATA"

EXIT_OK = 0
EXIT_REFUSED = 1  # request understood but refused (duplicate, unknown name, ...)
EXIT_USAGE = 2  # bad or missing input

MAX_TESSERA_SIZE_MM = 200.0
MAX_QUANTITY = 1_000_000
MAX_NAME_LENGTH = 48
MAX_COLOR_LENGTH = 40
MAX_DIMENSION_M = 50.0
MAX_TESSERA_COUNT = 500_000
MAX_JOINT_MM = 50.0
MAX_WASTE_PCT = 100.0

GROUT_DEPTH_MM = 10.0
GROUT_DENSITY_G_PER_CM3 = 1.6

RULE_WIDTH = 62

# --------------------------------------------------------------------------- #
# Design tokens - the committed direction for this tool
# --------------------------------------------------------------------------- #
#
# Family   : calm-precise, compact, monospace, terminal dark surface
# Accent   : oklch(0.58 0.12 268) == #5c76c1 - ONE accent, used for headings and
#            primary status only. Colour is never the only signal: every heading
#            and status word also reads correctly with colour disabled.
# Neutral  : the terminal's own foreground on its dark surface.
# Layout   : aligned columns, help-first output, rules above and below a block.
# Shape    : monospace, no chrome beyond the rules; no boxes, no ASCII art.

ACCENT_OKLCH = "oklch(0.58 0.12 268)"
ACCENT_HEX = "#5c76c1"
ACCENT_RGB = (92, 118, 193)


class Palette:
    """Tiny ANSI palette: colour only when the stream is a TTY and NO_COLOR is unset."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def accent(self, text: str) -> str:
        if not self.enabled:
            return text
        red, green, blue = ACCENT_RGB
        return "\x1b[1;38;2;{0};{1};{2}m{3}\x1b[0m".format(red, green, blue, text)

    def muted(self, text: str) -> str:
        if not self.enabled:
            return text
        return "\x1b[2m{0}\x1b[0m".format(text)


def _colour_enabled(stream) -> bool:
    if os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("CLICOLOR_FORCE") not in (None, "", "0"):
        return True
    return bool(stream.isatty()) and os.environ.get("TERM") != "dumb"


PALETTE = Palette(_colour_enabled(sys.stdout))


def heading(text: str) -> None:
    print(PALETTE.accent(text))


def rule(character: str = "-") -> None:
    print(PALETTE.muted(character * RULE_WIDTH))



# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #


class TileBackError(Exception):
    """A user-facing problem: printed as one line, never as a traceback."""

    def __init__(self, message: str, code: int = EXIT_REFUSED) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


# --------------------------------------------------------------------------- #
# Grout reference (built-in constant table, never persisted)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class GroutRecipe:
    key: str
    name: str
    parts: str
    working_time_min: int
    consistency: str
    best_for: str


GROUT_RECIPES: Sequence[GroutRecipe] = (
    GroutRecipe(
        key="standard",
        name="Standard sanded grout",
        parts="1:3:0.5",
        working_time_min=30,
        consistency="Smooth peanut-butter texture that holds a soft ridge when dragged",
        best_for="Everyday glass and ceramic tesserae with 2-6 mm joints",
    ),
    GroutRecipe(
        key="fine",
        name="Fine detail grout",
        parts="1:2:0.45",
        working_time_min=20,
        consistency="Stiff icing that barely pours and keeps the shape of the float",
        best_for="Micro mosaic work with tesserae under 10 mm and joints of 1-2 mm",
    ),
    GroutRecipe(
        key="wide-joint",
        name="Wide joint grout",
        parts="1:2.5:0.55",
        working_time_min=40,
        consistency="Stiff oatmeal that stands in a wide joint without slumping",
        best_for="Smalti and stone panels with joints wider than 6 mm",
    ),
    GroutRecipe(
        key="fast-set",
        name="Fast-set repair grout",
        parts="1:3:0.6",
        working_time_min=12,
        consistency="Wet sugar that flows off the float and sets before it dries out",
        best_for="Small repairs and patching areas under 0.2 m2",
    ),
)

RECIPE_BY_KEY = {recipe.key: recipe for recipe in GROUT_RECIPES}


def recipe_for_joint(joint_mm: float) -> GroutRecipe:
    """Pick the built-in mix that suits a joint width."""
    if joint_mm <= 2.0:
        return RECIPE_BY_KEY["fine"]
    if joint_mm >= 6.0:
        return RECIPE_BY_KEY["wide-joint"]
    return RECIPE_BY_KEY["standard"]


def recipe_keys_text() -> str:
    return ", ".join(recipe.key for recipe in GROUT_RECIPES)


def resolve_recipe(key: str) -> GroutRecipe:
    recipe = RECIPE_BY_KEY.get(key.strip().lower())
    if recipe is None:
        raise TileBackError(
            "Unknown recipe '{0}' - valid recipes: {1}".format(key, recipe_keys_text()),
            EXIT_REFUSED,
        )
    return recipe


# --------------------------------------------------------------------------- #
# Inventory data model and defensive store
# --------------------------------------------------------------------------- #


@dataclass
class Tessera:
    name: str
    color: str
    size_mm: float
    quantity: int

    def as_document(self) -> dict:
        return {
            "name": self.name,
            "color": self.color,
            "size_mm": self.size_mm,
            "quantity": self.quantity,
        }


@dataclass
class Inventory:
    path: Path
    tesserae: List[Tessera]
    warning: Optional[str] = None

    def find(self, name: str) -> Optional[Tessera]:
        wanted = name.strip().casefold()
        for tessera in self.tesserae:
            if tessera.name.casefold() == wanted:
                return tessera
        return None

    def total_quantity(self) -> int:
        return sum(tessera.quantity for tessera in self.tesserae)

    def save(self) -> None:
        """Serialise the whole document in memory and write it once."""
        document = {
            "version": DOCUMENT_VERSION,
            "tesserae": [
                tessera.as_document()
                for tessera in sorted(self.tesserae, key=lambda item: item.name.casefold())
            ],
        }
        payload = json.dumps(document, indent=2) + "\n"
        temporary = self.path.parent / (self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(payload, encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError as exc:
            raise TileBackError(
                "Could not save {0} ({1}) - the inventory was not changed on disk".format(
                    self.path, exc.strerror or exc
                )
            ) from exc
        finally:
            if temporary.exists():
                temporary.unlink(missing_ok=True)


def data_path() -> Path:
    """The store lives beside the script; tests may point TILEBACK_DATA elsewhere."""
    override = os.environ.get(DATA_PATH_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parent / DATA_FILENAME


def _parse_tessera(entry: object) -> Optional[Tessera]:
    if not isinstance(entry, dict):
        return None
    name = entry.get("name")
    color = entry.get("color")
    size = entry.get("size_mm")
    quantity = entry.get("quantity")
    if not isinstance(name, str) or not name.strip():
        return None
    if not isinstance(color, str) or not color.strip():
        return None
    if isinstance(size, bool) or not isinstance(size, (int, float)):
        return None
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        return None
    if size <= 0 or quantity < 1:
        return None
    return Tessera(name.strip(), color.strip(), float(size), quantity)


def load_inventory(path: Optional[Path] = None) -> Inventory:
    """Load the store defensively: any problem yields a warning, never a crash."""
    target = path if path is not None else data_path()
    if not target.exists():
        return Inventory(
            target,
            [],
            warning="No data file at {0} - starting with an empty inventory "
            "(it is created on the first save)".format(target),
        )
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        return Inventory(
            target,
            [],
            warning="Could not read {0} ({1}) - starting with an empty inventory".format(
                target, exc.strerror or exc
            ),
        )
    except UnicodeDecodeError:
        return Inventory(
            target,
            [],
            warning="{0} is not valid UTF-8 text - starting with an empty inventory".format(
                target
            ),
        )
    if not raw.strip():
        return Inventory(
            target,
            [],
            warning="{0} is empty - starting with an empty inventory".format(target),
        )
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        return Inventory(
            target,
            [],
            warning="{0} is not valid JSON (line {1}: {2}) - starting with an empty "
            "inventory".format(target, exc.lineno, exc.msg),
        )
    if not isinstance(document, dict) or not isinstance(document.get("tesserae"), list):
        return Inventory(
            target,
            [],
            warning="{0} does not look like a TileBack document (expected a "
            "'tesserae' list) - starting with an empty inventory".format(target),
        )
    tesserae: List[Tessera] = []
    skipped = 0
    for entry in document["tesserae"]:
        tessera = _parse_tessera(entry)
        if tessera is None:
            skipped += 1
        elif not any(item.name.casefold() == tessera.name.casefold() for item in tesserae):
            tesserae.append(tessera)
        else:
            skipped += 1
    warning = None
    if skipped:
        warning = "Skipped {0} unusable entr{1} in {2}".format(
            skipped, "y" if skipped == 1 else "ies", target
        )
    return Inventory(target, tesserae, warning)


def open_inventory() -> Inventory:
    store = load_inventory()
    if store.warning:
        print(store.warning, file=sys.stderr)
    return store


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #


def plural(count: int, singular: str, plural_form: Optional[str] = None) -> str:
    """Small English pluraliser so counts read naturally in every message."""
    return singular if count == 1 else (plural_form or singular + "s")


def describe_count(count: int) -> str:
    """`3 tesserae` / `1 tessera` - kept in one place so every line reads well."""
    return "{0} {1}".format(count, plural(count, "tessera", "tesserae"))


def format_number(value: float, places: int = 2) -> str:
    text = "{0:.{1}f}".format(value, places)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_table(headers: Sequence[str], rows: Sequence[Sequence[str]],
                 align: Optional[Sequence[str]] = None, gap: str = "  ") -> List[str]:
    alignment = list(align) if align else ["left"] * len(headers)
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render(cells: Sequence[str]) -> str:
        padded = []
        for cell, width, side in zip(cells, widths, alignment):
            padded.append(cell.rjust(width) if side == "right" else cell.ljust(width))
        return gap.join(padded).rstrip()

    lines = [render(headers)]
    lines.append(gap.join("-" * width for width in widths))
    lines.extend(render(row) for row in rows)
    return lines


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #


HEX_DIGITS = set("0123456789abcdefABCDEF")


def validate_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise TileBackError("A tessera needs a name - for example Cobalt", EXIT_USAGE)
    if len(name) > MAX_NAME_LENGTH:
        raise TileBackError(
            "Name must be {0} characters or fewer".format(MAX_NAME_LENGTH), EXIT_USAGE
        )
    if any(ord(char) < 32 for char in name):
        raise TileBackError("Name must not contain control characters", EXIT_USAGE)
    return name


def validate_color(raw: str) -> str:
    color = (raw or "").strip()
    if not color:
        raise TileBackError(
            "A tessera needs a color - a hex value like #0047AB or a name like cobalt blue",
            EXIT_USAGE,
        )
    if len(color) > MAX_COLOR_LENGTH:
        raise TileBackError(
            "Color must be {0} characters or fewer".format(MAX_COLOR_LENGTH), EXIT_USAGE
        )
    if color.startswith("#"):
        if len(color) != 7 or any(char not in HEX_DIGITS for char in color[1:]):
            raise TileBackError(
                "Color '{0}' is not a #RRGGBB hex value - try #0047AB".format(color),
                EXIT_USAGE,
            )
    return color


def validate_size(size_mm: float) -> float:
    if size_mm <= 0:
        raise TileBackError("Size must be greater than zero (millimetres)", EXIT_USAGE)
    if size_mm > MAX_TESSERA_SIZE_MM:
        raise TileBackError(
            "Size must be {0} mm or less".format(format_number(MAX_TESSERA_SIZE_MM)),
            EXIT_USAGE,
        )
    return float(size_mm)


def validate_quantity(quantity: int) -> int:
    if quantity < 1:
        raise TileBackError("Quantity must be 1 or more", EXIT_USAGE)
    if quantity > MAX_QUANTITY:
        raise TileBackError(
            "Quantity must be {0} or less".format(MAX_QUANTITY), EXIT_USAGE
        )
    return int(quantity)


def validate_dimension(value: float, label: str) -> float:
    if value <= 0:
        raise TileBackError("{0} must be greater than zero".format(label), EXIT_USAGE)
    if value > MAX_DIMENSION_M:
        raise TileBackError(
            "{0} must be {1} m or less".format(label, format_number(MAX_DIMENSION_M)),
            EXIT_USAGE,
        )
    return float(value)


def validate_joint(joint_mm: float) -> float:
    if joint_mm <= 0:
        raise TileBackError("Joint gap must be greater than zero (millimetres)", EXIT_USAGE)
    if joint_mm > MAX_JOINT_MM:
        raise TileBackError(
            "Joint gap must be {0} mm or less".format(format_number(MAX_JOINT_MM)),
            EXIT_USAGE,
        )
    return float(joint_mm)


def validate_count(count: int) -> int:
    if count < 1:
        raise TileBackError("Tessera count must be 1 or more", EXIT_USAGE)
    if count > MAX_TESSERA_COUNT:
        raise TileBackError(
            "Tessera count must be {0} or less".format(MAX_TESSERA_COUNT), EXIT_USAGE
        )
    return int(count)


def validate_waste(waste_pct: float) -> float:
    if waste_pct < 0:
        raise TileBackError("Waste percent must be zero or more", EXIT_USAGE)
    if waste_pct > MAX_WASTE_PCT:
        raise TileBackError(
            "Waste percent must be {0} or less".format(format_number(MAX_WASTE_PCT)),
            EXIT_USAGE,
        )
    return float(waste_pct)


# --------------------------------------------------------------------------- #
# Area / grout math (pure functions)
# --------------------------------------------------------------------------- #


def surface_area_m2(width_m: float, height_m: float) -> float:
    return width_m * height_m


def with_waste(area_m2: float, waste_pct: float) -> float:
    return area_m2 * (1.0 + waste_pct / 100.0)


def tessera_area_m2(count: int, size_mm: float, joint_mm: float, waste_pct: float) -> float:
    """Panel area covered by `count` tesserae including the joints between them."""
    pitch_m = (size_mm + joint_mm) / 1000.0
    return count * pitch_m * pitch_m * (1.0 + waste_pct / 100.0)


def tessera_count_with_waste(count: int, waste_pct: float) -> int:
    # Round before the ceiling so 400 * 1.1 does not jump from 440 to 441.
    return int(math.ceil(round(count * (1.0 + waste_pct / 100.0), 9)))


def grout_volume_kg(area_m2: float, joint_mm: float, size_mm: float) -> float:
    """Grout needed to fill the joints across `area_m2` for square tesserae.

    joint run per square metre = 1/tile + 1/tile (one set of joints each way),
    so volume [m3] = area [m2] * joint [mm] * depth [mm] * run [1/mm] * 1e-3.
    One cubic metre is 1e6 cm3, hence the density conversion below.
    """
    joint_run_per_mm = 2.0 / size_mm
    volume_m3 = area_m2 * joint_mm * GROUT_DEPTH_MM * joint_run_per_mm * 1e-3
    grams = volume_m3 * 1e6 * GROUT_DENSITY_G_PER_CM3
    return grams / 1000.0


# --------------------------------------------------------------------------- #
# Command layer - shared by the direct subcommands and the interactive menu
# --------------------------------------------------------------------------- #


def cmd_inventory_list(store: Inventory) -> int:
    heading("Tessera inventory")
    rule()
    if not store.tesserae:
        print("No tesserae yet - add your first color with:")
        print(
            "  {0} inventory add --name Cobalt --color '#0047AB' --size 10 --qty 250".format(
                PROG
            )
        )
        return EXIT_OK
    rows = sorted(store.tesserae, key=lambda item: item.name.casefold())
    table_rows = [
        [item.name, item.color, format_number(item.size_mm) + " mm", str(item.quantity)]
        for item in rows
    ]
    for line in format_table(
        ("Name", "Color", "Size", "Qty"),
        table_rows,
        align=("left", "left", "right", "right"),
    ):
        print(line)
    rule()
    print(
        "{0}, {1} pieces in total".format(
            describe_count(len(rows)), store.total_quantity()
        )
    )
    return EXIT_OK


def cmd_inventory_add(store: Inventory, name: str, color: str,
                      size_mm: float, quantity: int) -> int:
    clean_name = validate_name(name)
    clean_color = validate_color(color)
    clean_size = validate_size(size_mm)
    clean_quantity = validate_quantity(quantity)
    existing = store.find(clean_name)
    if existing is not None:
        raise TileBackError(
            "'{0}' is already in the inventory - use `{1} inventory update` "
            "to change it".format(existing.name, PROG),
            EXIT_REFUSED,
        )
    store.tesserae.append(Tessera(clean_name, clean_color, clean_size, clean_quantity))
    store.save()
    print(
        "Added {0} - {1}, {2} mm, {3} pieces ({4}, {5} pieces in total)".format(
            clean_name,
            clean_color,
            format_number(clean_size),
            clean_quantity,
            describe_count(len(store.tesserae)),
            store.total_quantity(),
        )
    )
    return EXIT_OK


def cmd_inventory_update(store: Inventory, name: str, color: Optional[str] = None,
                         size_mm: Optional[float] = None,
                         quantity: Optional[int] = None) -> int:
    tessera = store.find(name)
    if tessera is None:
        raise TileBackError(
            "No tessera named '{0}' - run `{1} inventory list` to see the ones you "
            "have".format(name, PROG),
            EXIT_REFUSED,
        )
    if color is None and size_mm is None and quantity is None:
        raise TileBackError(
            "Nothing to update - pass --color, --size or --qty", EXIT_USAGE
        )
    if color is not None:
        tessera.color = validate_color(color)
    if size_mm is not None:
        tessera.size_mm = validate_size(size_mm)
    if quantity is not None:
        tessera.quantity = validate_quantity(quantity)
    store.save()
    print(
        "Updated {0} - {1}, {2} mm, {3} pieces ({4} pieces in total)".format(
            tessera.name,
            tessera.color,
            format_number(tessera.size_mm),
            tessera.quantity,
            store.total_quantity(),
        )
    )
    return EXIT_OK


def _read_answer(question: str) -> str:
    sys.stdout.flush()  # the prompt must be visible before we wait for a line
    try:
        return input(question)
    except EOFError:
        return ""


def cmd_inventory_remove(store: Inventory, name: str, assume_yes: bool = False,
                         ask: Optional[Callable[[str], str]] = None) -> int:
    tessera = store.find(name)
    if tessera is None:
        raise TileBackError(
            "No tessera named '{0}' - run `{1} inventory list` to see the ones you "
            "have".format(name, PROG),
            EXIT_REFUSED,
        )
    if not assume_yes:
        if ask is None and not sys.stdin.isatty():
            raise TileBackError(
                "{0} ({1} pieces) not removed - stdin is not interactive, re-run with "
                "--yes to confirm".format(tessera.name, tessera.quantity),
                EXIT_REFUSED,
            )
        answer = (ask or _read_answer)(
            "Remove {0} ({1} pieces)? [y/N] ".format(tessera.name, tessera.quantity)
        )
        if answer.strip().lower() not in ("y", "yes"):
            print("Kept {0}.".format(tessera.name))
            return EXIT_OK
    store.tesserae.remove(tessera)
    store.save()
    print(
        "Removed {0} - {1}, {2} pieces in total".format(
            tessera.name,
            describe_count(len(store.tesserae)),
            store.total_quantity(),
        )
    )
    return EXIT_OK


def cmd_grout_list() -> int:
    heading("Grout mix reference")
    rule()
    for index, recipe in enumerate(GROUT_RECIPES):
        if index:
            print()
        print("{0} - {1}".format(recipe.key, recipe.name))
        print(
            "  cement:sand:water  {0}   working time  {1} min".format(
                recipe.parts, recipe.working_time_min
            )
        )
        print("  consistency        {0}".format(recipe.consistency))
        print("  best for           {0}".format(recipe.best_for))
    return EXIT_OK


def cmd_grout_ratio(recipe_key: str) -> int:
    recipe = resolve_recipe(recipe_key)
    heading("Grout recipe: {0} ({1})".format(recipe.name, recipe.key))
    rule()
    print("  ratio         {0} cement:sand:water".format(recipe.parts))
    print("  working time  {0} min".format(recipe.working_time_min))
    print("  consistency   {0}".format(recipe.consistency))
    print("  best for      {0}".format(recipe.best_for))
    return EXIT_OK


@dataclass(frozen=True)
class EstimateInput:
    width_m: Optional[float] = None
    height_m: Optional[float] = None
    count: Optional[int] = None
    size_mm: Optional[float] = None
    joint_mm: float = 3.0
    waste_pct: float = 0.0
    recipe_key: Optional[str] = None


def cmd_area_estimate(request: EstimateInput) -> int:
    has_surface = request.width_m is not None or request.height_m is not None
    has_count = request.count is not None or request.size_mm is not None
    if has_surface and has_count:
        raise TileBackError(
            "Use either --width/--height or --count/--size, not both", EXIT_USAGE
        )
    if not has_surface and not has_count:
        raise TileBackError(
            "Nothing to estimate - pass --width and --height, or --count and --size "
            "(see `{0} area estimate --help`)".format(PROG),
            EXIT_USAGE,
        )
    waste = validate_waste(request.waste_pct)
    if has_surface:
        return _estimate_surface(request, waste)
    return _estimate_from_count(request, waste)


def _estimate_surface(request: EstimateInput, waste_pct: float) -> int:
    if request.width_m is None or request.height_m is None:
        raise TileBackError(
            "Surface mode needs both --width and --height (metres)", EXIT_USAGE
        )
    width = validate_dimension(request.width_m, "width")
    height = validate_dimension(request.height_m, "height")
    area = surface_area_m2(width, height)
    heading("Area estimate - surface")
    rule()
    print("  width         {0} m".format(format_number(width)))
    print("  height        {0} m".format(format_number(height)))
    print("  area          {0} m2".format(format_number(area)))
    if waste_pct:
        print("  waste         {0}%".format(format_number(waste_pct)))
        print("  area + waste  {0} m2".format(format_number(with_waste(area, waste_pct))))
    print(
        "  tessera mode  add --count and --size for tessera counts and grout volume"
    )
    return EXIT_OK


def _estimate_from_count(request: EstimateInput, waste_pct: float) -> int:
    if request.count is None or request.size_mm is None:
        raise TileBackError(
            "Tessera mode needs both --count and --size (millimetres)", EXIT_USAGE
        )
    count = validate_count(request.count)
    size = validate_size(request.size_mm)
    joint = validate_joint(request.joint_mm)
    area = tessera_area_m2(count, size, joint, waste_pct)
    priced_count = tessera_count_with_waste(count, waste_pct)
    grout_kg = grout_volume_kg(area, joint, size)
    recipe = (
        resolve_recipe(request.recipe_key)
        if request.recipe_key
        else recipe_for_joint(joint)
    )
    heading("Area estimate - tessera count")
    rule()
    print("  tessera count {0}".format(count))
    print("  tessera size  {0} mm".format(format_number(size)))
    print("  joint gap     {0} mm".format(format_number(joint)))
    print("  waste         {0}%".format(format_number(waste_pct)))
    print("  covered area  {0} m2".format(format_number(area)))
    print("  tesserae with waste  {0}".format(priced_count))
    print("  grout volume  {0} kg".format(format_number(grout_kg)))
    print(
        "  grout mix     {0} - {1} cement:sand:water, {2} min working time".format(
            recipe.name, recipe.parts, recipe.working_time_min
        )
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Demo seed (idempotent sample inventory)
# --------------------------------------------------------------------------- #

DEMO_TESSERAE: Sequence[tuple] = (
    ("Amber", "#C77B2E", 10.0, 320),
    ("Basalt", "#3B3A3C", 20.0, 180),
    ("Bone", "#E8E0CE", 10.0, 240),
    ("Chalk White", "#F4F1E8", 15.0, 400),
    ("Cobalt", "#0047AB", 10.0, 250),
    ("Copper Patina", "#5C8A72", 15.0, 90),
    ("Deep Teal", "#12525C", 20.0, 140),
    ("Ivory", "#F0E6D2", 20.0, 160),
    ("Light blue-grey", "#9BA9B4", 10.0, 75),
    ("Moss", "#5B6E3C", 15.0, 210),
    ("Ochre", "#C08A2E", 20.0, 130),
    ("Poppy Red", "#B23A2E", 10.0, 275),
    ("Rose Quartz", "#D8A7A0", 15.0, 60),
    ("Rust Umber", "#7A4A2B", 20.0, 110),
    ("Sea Glass", "#8FC1B5", 15.0, 195),
    ("Slate Grey", "#6E7378", 20.0, 150),
    ("Smalti Midnight", "#1E2A44", 10.0, 500),
    ("Terracotta", "#B4653C", 20.0, 120),
    ("Vanilla Onyx", "#EFE3C4", 15.0, 85),
    ("Verdigris", "#3F8F7B", 10.0, 165),
)


def cmd_seed(store: Inventory) -> int:
    added = 0
    for name, color, size_mm, quantity in DEMO_TESSERAE:
        if store.find(name) is not None:
            continue
        store.tesserae.append(Tessera(name, color, float(size_mm), int(quantity)))
        added += 1
    if added:
        store.save()
    print(
        "Demo inventory ready at {0} - {1} tesserae, {2} pieces in total "
        "({3} added)".format(
            store.path, len(store.tesserae), store.total_quantity(), added
        )
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Interactive menu
# --------------------------------------------------------------------------- #

MENU_ITEMS: Sequence[tuple] = (
    ("Inventory", "List, add, update and remove tessera colors"),
    ("Grout ratio", "Built-in grout mixes with ratio, working time and consistency"),
    ("Area estimator", "Tile and grout needs from a surface or a tessera count"),
    ("Quit", "Leave TileBack"),
)


def print_main_menu(store: Inventory) -> None:
    heading("TileBack - mosaic tesserae, grout mixes and area estimates")
    rule("=")
    if store.tesserae:
        print(
            "{0} tesserae stored, {1} pieces - data file: {2}".format(
                len(store.tesserae), store.total_quantity(), store.path.name
            )
        )
    else:
        print("No tesserae yet - press 1 to add your first color")
    print()
    for index, (title, description) in enumerate(MENU_ITEMS, start=1):
        print("  {0}. {1:<16} {2}".format(index, title, description))
    print()
    print(
        "Direct commands: {0} --help  |  {0} inventory list  |  {0} grout list  |  "
        "{0} area estimate --help".format(PROG)
    )


def _ask(prompt: str) -> str:
    sys.stdout.flush()  # a piped or recorded session must see the prompt first
    return input(prompt)


def _ask_number(prompt: str, label: str, cast: Callable[[str], Any]) -> Any:
    raw = _ask(prompt).strip()
    if not raw:
        raise TileBackError("{0} is required".format(label), EXIT_USAGE)
    try:
        return cast(raw)
    except ValueError:
        raise TileBackError(
            "{0} must be a number, got '{1}'".format(label, raw), EXIT_USAGE
        )


def _choose(question: str) -> Optional[int]:
    """Read a menu number. None means "leave"; -1 means "not a number, ask again"."""
    raw = _ask(question).strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return -1


def _guard(action: Callable[[], int]) -> None:
    """Run a menu action, turning one-line errors into one-line messages."""
    try:
        action()
    except TileBackError as exc:
        print(exc.message, file=sys.stderr)


def menu_inventory(store: Inventory) -> None:
    while True:
        print()
        heading("Tessera inventory")
        print("  1. List tesserae")
        print("  2. Add a tessera")
        print("  3. Update a tessera")
        print("  4. Remove a tessera")
        print("  5. Back to the main menu")
        choice = _choose("Choose 1-5: ")
        if choice in (5, None):
            return
        if choice == 1:
            _guard(lambda: cmd_inventory_list(store))
        elif choice == 2:
            _guard(lambda: _menu_add(store))
        elif choice == 3:
            _guard(lambda: _menu_update(store))
        elif choice == 4:
            _guard(lambda: _menu_remove(store))
        else:
            print("Enter a number from 1 to 5", file=sys.stderr)


def _menu_add(store: Inventory) -> int:
    name = _ask("Name (e.g. Cobalt): ")
    color = _ask("Color (#RRGGBB or a name): ")
    size = _ask_number("Size in mm (e.g. 10): ", "Size", float)
    quantity = _ask_number("Quantity (e.g. 250): ", "Quantity", int)
    return cmd_inventory_add(store, name, color, size, quantity)


def _menu_update(store: Inventory) -> int:
    name = _ask("Name of the tessera to update: ").strip()
    print("Leave a field blank to keep its current value.")
    color = _ask("New color: ").strip()
    size_raw = _ask("New size in mm: ").strip()
    qty_raw = _ask("New quantity: ").strip()
    size_mm = None
    quantity = None
    if size_raw:
        try:
            size_mm = float(size_raw)
        except ValueError:
            raise TileBackError(
                "Size must be a number, got '{0}'".format(size_raw), EXIT_USAGE
            )
    if qty_raw:
        try:
            quantity = int(qty_raw)
        except ValueError:
            raise TileBackError(
                "Quantity must be a whole number, got '{0}'".format(qty_raw), EXIT_USAGE
            )
    return cmd_inventory_update(
        store, name, color or None, size_mm, quantity
    )


def _menu_remove(store: Inventory) -> int:
    name = _ask("Name of the tessera to remove: ").strip()
    return cmd_inventory_remove(store, name)


def menu_grout() -> None:
    _guard(cmd_grout_list)
    print()
    key = _ask("Recipe for the full detail (blank returns to the menu): ").strip()
    if key:
        _guard(lambda: cmd_grout_ratio(key))


def menu_area() -> None:
    while True:
        print()
        heading("Area estimator")
        print("  1. Surface size - width x height")
        print("  2. Tessera count - count, size, joint gap and waste")
        print("  3. Back to the main menu")
        print("  Example 1: 1.2 wide, 0.8 high")
        print("  Example 2: 400 tesserae, 20 mm, 3 mm joints, 10% waste")
        choice = _choose("Choose 1-3: ")
        if choice in (3, None):
            return
        if choice == 1:
            _guard(lambda: _menu_area_surface())
        elif choice == 2:
            _guard(lambda: _menu_area_count())
        else:
            print("Enter a number from 1 to 3", file=sys.stderr)


def _menu_area_surface() -> int:
    width = _ask_number("Width in metres (e.g. 1.2): ", "width", float)
    height = _ask_number("Height in metres (e.g. 0.8): ", "height", float)
    waste_raw = _ask("Waste percent [0]: ").strip()
    waste = 0.0
    if waste_raw:
        try:
            waste = float(waste_raw)
        except ValueError:
            raise TileBackError(
                "Waste percent must be a number, got '{0}'".format(waste_raw), EXIT_USAGE
            )
    return cmd_area_estimate(
        EstimateInput(width_m=width, height_m=height, waste_pct=waste)
    )


def _menu_area_count() -> int:
    count = _ask_number("Tessera count (e.g. 400): ", "Tessera count", int)
    size = _ask_number("Tessera size in mm (e.g. 20): ", "Tessera size", float)
    joint = _ask_number("Joint gap in mm (e.g. 3): ", "Joint gap", float)
    waste_raw = _ask("Waste percent [10]: ").strip() or "10"
    try:
        waste = float(waste_raw)
    except ValueError:
        raise TileBackError(
            "Waste percent must be a number, got '{0}'".format(waste_raw), EXIT_USAGE
        )
    return cmd_area_estimate(
        EstimateInput(
            count=count,
            size_mm=size,
            joint_mm=joint,
            waste_pct=waste,
        )
    )


def run_menu() -> int:
    store = open_inventory()
    print_main_menu(store)
    if not sys.stdin.isatty():
        print()
        print(
            "Non-interactive session - the menu closed. Run `{0} inventory list`, "
            "`{0} grout list` or `{0} area estimate --help`.".format(PROG)
        )
        return EXIT_OK
    try:
        while True:
            print()
            choice = _choose("Choose 1-4: ")
            if choice in (4, None):
                print("Goodbye.")
                return EXIT_OK
            if choice == 1:
                menu_inventory(store)
            elif choice == 2:
                _guard(menu_grout)
            elif choice == 3:
                _guard(menu_area)
            else:
                print("Enter a number from 1 to 4", file=sys.stderr)
    except (EOFError, KeyboardInterrupt):
        print()
        print("Goodbye.")
        return EXIT_OK


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #


class TileBackParser(argparse.ArgumentParser):
    """ArgumentParser that fails with one line and no usage dump or traceback."""

    def error(self, message: str) -> None:
        self.exit(
            EXIT_USAGE,
            "{0}: {1} (see `{0} --help`)\n".format(PROG, message),
        )


def build_parser() -> argparse.ArgumentParser:
    parser = TileBackParser(
        prog=PROG,
        description=(
            "TileBack - mosaic tesserae inventory, grout mix reference and "
            "pattern area estimator."
        ),
        epilog=(
            "examples:\n"
            "  {0} inventory add --name Cobalt --color '#0047AB' --size 10 --qty 250\n"
            "  {0} inventory list\n"
            "  {0} inventory update --name Cobalt --qty 300\n"
            "  {0} inventory remove --name Cobalt --yes\n"
            "  {0} grout list\n"
            "  {0} grout ratio --recipe standard\n"
            "  {0} area estimate --width 1.2 --height 0.8\n"
            "  {0} area estimate --count 400 --size 20 --joint 3 --waste 10\n"
            "  {0}                       (interactive menu)\n"
            "data file: {1} (beside the script)\n"
        ).format(PROG, DATA_FILENAME),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version="{0} {1}".format(PROG, VERSION)
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="plain text output, no ANSI colour (also honours NO_COLOR)",
    )

    groups = parser.add_subparsers(dest="group", metavar="command", required=True)

    inventory = groups.add_parser(
        "inventory",
        help="Track the tesserae you own",
        description="List, add, update and remove tessera colors.",
        epilog=(
            "examples:\n"
            "  {0} inventory list\n"
            "  {0} inventory add --name Cobalt --color '#0047AB' --size 10 --qty 250\n"
            "  {0} inventory update --name Cobalt --qty 300\n"
            "  {0} inventory remove --name Cobalt --yes\n"
        ).format(PROG),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    inventory_commands = inventory.add_subparsers(
        dest="command", metavar="action", required=True
    )

    list_parser = inventory_commands.add_parser(
        "list", help="List tesserae alphabetically with the total quantity"
    )
    list_parser.set_defaults(handler=_handle_inventory_list)

    add_parser = inventory_commands.add_parser(
        "add", help="Add a tessera color with size and quantity"
    )
    add_parser.add_argument("--name", required=True, help="unique name, e.g. Cobalt")
    add_parser.add_argument(
        "--color", required=True, help="hex value like '#0047AB' or a color name"
    )
    add_parser.add_argument(
        "--size", required=True, type=float, help="tessera size in millimetres"
    )
    add_parser.add_argument(
        "--qty", required=True, type=int, help="how many pieces you own"
    )
    add_parser.set_defaults(handler=_handle_inventory_add)

    update_parser = inventory_commands.add_parser(
        "update", help="Change color, size or quantity of an existing tessera"
    )
    update_parser.add_argument("--name", required=True, help="name of the tessera")
    update_parser.add_argument("--color", help="new color")
    update_parser.add_argument("--size", type=float, help="new size in millimetres")
    update_parser.add_argument("--qty", type=int, help="new quantity")
    update_parser.set_defaults(handler=_handle_inventory_update)

    remove_parser = inventory_commands.add_parser(
        "remove", help="Remove a tessera by name after a y/N confirmation"
    )
    remove_parser.add_argument("--name", required=True, help="name of the tessera")
    remove_parser.add_argument(
        "--yes", action="store_true", help="skip the y/N confirmation prompt"
    )
    remove_parser.set_defaults(handler=_handle_inventory_remove)

    grout = groups.add_parser(
        "grout",
        help="Look up built-in grout mix ratios",
        description="Built-in grout mix ratios, working times and consistency notes.",
        epilog=(
            "examples:\n"
            "  {0} grout list\n"
            "  {0} grout ratio --recipe standard\n"
        ).format(PROG),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    grout_commands = grout.add_subparsers(
        dest="command", metavar="action", required=True
    )

    grout_list_parser = grout_commands.add_parser(
        "list", help="Print every built-in recipe with ratio and working time"
    )
    grout_list_parser.set_defaults(handler=_handle_grout_list)

    grout_ratio_parser = grout_commands.add_parser(
        "ratio", help="Print one recipe's ratio, working time and consistency"
    )
    grout_ratio_parser.add_argument(
        "--recipe",
        required=True,
        help="recipe key: " + recipe_keys_text(),
    )
    grout_ratio_parser.set_defaults(handler=_handle_grout_ratio)

    area = groups.add_parser(
        "area",
        help="Estimate tile and grout for a pattern",
        description=(
            "Estimate covered area, required tesserae and grout volume, either from "
            "a surface size or from a tessera count."
        ),
        epilog=(
            "examples:\n"
            "  {0} area estimate --width 1.2 --height 0.8\n"
            "  {0} area estimate --count 400 --size 20 --joint 3 --waste 10\n"
        ).format(PROG),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    area_commands = area.add_subparsers(dest="action", metavar="action", required=True)

    estimate_parser = area_commands.add_parser(
        "estimate",
        help="Estimate area, tessera count and grout volume",
        description=(
            "Surface mode: --width and --height in metres.\n"
            "Tessera mode: --count, --size, --joint and --waste in millimetres "
            "and percent."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    estimate_parser.add_argument("--width", type=float, help="surface width in metres")
    estimate_parser.add_argument("--height", type=float, help="surface height in metres")
    estimate_parser.add_argument("--count", type=int, help="how many tesserae")
    estimate_parser.add_argument("--size", type=float, help="tessera size in millimetres")
    estimate_parser.add_argument(
        "--joint", type=float, default=3.0, help="joint gap in millimetres (default 3)"
    )
    estimate_parser.add_argument(
        "--waste", type=float, default=0.0, help="waste percent (default 0)"
    )
    estimate_parser.add_argument(
        "--recipe",
        help="grout recipe key (default: picked from the joint gap)",
    )
    estimate_parser.set_defaults(handler=_handle_area_estimate)

    menu_parser = groups.add_parser(
        "menu", help="Open the numbered interactive menu (same as running bare)"
    )
    menu_parser.set_defaults(handler=None)

    seed_parser = groups.add_parser(
        "seed", help="Add the sample demo inventory (idempotent)"
    )
    seed_parser.set_defaults(handler=_handle_seed)

    return parser


# --------------------------------------------------------------------------- #
# argparse handlers - thin adapters over the shared command layer
# --------------------------------------------------------------------------- #


def _handle_inventory_list(_args: argparse.Namespace) -> int:
    return cmd_inventory_list(open_inventory())


def _handle_inventory_add(args: argparse.Namespace) -> int:
    return cmd_inventory_add(open_inventory(), args.name, args.color, args.size, args.qty)


def _handle_inventory_update(args: argparse.Namespace) -> int:
    return cmd_inventory_update(
        open_inventory(), args.name, args.color, args.size, args.qty
    )


def _handle_inventory_remove(args: argparse.Namespace) -> int:
    return cmd_inventory_remove(open_inventory(), args.name, assume_yes=args.yes)


def _handle_grout_list(_args: argparse.Namespace) -> int:
    return cmd_grout_list()


def _handle_grout_ratio(args: argparse.Namespace) -> int:
    return cmd_grout_ratio(args.recipe)


def _handle_area_estimate(args: argparse.Namespace) -> int:
    return cmd_area_estimate(
        EstimateInput(
            width_m=args.width,
            height_m=args.height,
            count=args.count,
            size_mm=args.size,
            joint_mm=args.joint,
            waste_pct=args.waste,
            recipe_key=args.recipe,
        )
    )


def _handle_seed(_args: argparse.Namespace) -> int:
    return cmd_seed(open_inventory())


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    if not arguments:
        return run_menu()
    args = parser.parse_args(arguments)
    if args.no_color:
        PALETTE.enabled = False
    if args.group == "menu":
        return run_menu()
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except TileBackError as exc:
        print(exc.message, file=sys.stderr)
        return exc.code
    except BrokenPipeError:  # piping into `head` and friends
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
