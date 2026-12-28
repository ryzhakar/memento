"""`kind_for` resolves a path to its kind by the schema's home grammar, and the command offers a group only for a kind memento writes."""

from pathlib import Path

import pytest
import yaml

from memento.scaffold import shipped_default
from memento.schema import kind_for, refuse_malformed_path_lists
from tests.conftest import SCHEMA_PATH, fixture_schema, replace_once, run_memento

USAGE_ERROR_EXIT_CODE = 2

HISTORY = "docs/orchestration_log/history"


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("docs/capabilities.md", "fact"),
        ("CLAUDE.md", "charter"),
        (".claude/memento.yaml", "schema"),
        (f"{HISTORY}/2026-10-08/events.md", "events"),
        (f"{HISTORY}/2026-10-08/events-parallel.md", "events"),
        (f"{HISTORY}/2026-10-08/session.md", "digest"),
        (f"{HISTORY}/2026-10-08/failures.md", "failure"),
        (f"{HISTORY}/2026-10-08/failures-parallel.md", "failure"),
        (f"{HISTORY}/2026-09-06/frontier-questions-and-verdicts.md", "report"),
        (f"{HISTORY}/2026-09-06/nested/notes.md", "report"),
        ("docs/orchestration_log/recon/2026-10-08/specs/memento-module.md", "scratch"),
        ("docs/reference/collection-item-schema.md", "reference"),
        ("docs/specs/memento.md", "spec"),
        ("docs/orchestration_log/archive/DECISIONS.md", "archived"),
    ],
)
def test_a_path_resolves_to_the_kind_whose_home_covers_it(path: str, kind: str) -> None:
    assert kind_for(fixture_schema(), path) == kind


@pytest.mark.parametrize(
    "path",
    [
        f"{HISTORY}/october/events.md",
        f"{HISTORY}/2026-10-08",
        "docs/capabilities.md.bak",
        "tool/score.py",
        "docs/orchestration_log/recon/notes.md",
        "docs/reference",
    ],
)
def test_a_path_no_home_covers_resolves_to_no_kind(path: str) -> None:
    assert kind_for(fixture_schema(), path) is None


def test_an_exact_home_outranks_a_wildcard_and_a_wildcard_outranks_a_directory() -> None:
    schema = {
        "kinds": {
            "directory": {"home": "docs/"},
            "wildcard": {"home": "docs/*.md"},
            "exact": {"home": "docs/x.md"},
        }
    }
    assert [kind_for(schema, path) for path in ("docs/x.md", "docs/y.md", "docs/sub/y.md")] == ["exact", "wildcard", "directory"]


@pytest.mark.parametrize("group", ["span", "deferral", "schema", "charter", "frame", "reference"])
def test_no_command_exists_for_a_group_memento_does_not_have(record_tree: Path, group: str) -> None:
    result = run_memento(record_tree, group, "add")
    assert result.exit_code == USAGE_ERROR_EXIT_CODE
    assert f"No such command '{group}'" in result.stderr


@pytest.mark.parametrize("group", ["fact", "string_recipes"])
def test_a_group_registered_before_its_verbs_answers_no_such_command(record_tree: Path, group: str) -> None:
    result = run_memento(record_tree, group, "add")
    assert result.exit_code == USAGE_ERROR_EXIT_CODE
    assert "No such command 'add'" in result.stderr


FORM = "write each entry as '- path: <path>'"


@pytest.mark.parametrize("key", ["products", "retired"])
@pytest.mark.parametrize("verb", ["check", "patdown"])
@pytest.mark.parametrize(
    ("value", "fault"),
    [
        ("[{path: a.md}, sentence.md]", "entry 2 is 'sentence.md'"),
        ("[{reason: no path}]", "entry 1 is {'reason': 'no path'}"),
        ("[{path: }]", "entry 1 is {'path': None}"),
        ("sentence.md", "holds 'sentence.md', not a list"),
        ("", "holds None, not a list"),
    ],
)
def test_a_malformed_path_list_is_refused_with_its_form(record_tree: Path, key: str, verb: str, value: str, fault: str) -> None:
    replace_once(record_tree, SCHEMA_PATH, f"{key}: []", f"{key}: {value}")
    result = run_memento(record_tree, verb)
    assert result.exit_code == 1
    assert f"refused: {SCHEMA_PATH} '{key}:' {fault}" in result.stderr
    assert FORM in result.stderr


@pytest.mark.parametrize("key", ["products", "retired"])
def test_the_commented_example_in_the_shipped_schema_is_a_list_memento_reads(key: str) -> None:
    lines = shipped_default().splitlines()
    start = lines.index(f"# {key}:")
    example = "\n".join(line.removeprefix("# ") for line in lines[start : lines.index(f"{key}: []")])
    assert yaml.safe_load(example)[key][0].keys() == {"path", "reason"}
    refuse_malformed_path_lists(yaml.safe_load(example))
