"""scripts/validate_story.py quotes story text in what it prints: unknown keys, node ids, flag
and export names, file names, and the labels and targets a StoryValidationError names. A
control character in that text must be printed as a visible escape such as \\u001b, so a
crafted story cannot drive the terminal (hide the lines after it, clear the screen, retitle
the window).

Where StoryLoader also rejects control characters at load, most of these stories stop there
instead, with an ERROR that shows the character in the same \\u001b form. So each test checks
only what holds either way: no raw control character in the output, the escape is shown, an
ERROR line is printed where the story has an error, and the exit code where both agree."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "validate_story.py"

# What a terminal could act on: C0 controls other than tab and newline, DEL, C1 controls.
RAW_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")

HYPERLINK = "\x1b]8;;https://example.invalid/\x1b\\click\x1b]8;;\x1b\\"  # OSC 8
HYPERLINK_SHOWN = "\\u001b]8;;https://example.invalid/\\u001b\\click\\u001b]8;;\\u001b\\"


def _story(tmp_path: Path, nodes: dict, name: str = "crafted.json", **meta: str) -> Path:
    data = {
        "meta": {
            "id": "crafted", "title": "Crafted", "version": "1.0", "author": "Tester",
            "start_node": "start", **meta,
        },
        "nodes": nodes,
    }
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")  # control characters land as \u001b etc.
    return path


def _run(*paths: Path) -> subprocess.CompletedProcess:
    """Run the validator as an author would, with UTF-8 output so every platform prints the same."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *(str(p) for p in paths)],
        capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        cwd=SCRIPT.parent.parent, timeout=60,
    )


def _stdout(result: subprocess.CompletedProcess) -> str:
    assert result.stderr == b"", result.stderr
    # Windows ends lines with \r\n; any other \r would be a raw control character.
    return result.stdout.decode("utf-8").replace("\r\n", "\n")


def _error_lines(out: str) -> list[str]:
    return [line for line in out.split("\n") if line.startswith("  ERROR ")]


def test_conceal_code_in_an_unknown_key_is_shown_and_the_error_line_stays_visible(
    tmp_path: Path,
) -> None:
    # ESC [8m switches on "conceal": printed raw, it hid every line after it, ERROR included.
    path = _story(
        tmp_path,
        {
            "start": {"text": "Hi.", "choices": [{"label": "Go", "next": "stuck"}]},
            "stuck": {"text": "No way out.", "choices": []},
        },
        **{"\x1b[8m": ""},
    )

    result = _run(path)
    out = _stdout(result)

    assert not RAW_CONTROL.search(out), repr(out)
    assert "'\\u001b[8m'" in out
    assert _error_lines(out), repr(out)
    assert result.returncode == 1


def test_screen_clear_in_a_choice_label_is_shown_in_the_load_error(tmp_path: Path) -> None:
    path = _story(
        tmp_path, {"start": {"text": "Hi.", "choices": [{"label": "Wipe\x1b[2J", "next": "gone\x07"}]}}
    )

    result = _run(path)
    out = _stdout(result)

    assert not RAW_CONTROL.search(out), repr(out)
    [error] = _error_lines(out)
    assert error.startswith("  ERROR 'crafted.json': ")
    assert "\\u001b" in error
    assert result.returncode == 1


def test_hyperlink_code_in_a_node_id_is_shown(tmp_path: Path) -> None:
    path = _story(
        tmp_path,
        {
            "start": {"text": "Hi.", "choices": [{"label": "End", "next": "end"}]},
            "end": {"text": "Bye.", "choices": [], "is_ending": True},
            HYPERLINK: {"text": "Nobody comes here.", "choices": [], "is_ending": True, "sceen": "x"},
        },
    )

    out = _stdout(_run(path))

    assert not RAW_CONTROL.search(out), repr(out)
    assert f"node '{HYPERLINK_SHOWN}'" in out


def test_c1_control_codes_in_a_choice_key_and_a_flag_name_are_shown(tmp_path: Path) -> None:
    # U+009B is a one-character CSI, the same as ESC [ on terminals that honour C1 codes.
    # One file each, so a loader that stops at the first bad character still reports both.
    end = {"text": "Bye.", "choices": [], "is_ending": True}
    in_key = _story(
        tmp_path,
        {"start": {"text": "Hi.", "choices": [{"label": "End", "next": "end", "\x9b2J": 1}]}, "end": end},
        name="key.json",
    )
    in_flag = _story(
        tmp_path,
        {
            "start": {
                "text": "Hi.",
                "choices": [{"label": "End", "next": "end", "requires": {"\x9b8m": True}}],
            },
            "end": end,
        },
        name="flag.json",
    )

    out = _stdout(_run(in_key, in_flag))

    assert not RAW_CONTROL.search(out), repr(out)
    assert "\\u009b2J" in out
    assert "\\u009b8m" in out


def test_window_title_code_in_a_saga_export_is_shown(make_chapter) -> None:
    title = "\x1b]0;All stories OK\x07"  # OSC 0, ended by BEL: sets the window title
    a = make_chapter("a", {"e": {"next_story": "b", "exports": [title]}}, saga_id="s", saga_title="S")
    b = make_chapter("b", {"e": {"saga_end": True}}, saga_id="s")

    out = _stdout(_run(a, b))

    assert not RAW_CONTROL.search(out), repr(out)
    assert "\\u001b" in out


def test_c1_control_in_a_file_name_is_shown(valid_story_path: Path) -> None:
    # U+009B is allowed in file names on Windows, Linux and macOS alike.
    path = valid_story_path.rename(valid_story_path.with_name("story\x9b2J.json"))
    shown = str(path).replace("\x9b", "\\u009b")

    result = _run(path)
    out = _stdout(result)

    assert not RAW_CONTROL.search(out), repr(out)
    assert out == f"Validating {shown} ... OK\n"
    assert result.returncode == 0


def test_tab_and_newline_are_printed_as_before(tmp_path: Path) -> None:
    path = _story(
        tmp_path,
        {"start": {"text": "Hi.", "choices": [{"label": "Two\tcolumns\nand two lines", "next": "nowhere"}]}},
    )

    result = _run(path)
    out = _stdout(result)

    assert out.endswith(
        "  ERROR 'crafted.json': node 'start' choice 'Two\tcolumns\nand two lines' "
        "references nonexistent node 'nowhere'\n"
    ), repr(out)
    assert result.returncode == 1


def test_a_legitimate_story_prints_exactly_what_it_printed_before(
    tmp_path: Path, valid_story_path: Path, make_chapter
) -> None:
    # Ordinary findings, a did-you-mean hint, non-ASCII text and every kind of line main() prints.
    # The expected bytes are what the validator printed for these files before this change.
    typos = _story(
        tmp_path,
        {
            "start": {"text": "Hi.", "choices": [{"label": "Go", "next": "stuck"}]},
            "stuck": {"text": "No way out.", "choices": []},
            "café — fin 🌙": {"text": "Nobody comes here.", "choices": [], "is_ending": True},
        },
        name="typos.json",
        auther="Tester",
    )
    lone = make_chapter("lone", {"e": {"saga_end": True}}, saga_id="solo")
    expected = (
        f"Validating {valid_story_path} ... OK\n"
        f"Validating {typos} ... \n"
        "  WARN  meta: unknown key 'auther' is ignored - did you mean 'author'?\n"
        "  WARN  unreachable node: 'café — fin 🌙'\n"
        "  ERROR dead-end node (no is_ending): 'stuck'\n"
        f"Validating {lone} ... OK\n"
        "Saga checks:\n"
        "  WARN  saga 'solo': no sibling chapter among validated files (only 'lone') - pass "
        "sibling chapters together to check saga-wide consistency\n"
        "\n"
        "1 error, 3 warnings\n"
    )

    result = _run(valid_story_path, typos, lone)

    assert result.stdout == expected.replace("\n", os.linesep).encode("utf-8")
    assert result.stderr == b""
    assert result.returncode == 1
