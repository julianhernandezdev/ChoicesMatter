"""Guards for web/tokens.json and the files scripts/build_tokens.py generates from it.

- Drift: the committed theme CSS, token page and Godot stubs match a fresh build.
- Contrast: every declared fg/bg pair meets its WCAG minimum in every theme variant.
- Parity: every theme defines the same token names, so swapping stylesheets never
  leaves a var unset.
- Decisions pinned from the design checkpoints (burn-in is decor only, CRT endings
  differ by border style, Godot stubs are marked experimental).
"""
from __future__ import annotations

import copy
import re

import pytest

from scripts import build_tokens as bt

TOKENS = bt.load()


def test_generated_files_match_tokens() -> None:
    stale = bt.stale_files(bt.build_all(TOKENS))
    assert not stale, (
        "Generated files are stale; run `python scripts/build_tokens.py`: "
        + ", ".join(p.relative_to(bt.ROOT).as_posix() for p in stale)
    )


@pytest.mark.parametrize(
    "row",
    bt.contrast_results(TOKENS),
    ids=lambda r: f"{r['theme']}-{r['variant'] or 'base'}-{r['fg']}-on-{r['bg']}",
)
def test_contrast_pair_meets_minimum(row: dict) -> None:
    assert row["ok"], f"{row['fg_hex']} on {row['bg_hex']} is {row['ratio']:.2f}:1, needs {row['min']}:1"


def test_reader_body_ink_is_aaa_and_other_themes_body_is_aa() -> None:
    minimums = {(r["theme"], r["fg"], r["bg"]): r["min"] for r in bt.contrast_results(TOKENS)}
    assert minimums[("reader", "fg", "bg")] >= 7.0
    assert minimums[("terminal", "fg", "bg")] >= 4.5
    assert minimums[("crt", "fg", "bg")] >= 4.5


def test_every_theme_defines_the_same_css_vars() -> None:
    names = {theme: set(bt.css_var_names(TOKENS, theme)) for theme in TOKENS["themes"]}
    # Palette and phosphor vars are theme-private; everything else must match.
    shared = {theme: {n for n in v if not n.startswith(("--cm-palette-", "--cm-phosphor-"))} for theme, v in names.items()}
    first = next(iter(shared.values()))
    for theme, vars_ in shared.items():
        assert vars_ == first, f"{theme}: {sorted(vars_ ^ first)}"


def test_css_var_names_follow_cm_category_role() -> None:
    for theme in TOKENS["themes"]:
        for name in bt.css_var_names(TOKENS, theme):
            assert re.fullmatch(r"--cm-[a-z]+(-[a-z0-9]+)+", name), f"{theme}: {name}"


def test_crt_defines_every_phosphor_variant() -> None:
    css = bt.build_css(TOKENS, "crt")
    for variant in ("amber", "green", "white"):
        assert f':root[data-phosphor="{variant}"]' in css


def test_burn_in_is_only_used_as_decor() -> None:
    # Burn-in is under 3:1, so it may never carry meaning (borders, text).
    users = [name for name, value in TOKENS["themes"]["crt"]["color"].items() if "{phosphor.burn}" in value]
    assert users == ["decor"]


def test_crt_endings_differ_by_border_style_not_colour() -> None:
    comp = TOKENS["themes"]["crt"]["component"]
    styles = [comp[f"ending-{k}-border"].split()[1] for k in ("good", "neutral", "bad")]
    assert len(set(styles)) == 3
    assert len({comp[f"ending-{k}-fg"] for k in ("good", "neutral", "bad")}) == 1


def test_crt_choice_numbers_default_to_normal_phosphor() -> None:
    assert TOKENS["themes"]["crt"]["component"]["choice-num"] == "{color.fg}"
    assert TOKENS["themes"]["crt"]["color"]["fg"] == "{phosphor.normal}"


def test_godot_stubs_are_marked_experimental() -> None:
    stubs = {p: t for p, t in bt.build_all(TOKENS).items() if p.suffix == ".tres"}
    assert len(stubs) == 5
    for path, text in stubs.items():
        assert text.startswith('[gd_resource type="Theme" format=3]'), path.name
        assert "EXPERIMENTAL" in text, path.name


def test_unknown_reference_is_rejected() -> None:
    bad = copy.deepcopy(TOKENS)
    bad["themes"]["terminal"]["color"]["fg"] = "{palette.terminal.nope}"
    with pytest.raises(bt.TokenError, match="unknown reference"):
        bt.validate(bad)


def test_reference_cycle_is_rejected() -> None:
    bad = copy.deepcopy(TOKENS)
    bad["themes"]["terminal"]["font"]["body"] = "{font.display}"
    with pytest.raises(bt.TokenError, match="cycle"):
        bt.validate(bad)


def test_missing_role_in_one_theme_is_rejected() -> None:
    bad = copy.deepcopy(TOKENS)
    del bad["themes"]["reader"]["color"]["echo"]
    with pytest.raises(bt.TokenError, match="names differ"):
        bt.validate(bad)


def test_check_mode_reports_clean_tree() -> None:
    assert bt.main(["--check"]) == 0
