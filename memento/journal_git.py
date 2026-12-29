"""The git reads the journal needs: HEAD with the paths changed beside it, and the journal's history since the memento recipes landed."""

from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from memento import Refusal, construct
from memento.clock import MINUTE_FORMAT
from memento.git import GitRunner, git_output
from memento.journal_shapes import Head
from memento.schema import DATE_PLACEHOLDER, SEGMENT_WILDCARD, Schema


NO_HEAD_COMMIT = "HEAD names no commit yet; git status has nothing to measure against"
PORCELAIN_PATH_START = len("XY ")
JOURNAL_KINDS = ("events", "digest", "failure", "measurement")
GLOB_PATHSPEC = ":(glob)"
COMMIT_MARK = "\x01"
DIFF_FILE_HEADER = "diff --git "
DIFF_NEW_PATH = " b/"
HUNK_HEADER = "@@"
REMOVED_LINE = "-"
PARENTS_OF = "^@"
PLAIN_PATCH_LOG = ("log", "-p", "--no-renames", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")


class HistoryStart(NamedTuple):
    """The commit that first added the memento recipes, from which the journal's history is held append-only."""

    sha: str
    minute: str


def history_start(root: Path, recipes_file: str) -> HistoryStart | None:
    """The oldest commit adding the memento recipes file, or None when the history holds none."""
    added = git_output(root, "log", "--diff-filter=A", "--format=%H %ad", f"--date=format:{MINUTE_FORMAT}", "--", recipes_file)
    oldest = added.splitlines()[-1:]
    if not oldest:
        return None
    sha, stamp = oldest[0].split()
    return HistoryStart(sha, stamp)


def journal_pathspecs(schema: Schema) -> list[str]:
    """Git pathspecs covering every journal home and the measurement log."""
    homes = (schema["kinds"][kind]["home"].replace(DATE_PLACEHOLDER, SEGMENT_WILDCARD) for kind in JOURNAL_KINDS if kind in schema["kinds"])
    return [f"{GLOB_PATHSPEC}{home}" for home in homes]


class RemovedLine(NamedTuple):
    """A line a commit removed from a journal file."""

    sha: str
    path: str
    line: str


def removed_lines(log: str) -> Iterator[RemovedLine]:
    """Every line a `git log -p` output, its commits marked by COMMIT_MARK, removes inside a hunk."""
    sha, path, in_hunk = "", "", False
    for line in log.splitlines():
        if line.startswith(COMMIT_MARK):
            sha, in_hunk = line.removeprefix(COMMIT_MARK), False
        elif line.startswith(DIFF_FILE_HEADER):
            path, in_hunk = line.rpartition(DIFF_NEW_PATH)[2], False
        elif line.startswith(HUNK_HEADER):
            in_hunk = True
        elif in_hunk and line.startswith(REMOVED_LINE):
            yield RemovedLine(sha, path, line.removeprefix(REMOVED_LINE))


def lines_removed_since(root: Path, schema: Schema, start: HistoryStart) -> Iterator[RemovedLine]:
    """Every line a commit since the start removed from an events, session, failures or measurement file."""
    pathspecs = journal_pathspecs(schema)
    if not pathspecs:
        return iter(())
    log = git_output(root, *PLAIN_PATCH_LOG, f"--format={COMMIT_MARK}%H", "HEAD", "--not", f"{start.sha}{PARENTS_OF}", "--", *pathspecs)
    return removed_lines(log)


def named_by_file(run_git: GitRunner, root: Path, path: str, history: str | None) -> list[str]:
    """A changed path as git reports it, or the files in it where it is a new folder that holds nothing but the journal's history, so that each can be missed by name."""
    if history is None or not path.endswith("/") or not (path.startswith(f"{history}/") or history.startswith(path)):
        return [path]
    files = run_git(root, "ls-files", "--others", "--exclude-standard", "--", path).stdout.decode("utf-8").splitlines()
    return files if all(file.startswith(f"{history}/") for file in files) else [path]


def found_head(run_git: GitRunner, root: Path, history: str | None) -> Head:
    """HEAD's short sha and the paths git reports changed in the working tree, those in the history directory each by name where the project keeps one, refused when HEAD names no commit."""
    head = run_git(root, "rev-parse", "--short", "HEAD")
    if head.returncode != 0:
        raise Refusal(NO_HEAD_COMMIT)
    status = run_git(root, "status", "--porcelain").stdout.decode("utf-8")
    dirty = tuple(path for entry in status.splitlines() for path in named_by_file(run_git, root, entry[PORCELAIN_PATH_START:], history))
    return construct(Head, sha=head.stdout.decode("utf-8").strip(), dirty=dirty)
