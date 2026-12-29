"""`memento patdown` measures the found state against the newest close block and writes nothing."""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from tests.conftest import HISTORY, KEEPER, commit_tree, git, replace_once, run_memento
from tests.test_scaffold import commit_all, fresh_repository, run

OPEN_EVENTS_FILE = f"{HISTORY}/2026-10-01/events.md"
EVENING = datetime.fromisoformat("2026-10-01T19:00:00+02:00")
NEXT_DAY = datetime.fromisoformat("2026-10-02T09:00:00+02:00")


def tree_bytes(root: Path) -> dict[str, bytes]:
    """Every file of the tree outside git's directory, by path, with its bytes."""
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file() and ".git" not in path.parts}


def test_patdown_reports_what_moved_since_the_newest_close(record_tree: Path) -> None:
    (record_tree / "notes.txt").write_text("left over\n", encoding="utf-8")
    base = git(record_tree, "rev-parse", "--short", "HEAD").strip()
    run_memento(record_tree, "digest", "close", "the verbs stand", "none", "review")
    records = git(record_tree, "rev-parse", "--short", commit_tree(record_tree, "close the span")).strip()
    replace_once(record_tree, "docs/capabilities.md", "slices its input.", "slices its input in pieces.")
    pieces = git(record_tree, "rev-parse", "--short", commit_tree(record_tree, "edit capabilities")).strip()
    (record_tree / "draft.txt").write_text("new\n", encoding="utf-8")
    run_memento(record_tree, "events", "open", "the evening", now=EVENING)
    before = tree_bytes(record_tree)
    result = run_memento(record_tree, "patdown")
    found = f"{pieces} (dirty: {HISTORY}/2026-10-01/events.md, draft.txt)"
    assert (result.exit_code, result.stdout) == (
        0,
        "\n".join(
            [
                "found",
                f"HEAD    {found}",
                "span    2026-10-01 open since 2026-10-01T19:00",
                "",
                "anomalies",
                f"commit  {pieces} edit capabilities",
                f"commit  {records} close the span",
                f"dirty   + {HISTORY}/2026-10-01/events.md",
                "dirty   + draft.txt",
                "dirty   - notes.txt",
                "span    2026-10-01 open since 2026-10-01T19:00; the baseline closed it at 2026-10-01T10:30",
                "check   0 FAIL",
                "",
                "baseline",
                "## Close — 2026-10-01T10:30",
                "",
                f"HEAD    {base} (dirty: notes.txt)",
                "state   the verbs stand",
                "open    none",
                "next    review",
                "",
                "tail 2026-10-01",
                "2026-10-01T19:00 | self | span-event | open; the evening",
                "",
            ]
        ),
    )
    assert tree_bytes(record_tree) == before


def test_patdown_leaves_out_the_closed_spans_own_journal_once_it_is_committed(record_tree: Path) -> None:
    (record_tree / "notes.txt").write_text("left over\n", encoding="utf-8")
    run_memento(record_tree, "events", "add", "self", "decision", "keep the verbs")
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    assert f"(dirty: {HISTORY}/2026-10-01/events.md, notes.txt)" in (record_tree / HISTORY / "2026-10-01/session.md").read_text(encoding="utf-8")
    records = git(record_tree, "rev-parse", "--short", commit_tree(record_tree, "close the span")).strip()
    assert f"\nanomalies\ncommit  {records} close the span\ndirty   - notes.txt\ncheck   " in run_memento(record_tree, "patdown").stdout


def test_patdown_leaves_out_the_new_folder_a_span_closed_in_once_it_is_committed(record_tree: Path) -> None:
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    commit_tree(record_tree, "close the span")
    run_memento(record_tree, "events", "open", "the next day", now=NEXT_DAY)
    run_memento(record_tree, "digest", "close", "s", "o", "n", now=NEXT_DAY)
    assert f"(dirty: {HISTORY}/2026-10-02/events.md)" in (record_tree / HISTORY / "2026-10-02/session.md").read_text(encoding="utf-8")
    commit_tree(record_tree, "close the next day")
    assert "\ndirty " not in run_memento(record_tree, "patdown").stdout


@pytest.mark.parametrize("now", [EVENING, NEXT_DAY], ids=["a folder git tracks", "a new folder"])
def test_patdown_reports_a_journal_file_lost_before_any_commit_took_it(record_tree: Path, now: datetime) -> None:
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    commit_tree(record_tree, "close the span")
    run_memento(record_tree, "events", "open", "the next one", now=now)
    run_memento(record_tree, "failure", "add", "It broke", "One.", "Two.", "Three.", now=now)
    run_memento(record_tree, "digest", "close", "s", "o", "n", now=now)
    failures = record_tree / HISTORY / f"{now:%Y-%m-%d}" / "failures.md"
    failures.rename(record_tree.parent / "lost.md")
    commit_tree(record_tree, "close the next one")
    assert [line for line in anomalies(run_memento(record_tree, "patdown").stdout) if line.startswith("dirty")] == [f"dirty   - {failures.relative_to(record_tree)}"]


def test_patdown_reports_the_closed_spans_lines_lost_before_any_commit_took_them(record_tree: Path) -> None:
    run_memento(record_tree, "events", "add", "self", "decision", "keep the verbs")
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    git(record_tree, "add", f"{HISTORY}/2026-10-01/session.md")
    git(record_tree, "commit", "-q", "-m", "the close alone")
    git(record_tree, "checkout", "-q", "--", OPEN_EVENTS_FILE)
    assert f"dirty   - {OPEN_EVENTS_FILE}" in anomalies(run_memento(record_tree, "patdown").stdout)


def anomalies(report: str) -> list[str]:
    """The lines of a pat-down's anomalies section."""
    return report.split("\nanomalies\n")[1].split("\n\n")[0].splitlines()


def test_patdown_finds_nothing_after_the_first_close_of_a_new_project_is_committed(tmp_path: Path) -> None:
    root = fresh_repository(tmp_path)
    run(root, "init")
    commit_all(root)
    run(root, "events", "open", "the first day")
    run(root, "digest", "close", "s", "o", "n")
    commit_all(root)
    assert anomalies(run(root, "patdown").stdout) == ["check   0 FAIL"]


def test_patdown_reports_a_later_commit_to_the_closed_spans_journal(record_tree: Path) -> None:
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    commit_tree(record_tree, "close the span")
    with (record_tree / OPEN_EVENTS_FILE).open("a", encoding="utf-8") as events:
        events.write("2026-10-01T10:31 | self | decision | after the close\n")
    later = git(record_tree, "rev-parse", "--short", commit_tree(record_tree, "write past the close")).strip()
    assert [line for line in anomalies(run_memento(record_tree, "patdown").stdout) if line.startswith("commit")] == [f"commit  {later} write past the close"]


def test_patdown_reports_a_new_folder_that_held_more_than_the_closed_spans_journal(record_tree: Path) -> None:
    run_memento(record_tree, "digest", "close", "s", "o", "n")
    commit_tree(record_tree, "close the span")
    run_memento(record_tree, "events", "open", "the next day", now=NEXT_DAY)
    run_memento(record_tree, "events", "open", "--suffix", "side", "beside", now=NEXT_DAY)
    run_memento(record_tree, "digest", "close", "--span", "2026-10-02", "s", "o", "n", now=NEXT_DAY)
    both = git(record_tree, "rev-parse", "--short", commit_tree(record_tree, "commit both spans")).strip()
    found = anomalies(run_memento(record_tree, "patdown").stdout)
    assert f"commit  {both} commit both spans" in found
    assert [line for line in found if line.startswith("dirty")] == [f"dirty   - {HISTORY}/2026-10-02/events-side.md"]


def test_patdown_reports_another_spans_journal_gone_since_the_close(record_tree: Path) -> None:
    run_memento(record_tree, "events", "open", "--suffix", "side", "beside")
    run_memento(record_tree, "digest", "close", "--span", "2026-10-01", "s", "o", "n")
    commit_tree(record_tree, "close the span")
    assert f"dirty   - {HISTORY}/2026-10-01/events-side.md\n" in run_memento(record_tree, "patdown").stdout


def test_patdown_counts_the_failing_findings(record_tree: Path) -> None:
    replace_once(record_tree, "docs/results.md", "2026-10-01", "October")
    assert "\ncheck   1 FAIL\n\nbaseline\n" in run_memento(record_tree, "patdown").stdout


def test_patdown_names_a_baseline_head_the_repository_does_not_hold(record_tree: Path) -> None:
    assert "commit  baseline HEAD abc1234 is not in this repository\n" in run_memento(record_tree, "patdown").stdout


def test_patdown_names_a_baseline_close_block_it_cannot_read(record_tree: Path) -> None:
    replace_once(record_tree, f"{HISTORY}/2026-09-30/session.md", "abc1234 (clean)", "abc1234, clean")
    stdout = run_memento(record_tree, "patdown").stdout
    assert "close   the baseline close block is unreadable: HEAD is not '<sha> (clean)' or '<sha> (dirty: <paths>)'\n" in stdout
    assert "\ncommit  " not in stdout


def test_patdown_with_no_close_block_reports_against_no_baseline(record_tree: Path) -> None:
    (record_tree / f"{HISTORY}/2026-09-30/session.md").write_text("# 2026-09-30\n", encoding="utf-8")
    stdout = run_memento(record_tree, "patdown").stdout
    assert "\n\nbaseline\nnone\n\ntail 2026-10-01\n" in stdout
    assert f"dirty   + {HISTORY}/2026-09-30/session.md\nspan    2026-10-01 open since 2026-10-01T09:00\ncheck   " in stdout


def test_patdown_takes_the_later_written_of_close_blocks_stamped_one_minute_as_its_baseline(record_tree: Path) -> None:
    run_memento(record_tree, "digest", "close", "s", "o", "first")
    run_memento(record_tree, "events", "open", "again")
    run_memento(record_tree, "digest", "close", "s", "o", "second")
    assert "open    o\nnext    second\n\ntail 2026-10-01\n" in run_memento(record_tree, "patdown").stdout


def test_patdown_where_head_names_no_commit_is_refused(record_tree: Path) -> None:
    git(record_tree, "checkout", "-q", "--orphan", "unborn")
    result = run_memento(record_tree, "patdown")
    assert (result.exit_code, result.stdout, result.stderr) == (1, "", "refused: HEAD names no commit yet; git status has nothing to measure against\n" + KEEPER)


def test_patdown_stays_short_however_long_the_span_and_the_history(record_tree: Path) -> None:
    long_words = "word " * 300
    for number in range(30):
        run_memento(record_tree, "events", "add", "--quiet", "self", "decision", f"{number} {long_words}".strip())
        (record_tree / f"stray-{number}.txt").write_text("x\n", encoding="utf-8")
    stdout = run_memento(record_tree, "patdown").stdout
    assert len(stdout) < 6000
    assert "earlier: memento events tail --span 2026-10-01\n" in stdout
    assert " more: git status --short\n" in stdout
    assert stdout.splitlines()[-1].startswith("2026-10-01T10:30 | self | decision | 29 word") and stdout.endswith(" […]\n")


def test_patdown_of_a_named_span_reports_its_own_baseline_and_events(record_tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run_memento(record_tree, "events", "open", "--suffix", "side", "beside")
    both = run_memento(record_tree, "patdown").stdout
    assert "\ntail 2026-10-01\n" in both and "\ntail 2026-10-01-side\n" in both
    monkeypatch.setenv("MEMENTO_SPAN", "2026-10-01-side")
    own = run_memento(record_tree, "patdown").stdout
    assert "\nbaseline\nnone\n\ntail 2026-10-01-side\n" in own
    assert "\ntail 2026-10-01\n" not in own


REPOSITORY = Path(__file__).resolve().parent.parent


def run_program(root: Path, *args: str, **variables: str) -> subprocess.CompletedProcess[bytes]:
    """The memento program in a process of its own, as a member's shell starts it."""
    return subprocess.run([sys.executable, "-m", "memento", *args], cwd=root, capture_output=True, env={**os.environ, "PYTHONPATH": str(REPOSITORY), **variables})


def test_a_command_outside_any_repository_is_refused_without_a_traceback(tmp_path: Path) -> None:
    done = run_program(tmp_path, "check")
    assert done.returncode == 1
    assert done.stderr.decode().startswith(f"refused: git reads no repository at {tmp_path}: ")
    assert "Traceback" not in done.stderr.decode()


@pytest.mark.parametrize(
    ("args", "shown"),
    [(["help"], "\ninit: "), (["help", "--full"], "\nmemento init\n"), (["--help"], "Usage: "), (["init", "--help"], "Usage: "), (["events", "add", "--help"], "Usage: ")],
)
def test_help_is_given_outside_any_repository(tmp_path: Path, args: list[str], shown: str) -> None:
    done = run_program(tmp_path, *args)
    assert (done.returncode, done.stderr.decode()) == (0, "")
    assert shown in done.stdout.decode()


@pytest.mark.parametrize("args", [["events", "add", "self", "decision", "--", "--help"], ["events", "add", "self", "decision", "help"]])
def test_a_text_that_speaks_of_help_is_still_refused_outside_any_repository(tmp_path: Path, args: list[str]) -> None:
    done = run_program(tmp_path, *args)
    assert done.returncode == 1
    assert done.stderr.decode().startswith(f"refused: git reads no repository at {tmp_path}: ")


def test_a_repository_of_another_user_is_refused_with_gits_own_remedy(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    done = run_program(tmp_path, "check", GIT_TEST_ASSUME_DIFFERENT_OWNER="1")
    assert done.returncode == 1
    assert "safe.directory" in done.stderr.decode()
