"""`memento init` writes a schema and stubs that pass `memento check` at once, and writes over nothing."""

import re
import subprocess
import sys

import pytest
import yaml
from pathlib import Path


def run(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "memento", *arguments], cwd=root, capture_output=True, text=True)


def fresh_repository(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    return tmp_path


def commit_all(root: Path) -> None:
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-qm", "init"], cwd=root, check=True)


def test_a_fresh_project_passes_the_check_after_init(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    done = run(root, "init")
    assert done.returncode == 0, done.stderr
    commit_all(root)
    checked = run(root, "check")
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "records: 0 FAIL" in checked.stdout


def test_init_refuses_over_an_existing_path_and_writes_nothing(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    (root / "CLAUDE.md").write_text("mine\n")
    done = run(root, "init")
    assert done.returncode != 0
    assert "CLAUDE.md" in done.stderr
    assert not (root / ".claude").exists()
    assert (root / "CLAUDE.md").read_text() == "mine\n"


def test_init_tells_which_of_its_files_git_ignores(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    (root / ".gitignore").write_text(".claude\n")
    done = run(root, "init", "--quiet")
    assert (done.returncode, done.stdout) == (0, "")
    assert done.stderr == "git ignores .claude/memento.yaml, .claude/memento-map.md, and 'memento check' fails until they are committed; let them through in .gitignore\n"


@pytest.mark.parametrize("option", ["--person", "--owner"])
def test_init_names_the_handle_it_was_given_and_nobody_otherwise(tmp_path: Path, option: str) -> None:
    for name, options, said in (("named", [option, "robin"], "people: robin decides on everything here."), ("unnamed", [], "people: The user, the human at the session's keyboard, decides on everything here.")):
        (tmp_path / name).mkdir()
        root = fresh_repository(tmp_path / name)
        subprocess.run(["git", "config", "user.name", "Robin Sample"], cwd=root, check=True)
        run(root, "init", *options)
        schema = (root / ".claude/memento.yaml").read_text()
        assert said in schema
        assert "Robin Sample" not in schema


def test_init_writes_the_same_bytes_on_any_day_when_it_is_given_the_day(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    run(root, "init", "--ratified-on", "2020-02-02")
    written = [path for path in root.rglob("*") if path.is_file() and ".git" not in path.relative_to(root).parts]
    assert {day for path in written for day in re.findall(r"\d{4}-\d{2}-\d{2}", path.read_text())} == {"2020-02-02"}


def test_init_under_quiet_writes_and_prints_nothing(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    done = run(root, "init", "--quiet")
    assert done.returncode == 0
    assert done.stdout == ""
    assert (root / ".claude" / "memento.yaml").is_file()


def test_the_plugins_shipped_default_is_the_scaffold_schema() -> None:
    from memento.scaffold import shipped_default

    shipped = Path(__file__).resolve().parent.parent / "plugin" / "config" / "default.yaml"
    assert shipped.read_text() == shipped_default()


def test_check_in_a_repository_with_no_commit_refuses_without_a_traceback(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    run(root, "init", "--quiet")
    checked = run(root, "check")
    assert checked.returncode != 0
    assert "Traceback" not in checked.stderr
    assert "HEAD names no commit" in checked.stderr + checked.stdout


def test_the_tool_and_the_plugin_carry_one_version() -> None:
    import json
    import tomllib

    root = Path(__file__).resolve().parent.parent
    tool = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    plugin = json.loads((root / "plugin" / ".claude-plugin" / "plugin.json").read_text())["version"]
    marketplace = json.loads((root / ".claude-plugin" / "marketplace.json").read_text())["plugins"][0]["version"]
    assert tool == plugin == marketplace


def test_a_verb_in_a_project_with_no_schema_refuses_without_a_traceback(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    (root / "a.txt").write_text("a\n")
    commit_all(root)
    for verb in ("patdown", "check"):
        done = run(root, verb)
        assert done.returncode != 0
        assert "Traceback" not in done.stderr
        assert "memento init" in done.stderr + done.stdout


def test_the_scaffold_declares_none_of_the_five_kinds_only_the_first_project_used() -> None:
    from memento.scaffold import shipped_default

    declared = yaml.safe_load(shipped_default())["kinds"]
    assert not {"results", "string_recipes", "label_audit", "label_defects", "report"} & declared.keys()


GOAL = 'keep the photo archive whole, {sorted} & "found" at once'
GROUND = "owner, 2026-12-27, typed to the contact; that session's journal, line 12"


def test_init_quotes_the_owners_words_as_a_standing_goal_that_passes_the_check(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    done = run(root, "init", "--name", "archive", "--goal", GOAL, "--goal-ground", GROUND)
    assert done.returncode == 0, done.stderr
    charter = (root / "CLAUDE.md").read_text()
    assert "### Goal 1 · archive · standing · active\n" in charter
    assert f'- object: "{GOAL}"\n- ground: {GROUND}\n- constraints: none stated.\n' in charter
    assert "None stated.\n\n## Prime directives" not in charter
    commit_all(root)
    checked = run(root, "check")
    assert "records: 0 FAIL, 0 WARN" in checked.stdout, checked.stdout


def test_init_takes_the_address_of_a_persons_word_for_a_goals_ground(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    assert run(root, "init", "--goal", GOAL, "--goal-ground", "person:robin 2026-08-04T19:46:12Z").returncode == 0
    commit_all(root)
    assert "- ground: person:robin 2026-08-04T19:46:12Z\n" in (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert run(root, "check").stdout.endswith("records: 0 FAIL, 0 WARN\n")


def test_a_goal_with_evidence_is_finite_and_passes_the_check(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    assert run(root, "init", "--goal", GOAL, "--goal-ground", GROUND, "--goal-evidence", "a restore of every photo").returncode == 0
    charter = (root / "CLAUDE.md").read_text()
    assert "· finite · active" in charter
    assert "- evidence: a restore of every photo\n- ground:" in charter
    commit_all(root)
    assert "records: 0 FAIL, 0 WARN" in run(root, "check").stdout


@pytest.mark.parametrize(
    ("options", "named"),
    [
        (["--goal", GOAL], "--goal needs --goal-ground"),
        (["--goal", GOAL, "--goal-ground", "the owner said so"], "--goal needs --goal-ground"),
        (["--goal-ground", GROUND], "give the person's words in --goal"),
        (["--goal", "two\nlines", "--goal-ground", GROUND], "--goal takes one line"),
        (["--goal", " ", "--goal-ground", GROUND], "--goal takes one line"),
    ],
)
def test_init_refuses_a_goal_of_unnamed_origin_and_writes_nothing(tmp_path: Path, options: list[str], named: str) -> None:
    root = fresh_repository(tmp_path)
    done = run(root, "init", *options)
    assert done.returncode == 1
    assert named in done.stderr
    assert not (root / "CLAUDE.md").exists()
