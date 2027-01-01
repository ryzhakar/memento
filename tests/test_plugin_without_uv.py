"""Without uv the plugin says so and sends the agent to the skills' steps."""

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent / "plugin"
BARE_PATH = "/usr/bin:/bin"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "CLAUDE.md").write_text("# x\n")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "memento.yaml").write_text("kinds: {}\n")
    return tmp_path


def without_uv() -> None:
    if shutil.which("uv", path=BARE_PATH):
        pytest.skip("uv sits on the bare path of this machine")


def test_the_session_hook_names_the_by_hand_route_when_uv_is_absent(project: Path) -> None:
    without_uv()
    done = subprocess.run(["bash", str(PLUGIN / "hooks/session-start.sh")], capture_output=True, text=True, env={"PATH": BARE_PATH, "CLAUDE_PROJECT_DIR": str(project)})
    assert done.returncode == 0
    assert "uv is not installed" in done.stdout
    assert "memento patdown:" not in done.stdout


def test_the_launcher_refuses_cleanly_when_uv_is_absent() -> None:
    without_uv()
    done = subprocess.run(["bash", str(PLUGIN / "bin/memento"), "check"], capture_output=True, text=True, env={"PATH": BARE_PATH})
    assert done.returncode == 1
    assert "uv is not installed" in done.stderr
    assert "Traceback" not in done.stderr


STUB_UV = """#!/bin/bash
# Stands in for uv: notes each call, and installs a tool that prints its arguments, unless there is no network.
echo "$*" >> "$HOME/uv-calls"
sleep "${SLOW_LINE:-0}"
[ -z "${NO_NETWORK:-}" ] || { echo "error: could not connect" >&2; exit 2; }
mkdir -p "$UV_TOOL_DIR/memento/bin" "$UV_TOOL_BIN_DIR"
ln -sfn /bin/sh "$UV_TOOL_DIR/memento/bin/python"
printf '#!/bin/bash\\nsleep "${SLOW_TOOL:-0}"\\necho "ran $*" utf8=$PYTHONUTF8\\n' > "$UV_TOOL_BIN_DIR/memento"
chmod +x "$UV_TOOL_BIN_DIR/memento"
"""


@pytest.fixture
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A home folder with a stand-in for uv on its path and nothing installed."""
    home = tmp_path_factory.mktemp("home")
    (home / "uv").write_text(STUB_UV)
    (home / "uv").chmod(0o755)
    return home


def run_script(script: str, *args: str, home: Path, **variables: str) -> subprocess.CompletedProcess[str]:
    """One of the plugin's scripts, run with the stand-in for uv first on the path."""
    environment = {"PATH": f"{home}:{BARE_PATH}", "HOME": str(home), **variables}
    return subprocess.run(["bash", str(PLUGIN / script), *args], capture_output=True, text=True, env=environment)


def uv_calls(home: Path) -> list[str]:
    return (home / "uv-calls").read_text().splitlines()


def test_the_launcher_installs_its_release_once_and_then_needs_no_network(home: Path) -> None:
    version = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())["version"]
    first = run_script("bin/memento", "check", home=home)
    assert (first.returncode, first.stdout) == (0, "ran check utf8=1\n")
    second = run_script("bin/memento", "events", "tail", home=home, NO_NETWORK="1")
    assert (second.returncode, second.stdout) == (0, "ran events tail utf8=1\n")
    assert len(uv_calls(home)) == 1
    assert uv_calls(home)[0].endswith(f"memento@v{version}")


def test_the_launcher_installs_again_when_its_python_is_gone(home: Path) -> None:
    run_script("bin/memento", "check", home=home)
    [python] = home.glob(".cache/memento/*/tools/memento/bin/python")
    python.unlink()
    python.symlink_to(home / "no-such-python")
    assert run_script("bin/memento", "check", home=home).returncode == 0
    assert len(uv_calls(home)) == 2


def installed(home: Path, version: str, *, days_ago: float, used_days_ago: float | None = None) -> Path:
    """An installed release as an earlier call left it, its folder and its mark of use as old as said."""
    folder = home / ".cache/memento" / version
    (folder / "tools/memento").mkdir(parents=True)
    if used_days_ago is not None:
        (folder / "used").touch()
        os.utime(folder / "used", (time.time() - used_days_ago * 86400,) * 2)
    os.utime(folder, (time.time() - days_ago * 86400,) * 2)
    return folder


def test_a_new_release_clears_away_those_unused_for_a_day_and_nothing_else(home: Path) -> None:
    idle = installed(home, "0.1.0", days_ago=3)
    idle_since = installed(home, "0.1.1", days_ago=9, used_days_ago=3)
    fresh = installed(home, "0.1.2", days_ago=0.1)
    in_use = installed(home, "0.1.3", days_ago=9, used_days_ago=0.1)
    foreign = home / ".cache/memento/1.2.3"
    (foreign / "notes").mkdir(parents=True)
    named = home / ".cache/memento/keep"
    named.mkdir()
    for folder in (foreign, named):
        os.utime(folder, (time.time() - 9 * 86400,) * 2)
    assert run_script("bin/memento", "check", home=home).returncode == 0
    assert [folder.exists() for folder in (idle, idle_since, fresh, in_use, foreign, named)] == [False, False, True, True, True, True]


def test_a_call_marks_its_release_as_used_and_clears_nothing_once_installed(home: Path) -> None:
    run_script("bin/memento", "check", home=home)
    [mark] = home.glob(".cache/memento/*/used")
    os.utime(mark, (0, 0))
    idle = installed(home, "0.1.0", days_ago=3)
    assert run_script("bin/memento", "check", home=home, NO_NETWORK="1").returncode == 0
    assert mark.stat().st_mtime > time.time() - 60
    assert idle.exists()


def test_a_release_that_cannot_be_fetched_clears_nothing(home: Path) -> None:
    idle = installed(home, "0.1.0", days_ago=3)
    assert run_script("bin/memento", "check", home=home, NO_NETWORK="1").returncode == 1
    assert idle.exists()


def test_the_launcher_says_so_when_its_release_cannot_be_fetched(home: Path) -> None:
    done = run_script("bin/memento", "check", home=home, NO_NETWORK="1")
    assert done.returncode == 1
    assert "could not be fetched" in done.stderr
    assert "follow the steps each skill describes" in done.stderr


def test_the_session_hook_tries_a_failing_launcher_once(project: Path, home: Path) -> None:
    done = run_script("hooks/session-start.sh", home=home, CLAUDE_PROJECT_DIR=str(project), NO_NETWORK="1")
    assert done.returncode == 0
    assert "the memento tool did not run" in done.stdout
    assert len(uv_calls(home)) == 1


def test_the_session_hook_ends_well_before_claude_code_drops_it() -> None:
    timeout = json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"][0]["timeout"]
    [limit] = re.findall(r"MEMENTO_START_SECONDS:-(\d+)", (PLUGIN / "hooks/session-start.sh").read_text())
    assert int(limit) <= timeout - 5


def test_the_session_hook_prints_the_measure_and_the_verbs(project: Path, home: Path) -> None:
    done = run_script("hooks/session-start.sh", home=home, CLAUDE_PROJECT_DIR=str(project))
    assert "memento patdown:\nran patdown utf8=1\n" in done.stdout
    assert "memento verbs:" in done.stdout
    assert "has not answered" not in done.stdout


def test_the_session_hook_ends_in_time_on_a_slow_line_and_the_fetch_goes_on(project: Path, home: Path) -> None:
    started = time.monotonic()
    done = run_script("hooks/session-start.sh", home=home, CLAUDE_PROJECT_DIR=str(project), MEMENTO_START_SECONDS="1", SLOW_LINE="4")
    assert time.monotonic() - started < 3.5
    assert "memento:init" in done.stdout
    assert "has not answered" in done.stdout
    while not list(home.glob(".cache/memento/*/bin/memento")):
        assert time.monotonic() - started < 30, "the fetch did not go on after the hook ended"
        time.sleep(0.1)


def test_the_session_hook_keeps_its_reminder_when_an_installed_tool_is_slow(project: Path, home: Path) -> None:
    run_script("bin/memento", "check", home=home)
    started = time.monotonic()
    done = run_script("hooks/session-start.sh", home=home, CLAUDE_PROJECT_DIR=str(project), MEMENTO_START_SECONDS="3", SLOW_TOOL="2")
    assert time.monotonic() - started < 3.9, "help ended in time and patdown did not: the hook waited for it"
    assert "memento:init" in done.stdout
    assert "has not answered" in done.stdout
    assert "fetched" not in done.stdout.split("has not answered")[0]


def test_every_skill_naming_a_verb_frames_it_as_an_option_where_uv_is_available() -> None:
    for skill in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
        text = skill.read_text(encoding="utf-8")
        if "`memento " in text:
            assert "`uv` is available" in text, f"{skill.parent.name} names a memento verb without framing it as an option where uv is available"


def test_every_verb_a_skill_names_exists_in_the_tool() -> None:
    import click
    import typer.main

    from memento.__main__ import app

    root = typer.main.get_command(app)
    for skill in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
        for words in re.findall(r"`memento ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", skill.read_text(encoding="utf-8")):
            first, *rest = words.split()
            assert first in root.commands, f"{skill.parent.name} names `memento {first}`, which the tool lacks"
            command = root.commands[first]
            if rest and isinstance(command, click.Group):
                assert rest[0] in command.commands, f"{skill.parent.name} names `memento {first} {rest[0]}`, which the tool lacks"
