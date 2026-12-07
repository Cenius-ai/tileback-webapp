"""TileBack test suite - one meaningful test per core capability.

Every test runs offline against a temporary data file (TILEBACK_DATA), so the
suite never touches the inventory that ships with the checkout.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tileback.py"

sys.path.insert(0, str(ROOT))

import tileback  # noqa: E402  (import after sys.path tweak)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def run_cli(args, data_file, stdin_text=""):
    """Run the real CLI in a subprocess against an isolated data file."""
    env = dict(os.environ)
    env["TILEBACK_DATA"] = str(data_file)
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + [str(arg) for arg in args],
        capture_output=True,
        text=True,
        input=stdin_text,
        env=env,
        cwd=str(ROOT),
    )


def metric(output: str, label: str) -> float:
    """Pull one rounded number out of a result block, e.g. `covered area`."""
    match = re.search(r"\b" + label + r"\s+([0-9]+(?:\.[0-9]+)?)", output)
    assert match is not None, "missing {0!r} in:\n{1}".format(label, output)
    return float(match.group(1))


def seed_three(data_file):
    """Cobalt, Amber and Bone - inserted out of alphabetical order on purpose."""
    for name, color, size, qty in (
        ("Cobalt", "#0047AB", 10, 250),
        ("Amber", "#C77B2E", 10, 320),
        ("Bone", "#E8E0CE", 10, 240),
    ):
        result = run_cli(
            ["inventory", "add", "--name", name, "--color", color,
             "--size", size, "--qty", qty],
            data_file,
        )
        assert result.returncode == 0, result.stderr


@pytest.fixture()
def data_file(tmp_path):
    return tmp_path / "tileback_data.json"


# --------------------------------------------------------------------------- #
# T1 - shell: menu, dispatch, defensive store
# --------------------------------------------------------------------------- #


def test_main_menu_lists_four_items_and_the_empty_prompt(tmp_path, capsys):
    store = tileback.Inventory(tmp_path / "tileback_data.json", [])
    tileback.print_main_menu(store)
    out = capsys.readouterr().out
    assert "1. Inventory" in out
    assert "2. Grout ratio" in out
    assert "3. Area estimator" in out
    assert "4. Quit" in out
    assert "No tesserae yet - press 1 to add your first color" in out
    assert "tileback inventory list" in out


def test_missing_data_file_warns_and_the_menu_still_draws(data_file, monkeypatch,
                                                         capsys):
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    assert tileback.main([]) == 0
    captured = capsys.readouterr()
    assert "No data file at" in captured.err
    assert str(data_file) in captured.err
    assert "1. Inventory" in captured.out
    assert not data_file.exists()


def test_corrupt_data_file_warns_and_the_menu_still_draws(data_file, monkeypatch,
                                                          capsys):
    data_file.write_text('{"tesserae": [ this is not json', encoding="utf-8")
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    assert tileback.main([]) == 0
    captured = capsys.readouterr()
    assert "is not valid JSON" in captured.err
    assert "1. Inventory" in captured.out
    store = tileback.load_inventory(data_file)
    assert store.tesserae == []


def test_unexpected_document_shape_starts_empty(data_file):
    data_file.write_text(json.dumps({"colors": []}), encoding="utf-8")
    store = tileback.load_inventory(data_file)
    assert store.tesserae == []
    assert store.warning is not None


def test_default_data_file_sits_beside_the_script(monkeypatch):
    monkeypatch.delenv("TILEBACK_DATA", raising=False)
    assert tileback.data_path() == SCRIPT.resolve().parent / "tileback_data.json"


def test_direct_subcommand_never_draws_the_menu(data_file):
    seed_three(data_file)
    result = run_cli(["inventory", "list"], data_file)
    assert result.returncode == 0
    assert "Choose 1-4" not in result.stdout
    assert "Leave TileBack" not in result.stdout
    assert "Amber" in result.stdout


def test_help_lists_every_subcommand_with_examples():
    result = run_cli(["--help"], ROOT / "tileback_data.json")
    assert result.returncode == 0
    out = result.stdout
    for fragment in (
        "inventory", "grout", "area",
        "inventory add --name Cobalt", "inventory list", "inventory update",
        "inventory remove", "grout list", "grout ratio --recipe standard",
        "area estimate --width 1.2 --height 0.8",
        "area estimate --count 400 --size 20",
    ):
        assert fragment in out, fragment


def test_version_flag():
    result = run_cli(["--version"], ROOT / "tileback_data.json")
    assert result.returncode == 0
    assert tileback.VERSION in result.stdout


# --------------------------------------------------------------------------- #
# T2 - tessera inventory
# --------------------------------------------------------------------------- #


def test_add_writes_the_entry_to_the_data_file(data_file):
    result = run_cli(
        ["inventory", "add", "--name", "Cobalt", "--color", "#0047AB",
         "--size", 10, "--qty", 250],
        data_file,
    )
    assert result.returncode == 0, result.stderr
    assert "Added Cobalt" in result.stdout
    assert data_file.exists()
    document = json.loads(data_file.read_text(encoding="utf-8"))
    assert document["version"] == 1
    assert document["tesserae"][0]["name"] == "Cobalt"
    assert document["tesserae"][0]["quantity"] == 250


def test_list_is_alphabetical_with_a_total_quantity_line(data_file):
    seed_three(data_file)
    result = run_cli(["inventory", "list"], data_file)
    assert result.returncode == 0
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    names = [line.split()[0] for line in lines if line[:1].isalpha()
             and line.split()[0] in {"Amber", "Bone", "Cobalt"}]
    assert names == ["Amber", "Bone", "Cobalt"]
    assert lines[-1] == "3 tesserae, 810 pieces in total"


def test_menu_and_subcommand_list_output_is_identical(data_file, monkeypatch,
                                                      capsys):
    seed_three(data_file)
    subprocess_result = run_cli(["inventory", "list"], data_file)
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    assert tileback.main(["inventory", "list"]) == 0
    in_process = capsys.readouterr().out
    assert in_process == subprocess_result.stdout


def test_duplicate_name_is_refused_case_insensitively(data_file):
    seed_three(data_file)
    before = data_file.read_text(encoding="utf-8")
    result = run_cli(
        ["inventory", "add", "--name", "cobalt", "--color", "#0047AB",
         "--size", 10, "--qty", 10],
        data_file,
    )
    assert result.returncode == 1
    assert "already in the inventory" in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert data_file.read_text(encoding="utf-8") == before


def test_update_quantity_moves_the_total_by_the_difference(data_file):
    seed_three(data_file)
    result = run_cli(
        ["inventory", "update", "--name", "Cobalt", "--qty", 300], data_file
    )
    assert result.returncode == 0, result.stderr
    listing = run_cli(["inventory", "list"], data_file)
    assert "300" in listing.stdout
    assert "860 pieces in total" in listing.stdout


def test_update_rejects_unknown_name_and_empty_change(data_file):
    seed_three(data_file)
    unknown = run_cli(["inventory", "update", "--name", "Nope", "--qty", 5], data_file)
    assert unknown.returncode == 1
    assert "No tessera named 'Nope'" in unknown.stderr
    empty = run_cli(["inventory", "update", "--name", "Cobalt"], data_file)
    assert empty.returncode == 2
    assert "Nothing to update" in empty.stderr


def test_remove_with_yes_deletes_and_persists(data_file):
    seed_three(data_file)
    result = run_cli(["inventory", "remove", "--name", "Cobalt", "--yes"], data_file)
    assert result.returncode == 0, result.stderr
    assert "Removed Cobalt" in result.stdout
    listing = run_cli(["inventory", "list"], data_file)
    assert "Cobalt" not in listing.stdout
    assert "2 tesserae, 560 pieces in total" in listing.stdout
    # A fresh load (a restart) still sees it gone.
    store = tileback.load_inventory(data_file)
    assert [tessera.name for tessera in store.tesserae] == ["Amber", "Bone"]


def test_remove_prompt_keeps_on_no_and_deletes_on_yes(data_file):
    seed_three(data_file)
    store = tileback.load_inventory(data_file)
    assert tileback.cmd_inventory_remove(store, "Cobalt", ask=lambda _q: "n") == 0
    assert store.find("Cobalt") is not None
    assert tileback.cmd_inventory_remove(store, "Cobalt", ask=lambda _q: "y") == 0
    assert store.find("Cobalt") is None
    assert tileback.load_inventory(data_file).find("Cobalt") is None


def test_remove_without_yes_on_a_pipe_refuses_instead_of_hanging(data_file):
    seed_three(data_file)
    result = run_cli(["inventory", "remove", "--name", "Cobalt"], data_file,
                     stdin_text="")
    assert result.returncode == 1
    assert "re-run with --yes" in result.stderr
    assert tileback.load_inventory(data_file).find("Cobalt") is not None


def test_add_rejects_bad_numbers_with_one_line(data_file):
    result = run_cli(
        ["inventory", "add", "--name", "Bad", "--color", "#0047AB",
         "--size", 10, "--qty", "abc"],
        data_file,
    )
    assert result.returncode == 2
    assert len(result.stderr.strip().splitlines()) == 1
    assert "Traceback" not in result.stderr
    zero = run_cli(
        ["inventory", "add", "--name", "Bad", "--color", "#0047AB",
         "--size", 0, "--qty", 5],
        data_file,
    )
    assert zero.returncode == 2
    assert "Size must be greater than zero" in zero.stderr


# --------------------------------------------------------------------------- #
# T3 - grout reference
# --------------------------------------------------------------------------- #


def test_grout_list_shows_every_recipe_with_parts_time_and_consistency():
    result = run_cli(["grout", "list"], ROOT / "tileback_data.json")
    assert result.returncode == 0
    out = result.stdout
    for recipe in tileback.GROUT_RECIPES:
        assert recipe.key in out
        assert recipe.parts in out
        assert "{0} min".format(recipe.working_time_min) in out
        assert recipe.consistency in out


def test_grout_ratio_prints_one_block():
    result = run_cli(["grout", "ratio", "--recipe", "standard"],
                     ROOT / "tileback_data.json")
    assert result.returncode == 0
    out = result.stdout
    recipe = tileback.RECIPE_BY_KEY["standard"]
    assert recipe.parts in out
    assert "{0} min".format(recipe.working_time_min) in out
    assert recipe.consistency in out


def test_grout_ratio_unknown_recipe_lists_the_valid_names():
    result = run_cli(["grout", "ratio", "--recipe", "unicorn"],
                     ROOT / "tileback_data.json")
    assert result.returncode == 1
    assert "Unknown recipe 'unicorn'" in result.stderr
    for recipe in tileback.GROUT_RECIPES:
        assert recipe.key in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1


# --------------------------------------------------------------------------- #
# T4 - area estimator
# --------------------------------------------------------------------------- #


def test_surface_mode_reports_area_in_m2():
    result = run_cli(["area", "estimate", "--width", 1.2, "--height", 0.8],
                     ROOT / "tileback_data.json")
    assert result.returncode == 0
    assert "0.96 m2" in result.stdout
    assert "1.2 m" in result.stdout
    assert "0.8 m" in result.stdout


def test_tessera_mode_reports_area_count_with_waste_and_grout():
    result = run_cli(
        ["area", "estimate", "--count", 400, "--size", 20, "--joint", 3,
         "--waste", 10],
        ROOT / "tileback_data.json",
    )
    assert result.returncode == 0
    out = result.stdout
    assert "0.23 m2" in out
    assert "440" in out
    assert "kg" in out
    assert "cement:sand:water" in out


def test_waste_increases_area_and_grout_volume():
    base = run_cli(["area", "estimate", "--count", 400, "--size", 20,
                    "--joint", 3, "--waste", 0], ROOT / "tileback_data.json").stdout
    waste = run_cli(["area", "estimate", "--count", 400, "--size", 20,
                     "--joint", 3, "--waste", 25], ROOT / "tileback_data.json").stdout
    assert metric(base, "covered area") < metric(waste, "covered area")
    assert metric(base, "grout volume") < metric(waste, "grout volume")


def test_area_math_is_sane():
    assert tileback.tessera_count_with_waste(400, 10) == 440
    assert tileback.tessera_count_with_waste(400, 0) == 400
    area = tileback.tessera_area_m2(400, 20, 3, 10)
    assert 0.22 < area < 0.24
    grout = tileback.grout_volume_kg(area, 3, 20)
    assert 0.9 < grout < 1.4


def test_non_positive_width_is_refused_with_exit_two():
    result = run_cli(["area", "estimate", "--width", -1, "--height", 0.8],
                     ROOT / "tileback_data.json")
    assert result.returncode == 2
    assert "width must be greater than zero" in result.stderr
    assert "m2" not in result.stdout


def test_zero_joint_is_refused_and_prints_no_grout_volume():
    result = run_cli(
        ["area", "estimate", "--count", 400, "--size", 20, "--joint", 0,
         "--waste", 10],
        ROOT / "tileback_data.json",
    )
    assert result.returncode == 2
    assert "Joint gap must be greater than zero" in result.stderr
    assert "grout volume" not in result.stdout


def test_absurd_area_values_are_refused():
    huge = run_cli(["area", "estimate", "--width", 500, "--height", 1],
                   ROOT / "tileback_data.json")
    assert huge.returncode == 2
    assert "m or less" in huge.stderr
    missing = run_cli(["area", "estimate", "--width", 1.2],
                      ROOT / "tileback_data.json")
    assert missing.returncode == 2
    assert "needs both --width and --height" in missing.stderr


def test_estimator_picks_the_recipe_that_suits_the_joint():
    tight = run_cli(["area", "estimate", "--count", 100, "--size", 8,
                     "--joint", 1, "--waste", 5], ROOT / "tileback_data.json")
    assert "Fine detail grout" in tight.stdout
    wide = run_cli(["area", "estimate", "--count", 100, "--size", 20,
                    "--joint", 8, "--waste", 5], ROOT / "tileback_data.json")
    assert "Wide joint grout" in wide.stdout


# --------------------------------------------------------------------------- #
# Seed and persistence
# --------------------------------------------------------------------------- #


def test_seed_is_idempotent_and_fills_the_inventory(data_file):
    first = run_cli(["seed"], data_file)
    assert first.returncode == 0
    assert "20 tesserae" in first.stdout
    second = run_cli(["seed"], data_file)
    assert second.returncode == 0
    assert "(0 added)" in second.stdout
    store = tileback.load_inventory(data_file)
    assert len(store.tesserae) == len(tileback.DEMO_TESSERAE)


def test_unknown_flag_exits_two_without_a_traceback():
    result = run_cli(["area", "estimate", "--qty", 5], ROOT / "tileback_data.json")
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1


# --------------------------------------------------------------------------- #
# The menu must drive exactly the same command layer as the subcommands
# --------------------------------------------------------------------------- #


class _TtyStdin:
    """Minimal stand-in so run_menu believes a human is at the keyboard."""

    def isatty(self) -> bool:
        return True

    def readline(self) -> str:  # pragma: no cover - input() is patched below
        return ""


def _drive_menu(monkeypatch, answers):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))
    monkeypatch.setattr(sys, "stdin", _TtyStdin())


def test_menu_add_then_list_uses_the_shared_command_layer(data_file, monkeypatch,
                                                         capsys):
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    _drive_menu(monkeypatch, ["1", "2", "Teal", "#123456", "10", "25", "1", "5", "4"])
    assert tileback.main([]) == 0
    out = capsys.readouterr().out
    assert "Added Teal - #123456, 10 mm, 25 pieces" in out
    store = tileback.load_inventory(data_file)
    assert store.find("Teal").quantity == 25


def test_menu_remove_answering_no_keeps_the_entry(data_file, monkeypatch, capsys):
    seed_three(data_file)
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    _drive_menu(monkeypatch, ["1", "4", "Cobalt", "n", "5", "4"])
    assert tileback.main([]) == 0
    assert "Kept Cobalt." in capsys.readouterr().out
    assert tileback.load_inventory(data_file).find("Cobalt") is not None


def test_menu_honours_a_bad_choice_without_quitting(data_file, monkeypatch, capsys):
    seed_three(data_file)
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    _drive_menu(monkeypatch, ["nope", "9", "4"])
    assert tileback.main([]) == 0
    captured = capsys.readouterr()
    assert "Goodbye." in captured.out
    assert captured.err.count("Enter a number from 1 to 4") == 2


def test_menu_grout_detail_matches_the_direct_command(data_file, monkeypatch,
                                                      capsys):
    monkeypatch.setenv("TILEBACK_DATA", str(data_file))
    _drive_menu(monkeypatch, ["2", "standard", "4"])
    assert tileback.main([]) == 0
    menu_out = capsys.readouterr().out
    detail = menu_out.split("Grout recipe:")[1].split("Choose 1-4")[0]
    direct = run_cli(["grout", "ratio", "--recipe", "standard"], data_file).stdout
    direct_block = direct.split("Grout recipe:")[1]
    assert direct_block.strip() in detail.strip()
