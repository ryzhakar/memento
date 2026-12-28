"""The `.memento-span` file: a worktree names its span once, as `.python-version` names an interpreter."""

from pathlib import Path

import pytest

from memento.journal_spans import SPAN_FILE, span_file_text, span_or_file
from tests.conftest import run_memento


def checkout(tmp_path: Path) -> Path:
    (tmp_path / ".git").write_text("gitdir: elsewhere\n")
    return tmp_path


def test_the_file_beside_the_checkout_names_the_span_from_a_subdirectory(tmp_path: Path) -> None:
    root = checkout(tmp_path)
    (root / SPAN_FILE).write_text("2026-10-14-u1\n")
    below = root / "docs" / "deep"
    below.mkdir(parents=True)
    assert span_file_text(below) == "2026-10-14-u1"


def test_no_file_names_no_span(tmp_path: Path) -> None:
    assert span_file_text(checkout(tmp_path)) is None


def test_the_search_stops_at_the_checkout(tmp_path: Path) -> None:
    (tmp_path / SPAN_FILE).write_text("2026-10-14-outer\n")
    inner = tmp_path / "repo"
    inner.mkdir()
    checkout(inner)
    assert span_file_text(inner) is None


def test_an_option_given_wins_over_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = checkout(tmp_path)
    (root / SPAN_FILE).write_text("2026-10-14-u1\n")
    monkeypatch.chdir(root)
    assert span_or_file("2026-10-14-u2") == "2026-10-14-u2"
    assert span_or_file(None) == "2026-10-14-u1"


def two_members(record_tree: Path) -> None:
    for member in ("identity", "place-maker"):
        assert run_memento(record_tree, "events", "open", f"opened by {member}", "--suffix", member).exit_code == 0


def newest_line(record_tree: Path, member: str) -> str:
    (events,) = record_tree.glob(f"docs/**/events-{member}.md")
    return events.read_text(encoding="utf-8").splitlines()[-1]


def test_a_file_holding_a_suffix_alone_names_the_newest_span_of_that_suffix(record_tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    two_members(record_tree)
    (record_tree / SPAN_FILE).write_text("identity\n")
    monkeypatch.chdir(record_tree)
    added = run_memento(record_tree, "events", "add", "self", "decision", "mine")
    assert added.exit_code == 0, added.stderr
    assert newest_line(record_tree, "identity").endswith("| decision | mine")
    assert newest_line(record_tree, "place-maker").endswith("open; opened by place-maker")


def test_the_span_option_takes_a_suffix_alone(record_tree: Path) -> None:
    two_members(record_tree)
    assert run_memento(record_tree, "events", "add", "--span", "place-maker", "self", "decision", "mine").exit_code == 0
    assert newest_line(record_tree, "place-maker").endswith("| decision | mine")


def test_a_span_opens_under_the_suffix_that_the_file_holds(record_tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (record_tree / SPAN_FILE).write_text("identity\n")
    monkeypatch.chdir(record_tree)
    assert run_memento(record_tree, "events", "open", "a new day").exit_code == 0
    assert newest_line(record_tree, "identity").endswith("open; a new day")


def test_a_suffix_that_no_span_has_is_refused_with_the_way_to_open_one(record_tree: Path) -> None:
    refused = run_memento(record_tree, "events", "add", "--span", "identity", "self", "decision", "mine")
    assert refused.exit_code == 1
    assert "no span has the suffix 'identity'; 'memento events open --suffix identity <what>'" in refused.stderr
