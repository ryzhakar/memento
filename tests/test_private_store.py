"""A project that lists no journal kinds: its agent's journal goes to the agent's own store."""

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from memento import Environment
from memento.__main__ import CHECKS, app
from memento.git import git_exit_status
from memento.private import named_store
from memento.store import Store
from tests.conftest import FIXED_NOW, HISTORY, KEEPER, SCHEMA_PATH, commit_all, commit_tree, git, record_texts, tree_bytes
from tests.test_scaffold import fresh_repository, run

DAY = "projects/tree/journal/2026-10-01"
JOURNAL_KINDS = ("events", "digest", "failure", "scratch")
LATER = datetime.fromisoformat("2026-10-01T19:00:00+02:00")


def memento(root: Path, private: Path | None, *args: str, now: datetime = FIXED_NOW, stdin: str | None = None) -> Any:
    """Invoke the CLI on a project, its agent's store named or not."""
    environment = Environment(store=Store(root=root, replace_file=os.replace), now=lambda: now, checks=CHECKS, run_git=git_exit_status, private=private)
    return CliRunner().invoke(app, list(args), obj=environment, input=stdin)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A valid project whose schema lists no journal kinds, committed in a repository of its own."""
    from tests.conftest import fixture_schema  # noqa: PLC0415 -- the fixture edits its own copy

    schema = fixture_schema()
    for kind in JOURNAL_KINDS:
        del schema["kinds"][kind]
    del schema["events"]
    root = tmp_path / "tree"
    for path, text in record_texts(schema).items():
        if not path.startswith(HISTORY):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    commit_all(root)
    return root


@pytest.fixture
def private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An agent's store, made by memento."""
    for name, value in {"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"}.items():
        monkeypatch.setenv(name, value)
    path = tmp_path / "store"
    made = memento(tmp_path, None, "store", "init", str(path), "--quiet")
    assert (made.exit_code, made.output) == (0, "")
    return path


def refused(result: Any) -> str:
    """The message of a refusal, asserted to be one."""
    assert (result.exit_code, result.stdout) == (1, ""), result.output
    return result.stderr.removeprefix("refused: ").removesuffix(f"\n{KEEPER}")


def test_a_project_that_lists_no_journal_kinds_passes_the_check(project: Path) -> None:
    result = memento(project, None, "check")
    assert (result.exit_code, result.stdout) == (0, "records: 0 FAIL, 0 WARN\n")


def test_a_project_that_lists_some_journal_kinds_is_told_which_it_lacks(project: Path) -> None:
    schema = yaml.safe_load((project / SCHEMA_PATH).read_text(encoding="utf-8"))
    schema["kinds"]["events"] = {"home": f"{HISTORY}/{{date}}/events*.md", "tier": "journal", "load": "start", "verification": "witnessed"}
    (project / SCHEMA_PATH).write_text(yaml.safe_dump(schema, sort_keys=False), encoding="utf-8")
    assert "schema omits the kinds memento is built on: ['digest', 'failure', 'scratch']" in refused(memento(project, None, "events", "tail"))


def test_a_journal_verb_without_a_named_store_is_refused_with_the_way(project: Path) -> None:
    message = "this project keeps no journal, and no private store is named; write its path into .memento-store at the top of the checkout, or into MEMENTO_STORE"
    assert refused(memento(project, None, "events", "open", "a span")) == message


def test_a_named_path_that_is_no_store_is_refused(project: Path, tmp_path: Path) -> None:
    assert refused(memento(project, tmp_path, "events", "open", "a span")) == f"{tmp_path} is no private store; 'memento store init {tmp_path}' makes one"


def test_the_journal_goes_to_the_store_and_the_project_stays_as_it_was(project: Path, private: Path) -> None:
    before = tree_bytes(project)
    assert memento(project, private, "events", "open", "a span").stdout == f"{DAY}/events.md: 2026-10-01T10:30 | self | span-event | open; a span\n"
    assert memento(project, private, "events", "add", "self", "decision", "keep the verbs").exit_code == 0
    assert memento(project, private, "failure", "add", "It broke", "One.", "Two.", "Three.").exit_code == 0
    assert memento(project, private, "digest", "add", "A paragraph.").exit_code == 0
    assert memento(project, private, "digest", "close", "s", "o", "n", "--shared", "none").exit_code == 0
    assert tree_bytes(project) == before
    assert git(project, "status", "--porcelain") == ""
    assert sorted(path.name for path in (private / DAY).iterdir()) == ["events.md", "failures.md", "session.md"]
    assert memento(project, private, "events", "tail").stdout.endswith("(clean); shared: none; next: n\n")


def test_a_close_names_the_projects_head_and_not_the_stores(project: Path, private: Path) -> None:
    (project / "notes.txt").write_text("left over\n", encoding="utf-8")
    memento(project, private, "events", "open", "a span")
    memento(project, private, "digest", "close", "s", "o", "n")
    head = git(project, "rev-parse", "--short", "HEAD").strip()
    assert f"HEAD    {head} (dirty: notes.txt)" in memento(project, private, "digest", "baseline").stdout


def test_a_linked_worktree_writes_the_main_span_of_the_one_store(project: Path, private: Path, tmp_path: Path) -> None:
    git(project, "worktree", "add", "-q", str(tmp_path / "beside"), "-b", "beside")
    assert memento(tmp_path / "beside", private, "events", "open", "a span").stdout.startswith(f"{DAY}/events.md: ")
    assert "is open since" in refused(memento(project, private, "events", "open", "another"))


def test_patdown_measures_the_project_against_the_close_in_the_store(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    memento(project, private, "digest", "close", "s", "o", "n")
    commit_tree(private, "the close")
    (project / "notes.txt").write_text("new\n", encoding="utf-8")
    later = commit_tree(project, "a later change")[:7]
    (project / "draft.txt").write_text("new\n", encoding="utf-8")
    report = memento(project, private, "patdown", now=LATER).stdout
    assert f"\nstore   {private} (clean); it has no remote\n" in report
    assert f"\nanomalies\ncommit  {later} a later change\ndirty   + draft.txt\ncheck   0 FAIL\n" in report
    assert "\nbaseline\n## Close — 2026-10-01T10:30\n" in report


def test_patdown_names_what_the_store_has_not_committed(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    assert f"\nstore   {private} (dirty: {DAY}/events.md); " in memento(project, private, "patdown").stdout


def test_patdown_without_a_store_reports_the_project_alone(project: Path) -> None:
    result = memento(project, None, "patdown")
    assert result.exit_code == 0, result.stderr
    assert "\nstore   none named, so no journal is read; .memento-store or MEMENTO_STORE names one, 'memento store init PATH' makes one\n" in result.stdout
    assert "\nbaseline\nnone\n" in result.stdout


def test_check_reads_the_journal_in_the_store_too(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    with (private / DAY / "events.md").open("a", encoding="utf-8") as events:
        events.write("no line of the journal\n")
    result = memento(project, private, "check")
    assert result.exit_code == 1
    assert result.stdout.startswith(f"FAIL  {private}/{DAY}/events.md:2  ") and result.stdout.endswith("records: 1 FAIL, 0 WARN\n")


def test_commit_puts_journal_files_into_the_stores_history(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    head = git(project, "rev-parse", "HEAD")
    result = memento(project, private, "commit", "open a span", f"{DAY}/events.md")
    assert result.exit_code == 0, result.stderr
    assert git(private, "log", "-1", "--format=%s", "--name-only").split("\n\n") == ["docs: open a span", f"{DAY}/events.md\n"]
    assert git(project, "rev-parse", "HEAD") == head


def test_commit_refuses_journal_files_and_project_records_in_one(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    message = "journal files, drafts and own pages lie in the private store and the other records in the project; commit each on their own"
    assert refused(memento(project, private, "commit", "both", f"{DAY}/events.md", "docs/capabilities.md")) == message


DRAFT = "projects/tree/drafts/2026-10-01/plan.md"


def write_draft(private: Path) -> None:
    """Lay a draft where the store keeps this project's drafts."""
    (private / DRAFT).parent.mkdir(parents=True)
    (private / DRAFT).write_text("Half a thought.\n", encoding="utf-8")


def test_commit_puts_drafts_into_the_stores_history_beside_the_journal(project: Path, private: Path) -> None:
    write_draft(private)
    memento(project, private, "events", "open", "a span")
    result = memento(project, private, "commit", "open a span and plan it", f"{DAY}/events.md", DRAFT)
    assert result.exit_code == 0, result.stderr
    assert git(private, "show", "--format=", "--name-only", "HEAD").splitlines() == [DRAFT, f"{DAY}/events.md"]
    assert git(private, "status", "--porcelain") == ""


def test_a_draft_named_alone_does_not_wait_for_a_failing_journal(project: Path, private: Path) -> None:
    write_draft(private)
    memento(project, private, "events", "open", "a span")
    with (private / DAY / "events.md").open("a", encoding="utf-8") as events:
        events.write("no line of the journal\n")
    result = memento(project, private, "commit", "plan it", DRAFT)
    assert result.exit_code == 0, result.stderr
    assert "committed, though other records hold 1 FAIL" in result.stderr


def test_a_draft_in_the_project_is_still_no_record(record_tree: Path) -> None:
    draft = record_tree / "docs/orchestration_log/recon/2026-10-01/plan.md"
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text("Half a thought.\n", encoding="utf-8")
    path = str(draft.relative_to(record_tree))
    assert refused(memento(record_tree, None, "commit", "plan it", path)) == f"{path} is not a record; commit it with its code"


def test_patdown_says_where_the_projects_folder_lies_in_the_store(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    assert "\n        this project's journal/ and drafts/<date>/ lie there in projects/tree/\n" in memento(project, private, "patdown").stdout


OWN_PAGE = "own/how-i-work.md"
JOB_PAGE = "projects/tree/notes/what-i-owe.md"


def write_page(private: Path, path: str) -> None:
    """Lay a page of three words into the store."""
    (private / path).parent.mkdir(parents=True, exist_ok=True)
    (private / path).write_text("Look before leaping.\n", encoding="utf-8")


def test_patdown_names_the_agents_own_pages_and_those_on_this_job(project: Path, private: Path) -> None:
    for path in (OWN_PAGE, JOB_PAGE, "projects/another/notes/elsewhere.md"):
        write_page(private, path)
    report = memento(project, private, "patdown").stdout
    assert f"\nread    {private}/{OWN_PAGE} (3 words)\nread    {private}/{JOB_PAGE} (3 words)\n" in report
    assert "elsewhere" not in report.partition("anomalies")[2] and "\nread    " not in memento(project, None, "patdown").stdout


def test_a_store_without_pages_says_nothing_of_them(project: Path, private: Path) -> None:
    assert "\nread    " not in memento(project, private, "patdown").stdout


def test_commit_puts_the_agents_pages_into_the_stores_history(project: Path, private: Path) -> None:
    write_page(private, OWN_PAGE)
    write_page(private, JOB_PAGE)
    result = memento(project, private, "commit", "say how I work", OWN_PAGE, JOB_PAGE)
    assert result.exit_code == 0, result.stderr
    assert git(private, "show", "--format=", "--name-only", "HEAD").splitlines() == [OWN_PAGE, JOB_PAGE]


def test_a_page_beside_the_homes_of_a_store_is_no_record(project: Path, private: Path) -> None:
    write_page(private, "stray.md")
    assert refused(memento(project, private, "commit", "stray", "stray.md")) == "stray.md is not a record; commit it with its code"


def test_take_leaves_the_drafts_and_says_where_they_may_go(record_tree: Path, private: Path) -> None:
    taken = memento(record_tree, private, "store", "take")
    assert taken.stderr == f"drafts are not taken; copy those you still need from docs/orchestration_log/recon/ into {private}/projects/tree/drafts/, a folder for each date\n"
    assert not (private / "projects/tree/drafts").exists()


def test_commit_of_a_project_record_needs_no_store(project: Path) -> None:
    path = project / "docs/capabilities.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nIt slices twice.\n", encoding="utf-8")
    git(project, "config", "user.name", "a")
    git(project, "config", "user.email", "a@example.com")
    assert memento(project, None, "commit", "say what it slices", "docs/capabilities.md").exit_code == 0


def test_store_init_makes_a_repository_and_refuses_a_second_time(project: Path, private: Path) -> None:
    assert git(private, "log", "--format=%s") == "docs: begin the private store\n"
    assert git(private, "status", "--porcelain") == ""
    assert refused(memento(project, None, "store", "init", str(private))) == f"{private} is a private store already"


def test_a_store_takes_the_projects_git_identity_where_the_machine_has_none(project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    git(project, "config", "user.name", "b")
    git(project, "config", "user.email", "b@example.com")
    made = memento(project, None, "store", "init", str(tmp_path / "store"), "--quiet")
    assert (made.exit_code, made.output) == (0, "")
    assert git_exit_status(tmp_path / "store", "log", "-1", "--format=%an %ae").stdout == b"b b@example.com\n"


def test_store_init_refuses_a_place_inside_a_repository(project: Path) -> None:
    inside = project / "own"
    assert refused(memento(project, None, "store", "init", str(inside))) == f"{inside} lies inside the repository {project}; a private store is a repository of its own"


def test_the_variable_names_the_store_before_the_file_and_a_worktree_reads_its_main_checkouts_file(project: Path, tmp_path: Path) -> None:
    assert named_store(project, {}) is None
    (project / ".memento-store").write_text("~/somewhere\n", encoding="utf-8")
    git(project, "worktree", "add", "-q", str(tmp_path / "beside"), "-b", "beside")
    assert named_store(project, {}) == named_store(tmp_path / "beside", {}) == Path.home() / "somewhere"
    assert named_store(project, {"MEMENTO_STORE": "/elsewhere"}) == Path("/elsewhere")


def test_a_project_keeps_its_folder_in_the_store_wherever_it_is_cloned(project: Path, private: Path, tmp_path: Path) -> None:
    git(project, "remote", "add", "origin", "git@example.com:somebody/photo-archive.git")
    git(tmp_path, "clone", "-q", str(project), "another-name")
    git(tmp_path / "another-name", "remote", "set-url", "origin", "https://example.com/somebody/photo-archive")
    opened = memento(project, private, "events", "open", "a span").stdout
    assert opened.startswith("projects/photo-archive/journal/2026-10-01/events.md: ")
    assert memento(tmp_path / "another-name", private, "events", "tail").stdout == opened.partition(": ")[2]


def test_init_without_a_journal_makes_a_project_that_passes_the_check_and_writes_to_a_store(private: Path, tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    assert run(root, "init", "--no-journal").returncode == 0
    commit_all(root)
    assert run(root, "check").stdout == "records: 0 FAIL, 0 WARN\n"
    schema = (root / SCHEMA_PATH).read_text(encoding="utf-8")
    assert not any(word in schema for word in ("history/", "recon/", "events:", "digest:"))
    assert "history/" not in (root / ".claude/memento-map.md").read_text(encoding="utf-8")
    (root / ".memento-store").write_text(f"{private}\n", encoding="utf-8")
    assert run(root, "events", "open", "the first day").stdout.startswith(f"projects/{root.name}/journal/")


TAKEN = "projects/tree/journal"


def test_a_running_project_hands_its_journal_over_and_its_agent_goes_on_where_it_was(record_tree: Path, private: Path) -> None:
    taken = memento(record_tree, private, "store", "take")
    assert taken.exit_code == 0, taken.stderr
    assert taken.stdout.splitlines() == [f"{TAKEN}/2026-09-30/events.md", f"{TAKEN}/2026-09-30/failures.md", f"{TAKEN}/2026-09-30/session.md", f"{TAKEN}/2026-10-01/events.md"]
    assert (private / f"{TAKEN}/2026-09-30/session.md").read_bytes() == (record_tree / f"{HISTORY}/2026-09-30/session.md").read_bytes()
    left = memento(record_tree, private, "store", "leave")
    assert (left.exit_code, left.stdout) == (0, f"{SCHEMA_PATH}\n.claude/memento-map.md\n"), left.stderr
    commit_tree(record_tree, "each agent keeps its own journal")
    assert memento(record_tree, private, "check").stdout == "records: 0 FAIL, 0 WARN\n"
    assert memento(record_tree, private, "events", "add", "self", "decision", "going on").stdout.startswith(f"{TAKEN}/2026-10-01/events.md: ")
    report = memento(record_tree, private, "patdown").stdout
    assert "\nspan    2026-10-01 open since 2026-10-01T09:00\n" in report and "\nbaseline\n## Close — 2026-09-30T18:00\n" in report


def test_leaving_takes_out_the_journal_alone_and_keeps_every_other_line(record_tree: Path, private: Path) -> None:
    path = record_tree / SCHEMA_PATH
    path.write_text("# first words\n" + path.read_text(encoding="utf-8").replace("\nevents:", "\n# of events\nevents:") + "# last words\n", encoding="utf-8")
    commit_tree(record_tree, "words of a person")
    before = path.read_text(encoding="utf-8")
    memento(record_tree, private, "store", "take")
    assert memento(record_tree, private, "store", "leave").exit_code == 0
    after = path.read_text(encoding="utf-8")
    old, new = yaml.safe_load(before), yaml.safe_load(after)
    assert set(old["kinds"]) - set(new["kinds"]) == {kind for kind, spec in old["kinds"].items() if spec["home"].startswith((f"{HISTORY}/", "docs/orchestration_log/recon/"))}
    assert "events" not in new and new["retired"][-1]["path"] == f"{HISTORY}/"
    assert after.startswith("# first words\n") and after.endswith("# last words\n")
    added = [line for line in after.splitlines() if line not in before.splitlines()]
    assert len(added) <= 3, added


def test_leaving_names_the_lines_that_still_speak_of_the_old_folders(record_tree: Path, private: Path) -> None:
    path = record_tree / SCHEMA_PATH
    path.write_text(path.read_text(encoding="utf-8") + "filing:\n  - history/ holds dated journal records only.\n  - Prose has no hard wrapping.\n", encoding="utf-8")
    commit_tree(record_tree, "words on filing")
    memento(record_tree, private, "store", "take")
    left = memento(record_tree, private, "store", "leave")
    number = path.read_text(encoding="utf-8").splitlines().index("  - history/ holds dated journal records only.") + 1
    told = next(line for line in left.stderr.splitlines() if line.startswith("these lines still speak"))
    assert f"{SCHEMA_PATH}:{number}" in told.split(": ", 1)[1].split(", ")
    assert f"{SCHEMA_PATH}:{number + 1}" not in told


def test_leaving_waits_until_the_store_holds_the_whole_journal(record_tree: Path, private: Path) -> None:
    lacking = f"the private store lacks {HISTORY}/2026-09-30/events.md as it stands here; 'memento store take' copies a journal once, and a line written here since goes into the store by hand; where the file is another agent's, --others passes over it"
    assert refused(memento(record_tree, private, "store", "leave")) == lacking
    memento(record_tree, private, "store", "take")
    with (record_tree / f"{HISTORY}/2026-10-01/events.md").open("a", encoding="utf-8") as file:
        file.write("2026-10-01T18:00 | self | decision | written here after the taking\n")
    assert refused(memento(record_tree, private, "store", "leave")) == lacking.replace("2026-09-30", "2026-10-01")
    assert "events:" in (record_tree / SCHEMA_PATH).read_text(encoding="utf-8")


LAB_EVENTS = f"{HISTORY}/2026-10-01/events-lab.md"


@pytest.fixture
def shared_project(record_tree: Path) -> Path:
    """A project in whose journal two agents write, one of them under the suffix lab."""
    assert memento(record_tree, None, "events", "open", "--suffix", "lab", "the span of the other").exit_code == 0
    commit_tree(record_tree, "two agents")
    return record_tree


def test_one_of_several_agents_takes_its_own_files_and_goes_on_in_its_store_while_the_other_stays(shared_project: Path, private: Path) -> None:
    taken = memento(shared_project, private, "store", "take", LAB_EVENTS)
    assert (taken.exit_code, taken.stdout) == (0, f"{TAKEN}/2026-10-01/events-lab.md\n"), taken.stderr
    assert memento(shared_project, private, "events", "add", "--span", "lab", "self", "decision", "mine").stdout.startswith(f"{TAKEN}/2026-10-01/events-lab.md: ")
    assert memento(shared_project, None, "events", "add", "--span", "2026-10-01", "self", "decision", "theirs").stdout.startswith(f"{HISTORY}/2026-10-01/events.md: ")
    report = memento(shared_project, private, "patdown").stdout
    assert "\nspan    2026-10-01-lab open since 2026-10-01T10:30\n" in report and "theirs" not in report
    assert memento(shared_project, private, "commit", "my own line", f"{TAKEN}/2026-10-01/events-lab.md").exit_code == 0
    assert memento(shared_project, private, "check").stdout == "records: 0 FAIL, 0 WARN\n"


def test_an_agent_takes_its_files_after_another_has_taken_the_journal_out(shared_project: Path, private: Path, tmp_path: Path) -> None:
    memento(shared_project, private, "store", "take", LAB_EVENTS)
    assert f"the private store lacks {HISTORY}/2026-09-30/events.md" in refused(memento(shared_project, private, "store", "leave"))
    assert memento(shared_project, private, "store", "leave", "--others").exit_code == 0
    late = tmp_path / "late"
    memento(shared_project, None, "store", "init", str(late))
    memento(shared_project, late, "events", "open", "--suffix", "since", "begun before the taking")
    taken = memento(shared_project, late, "store", "take", f"{HISTORY}/2026-10-01/events.md", f"{HISTORY}/2026-09-30/session.md")
    assert (taken.exit_code, taken.stdout.splitlines()) == (0, [f"{TAKEN}/2026-09-30/session.md", f"{TAKEN}/2026-10-01/events.md"]), taken.stderr


def test_others_does_not_pass_over_what_is_ones_own(shared_project: Path, private: Path) -> None:
    assert f"the private store lacks {HISTORY}/2026-09-30/events.md" in refused(memento(shared_project, private, "store", "leave", "--others"))
    memento(shared_project, private, "store", "take", LAB_EVENTS)
    with (shared_project / LAB_EVENTS).open("a", encoding="utf-8") as file:
        file.write("2026-10-01T18:00 | self | decision | written here after the taking\n")
    assert f"the private store lacks {LAB_EVENTS} as it stands here" in refused(memento(shared_project, private, "store", "leave", "--others"))


def test_what_was_taken_keeps_its_old_shape_and_the_newest_day_is_held_to_the_form(record_tree: Path, private: Path) -> None:
    old, new = (record_tree / f"{HISTORY}/{day}/events.md" for day in ("2026-09-30", "2026-10-01"))
    old.write_text(old.read_text(encoding="utf-8") + "09:00 a line of an older form\n", encoding="utf-8")
    memento(record_tree, private, "store", "take")
    assert yaml.safe_load((private / "memento-store.yaml").read_text(encoding="utf-8"))["old_form_until"] == {"tree": "2026-09-30"}
    in_store = [line for line in memento(record_tree, private, "check").stdout.splitlines() if str(private) in line]
    assert in_store == []
    with (private / f"{TAKEN}/2026-10-01/events.md").open("a", encoding="utf-8") as file:
        file.write("19:00 a line of an older form\n")
    assert new.is_file()
    assert any(f"{private}/{TAKEN}/2026-10-01/events.md:" in line for line in memento(record_tree, private, "check").stdout.splitlines())


def test_the_stores_own_file_is_committed_with_the_journal_and_keeps_the_later_day(shared_project: Path, private: Path) -> None:
    (private / "memento-store.yaml").write_text("form: 1\nold_form_until:\n  other: 2026-01-01\n  tree: 2027-01-01\n", encoding="utf-8")
    memento(shared_project, private, "store", "take", LAB_EVENTS, f"{HISTORY}/2026-09-30/events.md")
    mark = yaml.safe_load((private / "memento-store.yaml").read_text(encoding="utf-8"))
    assert (mark["form"], {project: str(day) for project, day in mark["old_form_until"].items()}) == (1, {"other": "2026-01-01", "tree": "2027-01-01"})
    committed = memento(shared_project, private, "commit", "my journal", "memento-store.yaml", f"{TAKEN}/2026-10-01/events-lab.md", f"{TAKEN}/2026-09-30/events.md")
    assert committed.exit_code == 0, committed.stderr


def test_the_event_kinds_a_project_had_of_its_own_go_along(record_tree: Path, private: Path) -> None:
    path = record_tree / SCHEMA_PATH
    schema = yaml.safe_load(path.read_text(encoding="utf-8"))
    schema["events"]["gate"] = "events"
    path.write_text(yaml.safe_dump(schema, sort_keys=False), encoding="utf-8")
    assert memento(record_tree, None, "events", "add", "self", "gate", "the gate holds").exit_code == 0
    memento(record_tree, private, "store", "take")
    assert yaml.safe_load((private / "memento-store.yaml").read_text(encoding="utf-8"))["event_kinds"] == {"tree": ["gate"]}
    assert memento(record_tree, private, "events", "add", "self", "gate", "it still holds").exit_code == 0
    assert str(private) not in memento(record_tree, private, "check").stdout


def test_an_event_kind_nobody_declared_still_fails_in_a_store(record_tree: Path, private: Path) -> None:
    memento(record_tree, private, "store", "take")
    with (private / f"{TAKEN}/2026-10-01/events.md").open("a", encoding="utf-8") as file:
        file.write("2026-10-01T19:00 | self | gate | nobody declared this\n")
    assert "'gate' is not an event kind this schema declares" in memento(record_tree, private, "check").stdout


def test_a_project_cloned_from_the_folder_it_stands_in_has_its_own_name(project: Path, private: Path) -> None:
    git(project, "remote", "add", "origin", ".")
    assert memento(project, private, "events", "open", "a span").stdout.startswith(f"{DAY}/events.md: ")


def test_a_file_is_taken_once_and_only_from_the_journal(shared_project: Path, private: Path) -> None:
    assert refused(memento(shared_project, private, "store", "take", LAB_EVENTS, RULES)) == f"{RULES} is no journal file of this project"
    assert not (private / TAKEN).exists()
    memento(shared_project, private, "store", "take", LAB_EVENTS)
    assert refused(memento(shared_project, private, "store", "take", LAB_EVENTS)) == f"{private}/{TAKEN}/2026-10-01/events-lab.md is there already; a journal file is taken once"


def test_drafts_that_git_holds_are_retired_with_the_journal(record_tree: Path, private: Path) -> None:
    draft = record_tree / "docs/orchestration_log/recon/2026-10-01/plan.md"
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text("# a plan\n", encoding="utf-8")
    commit_tree(record_tree, "a draft in git")
    memento(record_tree, private, "store", "take")
    left = memento(record_tree, private, "store", "leave")
    assert left.exit_code == 0, left.stderr
    retired = yaml.safe_load((record_tree / SCHEMA_PATH).read_text(encoding="utf-8"))["retired"]
    assert [entry["path"] for entry in retired[-2:]] == ["docs/orchestration_log/recon/", f"{HISTORY}/"]
    commit_tree(record_tree, "the journal leaves")
    assert memento(record_tree, private, "check").stdout == "records: 0 FAIL, 0 WARN\n"


def test_a_project_without_a_map_lets_its_journal_go_too(record_tree: Path, private: Path) -> None:
    (record_tree / ".claude/memento-map.md").unlink()
    commit_all(record_tree)
    memento(record_tree, private, "store", "take")
    left = memento(record_tree, private, "store", "leave")
    assert (left.exit_code, left.stdout) == (0, f"{SCHEMA_PATH}\n"), left.stderr
    assert not (record_tree / ".claude/memento-map.md").exists()


def test_a_verb_whose_file_is_absent_is_refused_and_ends_in_no_traceback(project: Path, private: Path) -> None:
    (project / RULES).unlink()
    assert f"{RULES} does not exist, and this verb reads it" in refused(memento(project, private, "directive", "drop", "a-rule"))


def test_leaving_twice_is_refused(project: Path, private: Path) -> None:
    assert refused(memento(project, private, "store", "leave")) == "this project keeps no journal to leave"


def test_a_schema_written_in_one_line_is_left_to_the_hand(record_tree: Path, private: Path) -> None:
    path = record_tree / SCHEMA_PATH
    path.write_text(yaml.safe_dump(yaml.safe_load(path.read_text(encoding="utf-8")), default_flow_style=True, width=10**6), encoding="utf-8")
    memento(record_tree, private, "store", "take")
    assert "by hand" in refused(memento(record_tree, private, "store", "leave"))


def test_a_journal_is_taken_once(record_tree: Path, private: Path) -> None:
    memento(record_tree, private, "store", "take")
    assert refused(memento(record_tree, private, "store", "take")) == f"{private}/projects/tree/journal holds a journal already; it is taken once"


def test_there_is_nothing_to_take_from_a_project_without_a_journal(project: Path, private: Path) -> None:
    assert refused(memento(project, private, "store", "take")) == "this project keeps no journal to take"


def test_taking_a_journal_needs_a_store(record_tree: Path) -> None:
    assert refused(memento(record_tree, None, "store", "take")) == "no private store is named; .memento-store or MEMENTO_STORE names one"


def test_a_close_in_a_store_asks_what_belongs_to_the_project(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    memento(project, private, "events", "add", "self", "decision", "keep the verbs")
    memento(project, private, "events", "add", "self", "commitment", "answer by noon")
    before = tree_bytes(private)
    assert refused(memento(project, private, "digest", "close", "s", "o", "n")) == (
        "what somebody who joins this project tomorrow needs, to use it or to change it rightly, belongs to the project, and in doubt it stays yours; write it there without yourself and name each record that holds it with --shared, or say --shared none:\n"
        "2026-10-01T10:30 | self | decision | keep the verbs"
    )
    assert tree_bytes(private) == before


def test_a_close_says_which_project_records_hold_what_was_learned(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    memento(project, private, "events", "add", "self", "discovery", "it slices twice")
    closed = memento(project, private, "digest", "close", "s", "o", "n", "--shared", "docs/capabilities.md", "--shared", "docs/conventions.md")
    assert closed.exit_code == 0, closed.stderr
    assert "(clean); shared: docs/capabilities.md, docs/conventions.md; next: n\n" in memento(project, private, "events", "tail").stdout


def test_a_close_with_nothing_for_the_project_says_none(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    memento(project, private, "failure", "add", "I spoke too soon", "One.", "Two.", "Three.")
    assert memento(project, private, "digest", "close", "s", "o", "n", "--shared", "none").exit_code == 0


@pytest.mark.parametrize(
    ("shared", "message"),
    [
        (("notes.txt",), "notes.txt is no record of this project"),
        (("docs/specs/gone.md",), "docs/specs/gone.md does not exist"),
        (("none", "docs/capabilities.md"), "--shared none stands alone"),
    ],
)
def test_a_close_refuses_what_does_not_name_a_project_record(project: Path, private: Path, shared: tuple[str, ...], message: str) -> None:
    memento(project, private, "events", "open", "a span")
    assert refused(memento(project, private, "digest", "close", "s", "o", "n", *(word for path in shared for word in ("--shared", path)))) == message


def test_a_long_span_is_asked_about_by_its_newest_lines(project: Path, private: Path) -> None:
    memento(project, private, "events", "open", "a span")
    memento(project, private, "events", "add", "--stdin", stdin="".join(f"self | decision | number {number}\n" for number in range(25)))
    lines = refused(memento(project, private, "digest", "close", "s", "o", "n")).splitlines()
    assert lines[1] == "5 earlier: memento events tail --span 2026-10-01"
    assert [line.rpartition(" ")[2] for line in lines[2:]] == [str(number) for number in range(5, 25)]


def test_a_project_that_keeps_its_journal_is_not_asked(record_tree: Path) -> None:
    assert refused(memento(record_tree, None, "digest", "close", "s", "o", "n", "--shared", "none")) == "this project keeps its journal itself; --shared is for a journal in a private store"


RULES = "docs/conventions.md"
JOB_RULES = "projects/tree/notes/rules.md"


def rule_ids(path: Path) -> list[str]:
    """The ids of the rules a page holds, in order."""
    return [line.removeprefix("### ") for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("### ")]


def own_rule(project: Path, tmp_path: Path) -> Path:
    """A rule file for the project's conventions, its rule added there and committed."""
    rule = tmp_path / "rule.yaml"
    rule.write_text(yaml.safe_dump({"id": "push-from-my-branch", "heading": "pipeline code", "when": "pushing", "do": "push my branch", "ground": "owner ruling 2026-08-04"}), encoding="utf-8")
    assert memento(project, None, "directive", "add", str(rule)).exit_code == 0
    commit_tree(project, "a rule of one agent")
    return rule


def test_a_rule_of_one_agent_goes_from_the_project_into_its_store(project: Path, private: Path, tmp_path: Path) -> None:
    own_rule(project, tmp_path)
    block = (project / RULES).read_text(encoding="utf-8").split("### push-from-my-branch\n")[1].split("\n#")[0].strip()
    others = [rule for rule in rule_ids(project / RULES) if rule != "push-from-my-branch"]
    kept = memento(project, private, "directive", "keep", "push-from-my-branch")
    assert (kept.exit_code, kept.stdout) == (0, f"{JOB_RULES}: push-from-my-branch\n"), kept.stderr
    assert rule_ids(project / RULES) == others
    assert f"### push-from-my-branch\n{block}\n" in (private / JOB_RULES).read_text(encoding="utf-8")
    assert f"{private}/{JOB_RULES} (" in memento(project, private, "patdown").stdout


def test_a_rule_that_holds_everywhere_goes_to_the_agents_own_pages(project: Path, private: Path, tmp_path: Path) -> None:
    own_rule(project, tmp_path)
    assert memento(project, private, "directive", "keep", "push-from-my-branch", "--everywhere").stdout == "own/rules.md: push-from-my-branch\n"
    assert rule_ids(private / "own/rules.md") == ["push-from-my-branch"]


def test_an_agents_rule_becomes_the_projects_written_anew(project: Path, private: Path, tmp_path: Path) -> None:
    rule = own_rule(project, tmp_path)
    memento(project, private, "directive", "keep", "push-from-my-branch")
    rule.write_text(rule.read_text(encoding="utf-8").replace("push my branch", "push a branch and never main"), encoding="utf-8")
    shared = memento(project, private, "directive", "share", str(rule))
    assert (shared.exit_code, shared.stdout) == (0, f"{RULES}: push-from-my-branch\n"), shared.stderr
    assert "push a branch and never main" in (project / RULES).read_text(encoding="utf-8")
    assert rule_ids(private / JOB_RULES) == []


def test_a_rule_moves_only_from_where_it_stands(project: Path, private: Path, tmp_path: Path) -> None:
    rule = own_rule(project, tmp_path)
    assert refused(memento(project, private, "directive", "keep", "no-such-rule")) == f"rule 'no-such-rule' is not in {RULES}"
    assert refused(memento(project, private, "directive", "share", str(rule))) == "no rule 'push-from-my-branch' of your own stands in the store; 'memento directive add' writes a rule that is new"
    memento(project, private, "directive", "keep", "push-from-my-branch")
    memento(project, private, "directive", "add", str(rule))
    assert refused(memento(project, private, "directive", "keep", "push-from-my-branch", "--everywhere")) == f"rule 'push-from-my-branch' stands in {JOB_RULES} already; drop one of the two by hand"
    assert "push-from-my-branch" in rule_ids(project / RULES)


def test_keeping_a_rule_needs_a_store(project: Path, tmp_path: Path) -> None:
    own_rule(project, tmp_path)
    assert refused(memento(project, None, "directive", "keep", "push-from-my-branch")) == "no private store is named; .memento-store or MEMENTO_STORE names one"


def test_several_rules_move_in_one_call_or_none_does(project: Path, private: Path, tmp_path: Path) -> None:
    own_rule(project, tmp_path)
    first = next(rule for rule in rule_ids(project / RULES) if rule != "push-from-my-branch")
    before = (project / RULES).read_text(encoding="utf-8")
    assert "rule 'no-such-rule' is not in" in refused(memento(project, private, "directive", "keep", "push-from-my-branch", "no-such-rule"))
    assert ((project / RULES).read_text(encoding="utf-8"), (private / JOB_RULES).exists()) == (before, False)
    kept = memento(project, private, "directive", "keep", "push-from-my-branch", first)
    assert (kept.exit_code, kept.stdout) == (0, f"{JOB_RULES}: push-from-my-branch\n{JOB_RULES}: {first}\n"), kept.stderr
    assert rule_ids(private / JOB_RULES) == ["push-from-my-branch", first]
    assert not {"push-from-my-branch", first} & set(rule_ids(project / RULES))


def test_rules_stay_where_they_are_when_something_else_changes_the_record_meanwhile(project: Path, private: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    own_rule(project, tmp_path)

    def changed_meanwhile(*_args: object) -> None:
        (project / RULES).write_text((project / RULES).read_text(encoding="utf-8") + "\n", encoding="utf-8")

    monkeypatch.setattr("memento.own_rules.refuse_new_failures", changed_meanwhile)
    assert "changed while it was checked, so no rule was moved" in refused(memento(project, private, "directive", "keep", "push-from-my-branch"))
    assert not (private / JOB_RULES).exists()


SPARED = ("frame", "directive", "change", "fact", "archived")


def without_kinds(project: Path, *kinds: str) -> None:
    """Take kinds out of a project's schema, map and working tree, and commit."""
    path = project / SCHEMA_PATH
    schema = yaml.safe_load(path.read_text(encoding="utf-8"))
    table = project / ".claude/memento-map.md"
    for kind in kinds:
        home = project / schema["kinds"].pop(kind)["home"]
        if home.is_file():
            home.unlink()
        table.write_text("".join(line for line in table.read_text(encoding="utf-8").splitlines(keepends=True) if f"| {kind} |" not in line), encoding="utf-8")
    path.write_text(yaml.safe_dump(schema, sort_keys=False), encoding="utf-8")
    commit_all(project)


@pytest.fixture
def small(project: Path) -> Path:
    """A project that keeps no record but its charter, its schema, its map and what is optional anyway."""
    charter = project / "CLAUDE.md"
    charter.write_text("".join(line for line in charter.read_text(encoding="utf-8").splitlines(keepends=True) if not line.startswith("@docs/")), encoding="utf-8")
    without_kinds(project, *SPARED)
    return project


def test_a_small_project_needs_no_more_than_its_charter_schema_and_map(small: Path, private: Path) -> None:
    report = memento(small, private, "check").stdout.splitlines()
    assert not [line for line in report if any(kind in line for kind in ("schema key", "omits the kinds"))], report
    assert memento(small, private, "events", "open", "a span").exit_code == 0
    assert memento(small, private, "patdown").exit_code == 0


@pytest.mark.parametrize(
    ("kind", "verb"),
    [("directive", ("directive", "drop", "a-rule")), ("directive", ("directive", "keep", "a-rule")), ("change", ("change", "add", "entry.yaml")), ("change", ("change", "age")), ("fact", ("fact", "replace", "old", "new"))],
)
def test_a_verb_on_a_record_the_project_does_not_keep_is_refused_with_the_way(small: Path, private: Path, kind: str, verb: tuple[str, ...]) -> None:
    assert refused(memento(small, private, *verb)).startswith(f"{SCHEMA_PATH} lists no kind '{kind}', so this project keeps no such record; to begin one, add the kind there")


def test_a_record_left_standing_without_its_kind_is_still_told(project: Path) -> None:
    rules = (project / RULES).read_text(encoding="utf-8")
    without_kinds(project, "directive")
    (project / RULES).write_text(rules, encoding="utf-8")
    commit_all(project)
    assert f"FAIL  {RULES}  not a record the map lists, a declared product, or a retired path" in memento(project, None, "check").stdout


def test_a_map_row_of_a_kind_the_schema_left_out_is_still_told(project: Path) -> None:
    table = (project / ".claude/memento-map.md").read_text(encoding="utf-8")
    without_kinds(project, "fact")
    (project / ".claude/memento-map.md").write_text(table, encoding="utf-8")
    assert "kind 'fact' is not declared in the schema" in memento(project, None, "check").stdout


def test_a_record_given_up_with_its_kind_commits_beside_the_schema(project: Path) -> None:
    schema, table = project / SCHEMA_PATH, project / ".claude/memento-map.md"
    declared = yaml.safe_load(schema.read_text(encoding="utf-8"))
    home = declared["kinds"].pop("fact")["home"]
    schema.write_text(yaml.safe_dump(declared, sort_keys=False), encoding="utf-8")
    table.write_text("".join(line for line in table.read_text(encoding="utf-8").splitlines(keepends=True) if "| fact |" not in line), encoding="utf-8")
    (project / home).unlink()
    git(project, "config", "user.name", "a")
    git(project, "config", "user.email", "a@example.com")
    done = memento(project, None, "commit", "no facts here", SCHEMA_PATH, ".claude/memento-map.md", home)
    assert done.exit_code == 0, done.stderr
    assert home in done.stdout


def test_a_deleted_file_that_never_was_a_record_is_still_refused(project: Path) -> None:
    code = project / "stray.txt"
    code.write_text("x\n", encoding="utf-8")
    commit_all(project)
    code.unlink()
    assert "stray.txt is not a record; commit it with its code" in refused(memento(project, None, "commit", "gone", "stray.txt"))


def test_a_file_left_standing_without_its_kind_is_still_refused(project: Path) -> None:
    rules = (project / RULES).read_text(encoding="utf-8")
    without_kinds(project, "directive")
    (project / RULES).write_text(rules, encoding="utf-8")
    assert f"{RULES} is not a record" in refused(memento(project, None, "commit", "rules", RULES))
