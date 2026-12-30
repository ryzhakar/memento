"""Reading the records back at a session's start: the pat-down, which writes nothing."""

from pathlib import Path

import typer

from memento import Environment, Refusal, refusals_reported
from memento.findings import FAIL, Corpus, split_entries
from memento.git import git_output
from memento.journal_git import found_head
from memento.journal_shapes import HEAD_LABEL, NEWLINE, Head, parse_close_block
from memento.journal import SPAN_VARIABLE
from memento.journal_spans import (
    ClosedSpan,
    Span,
    SpanEvents,
    events_tail,
    newest_close_block,
    open_since,
    open_spans,
    reported_spans,
    span_events,
    span_files,
    span_of,
    span_or_file,
    span_path,
)
from memento.private import MAKES_ONE, NAMES_ONE, JournalPlace, all_findings, folder_in_store, journal_place, pages, store_state, wanted_span
from memento.project import history_directory
from memento.schema import DIGEST_KIND, keeps_journal, load_corpus

FIELD_WIDTH = len("commit  ")
COMMIT_ROW = "commit"
DIRTY_ROW = "dirty"
SPAN_ROW = "span"
CHECK_ROW = "check"
CLOSE_ROW = "close"
STORE_ROW = "store"
READ_ROW = "read"
ADDED_MARK = "+"
REMOVED_MARK = "-"
NUL = "\0"
NO_BASELINE = "none"
CLOSED_SPAN = "closed"
SECTION_SEPARATOR = "\n\n"
LINE_WIDTH = 400
TAIL_LINES = 8
ANOMALY_LINES = 10
CUT_MARK = " […]"
PATDOWN_HELP = (
    "Pat down the records in one short report: the found state (HEAD with the paths git reports changed, the private store, where the project keeps no journal, with what it has not committed, whether it has a remote where this project lies in it, and each page to read there: the agent's own under own/, and those on this job under projects/<project>/notes/, and every open span with the "
    "minute it opened); the anomalies against the baseline (each commit since the baseline's HEAD, each changed path added or gone since "
    "it, the closed span's own journal files left out once a commit holds them, and so the commit that holds its close alone, each open span the baseline closed, or every open span when there is no "
    "baseline, and the count of FAIL findings 'memento check' reports); the baseline, the newest close block; and the last events of each open span, or of the newest span when none is open. "
    f"--span, MEMENTO_SPAN or a .memento-span file narrows baseline and events to one span. Holds at most {ANOMALY_LINES} commits, "
    f"{ANOMALY_LINES} changed paths and {TAIL_LINES} events, and cuts a line at {LINE_WIDTH} characters, naming the command that prints the rest. Reads "
    ".claude/memento.yaml, every record, and git. Writes nothing. Refuses: a repository whose HEAD names no commit; a span off the "
    "'<date>[-<suffix>]' shape or naming no events file."
)
PATDOWN_SPAN_HELP = (
    "The span whose baseline and events to report: '<date>', '<date>-<suffix>', or a suffix alone for its newest span. Omitted, the span MEMENTO_SPAN names, else the one a "
    ".memento-span file names, else the newest close and every open span."
)


def labelled(label: str, text: str) -> str:
    """One report line: a label padded to the report's field width, then its text."""
    return label.ljust(FIELD_WIDTH) + text


def cut_line(line: str) -> str:
    """A report line no longer than LINE_WIDTH, marked where it is cut."""
    return line if len(line) <= LINE_WIDTH else line[: LINE_WIDTH - len(CUT_MARK)] + CUT_MARK


def bounded(lines: list[str], most: int, label: str, rest: str) -> list[str]:
    """The first lines up to a count, then one line counting those left out and naming the command that prints them."""
    return lines if len(lines) <= most else [*lines[:most], labelled(label, f"{len(lines) - most} more: {rest}")]


def baseline_head(closed: ClosedSpan, label_width: int) -> Head:
    """The HEAD the baseline closed at, refused when its close block is off the close shape."""
    _line_number, header, body = next(split_entries(closed.text))
    return parse_close_block(header, body, label_width).head


def paths_listed(root: Path, *args: str) -> set[str]:
    """The paths a git command lists under -z."""
    return set(git_output(root, *args).split(NUL)) - {""}


def own_files(place: JournalPlace, closed: ClosedSpan) -> frozenset[str]:
    """The closed span's own journal files in the project, none when its record names no span or lies in a private store."""
    span = None if place.private else span_of(place.schema, DIGEST_KIND, closed.file)
    return frozenset() if span is None else span_files(place.schema, span)


def closing_commits(corpus: Corpus, since: str, closed: ClosedSpan, own: frozenset[str]) -> set[str]:
    """The commits that hold the close alone: they bring in its block and change no path but the closed span's own journal."""
    if not own:
        return set()
    header = closed.text.split(NEWLINE, 1)[0]
    bringing = git_output(corpus.root, "log", f"-S{header}", "--format=%h", since, "--", closed.file).splitlines()
    return {sha for sha in bringing if paths_listed(corpus.root, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", sha) <= own}


def commits_since(corpus: Corpus, head: Head, closed: ClosedSpan, own: frozenset[str]) -> list[str]:
    """One anomaly line per commit since the baseline's HEAD, newest first, the one that holds the close alone left out."""
    if not corpus.holds_object(head.sha):
        return [labelled(COMMIT_ROW, f"baseline HEAD {head.sha} is not in this repository")]
    since = f"{head.sha}..HEAD"
    closing = closing_commits(corpus, since, closed, own)
    commits = [labelled(COMMIT_ROW, line) for line in git_output(corpus.root, "log", "--format=%h %s", since).splitlines() if line.split(" ", 1)[0] not in closing]
    return bounded(commits, ANOMALY_LINES, COMMIT_ROW, f"git log --oneline {since}")


def committed_own_paths(corpus: Corpus, head: Head, own: frozenset[str]) -> frozenset[str]:
    """The closed span's own journal files that HEAD holds otherwise than the baseline's HEAD did, none where git no longer holds that one."""
    if not corpus.holds_object(head.sha):
        return frozenset()
    return own & paths_listed(corpus.root, "diff", "--name-only", "-z", head.sha, "HEAD")


def dirty_moves(baseline: Head | None, found: Head, left_out: frozenset[str] = frozenset()) -> list[str]:
    """One anomaly line per changed path that appeared or went away since the baseline, the gone ones named in left_out passed over."""
    before = set(baseline.dirty) if baseline else set()
    appeared = [labelled(DIRTY_ROW, f"{ADDED_MARK} {path}") for path in found.dirty if path not in before]
    gone = [labelled(DIRTY_ROW, f"{REMOVED_MARK} {path}") for path in sorted(before - set(found.dirty) - left_out)]
    return bounded(appeared + gone, ANOMALY_LINES, DIRTY_ROW, "git status --short")


def baseline_anomalies(corpus: Corpus, place: JournalPlace | None, closed: ClosedSpan | None, found: Head) -> list[str]:
    """The commits and the changed paths that moved since the baseline, or why the baseline cannot be read."""
    if place is None or closed is None:
        return dirty_moves(None, found)
    try:
        head = baseline_head(closed, place.schema["kinds"]["digest"]["close_label_width"])
    except Refusal as unreadable:
        return [labelled(CLOSE_ROW, f"the baseline close block is unreadable: {unreadable}"), *dirty_moves(None, found)]
    own = own_files(place, closed)
    return commits_since(corpus, head, closed, own) + dirty_moves(head, found, committed_own_paths(corpus, head, own))


def span_anomalies(place: JournalPlace, closed: ClosedSpan | None, opened: list[SpanEvents]) -> list[str]:
    """A line for each open span the baseline does not account for, or that it closed."""
    lines = []
    for found in opened:
        since = f"{found.span.name} open since {open_since(found.text)}"
        if closed is None:
            lines.append(labelled(SPAN_ROW, since))
        elif span_path(place.schema, DIGEST_KIND, found.span) == closed.file:
            lines.append(labelled(SPAN_ROW, f"{since}; the baseline closed it at {closed.minute}"))
    return lines


def tail_sections(reported: list[SpanEvents]) -> list[list[str]]:
    """One section per reported span holding its last events, TAIL_LINES shared among them, or an empty one when no span has an events file."""
    most = max(1, TAIL_LINES // max(1, len(reported)))
    sections = []
    for found in reported:
        lines = events_tail(found.text).rstrip(NEWLINE).splitlines()
        left_out = len(lines) - most
        earlier = [f"{left_out} earlier: memento events tail --span {found.span.name}"] if left_out > 0 else []
        sections.append([f"tail {found.span.name}", *earlier, *lines[-most:]])
    return sections or [["tail", ""]]


def span_rows(opened: list[SpanEvents]) -> list[str]:
    """One found-state row per open span, or one saying every span is closed."""
    return [labelled(SPAN_ROW, f"{found.span.name} open since {open_since(found.text)}") for found in opened] or [labelled(SPAN_ROW, CLOSED_SPAN)]


def store_rows(environment: Environment, place: JournalPlace | None) -> list[str]:
    """The rows on the private store: what it has not committed and whether it has a remote, or that none is named; none where the project keeps its journal."""
    if place is None:
        return [labelled(STORE_ROW, f"none named, so no journal is read; {NAMES_ONE}, {MAKES_ONE}")]
    return [labelled(STORE_ROW, store_state(place, environment.run_git)), labelled("", folder_in_store(place)), *(labelled(READ_ROW, page) for page in pages(place))] if place.private else []


def patdown_report(environment: Environment, named: Span | None = None) -> str:
    """The found state, the anomalies against the baseline, the baseline and the last events, as the pat-down prints them, the last two of the named span alone when one is named."""
    corpus = load_corpus(environment.store.root)
    place = None if environment.private is None and not keeps_journal(corpus.schema) else journal_place(environment)
    found = found_head(environment.run_git, corpus.root, history_directory(corpus.schema) if keeps_journal(corpus.schema) else None)
    failures = sum(finding.level == FAIL for finding in all_findings(environment, corpus))
    reported, opened, closed, spans = [], [], None, []
    if place is not None:
        reported = reported_spans(place.root, place.schema) if named is None else [span_events(place.root, place.schema, named)]
        closed = newest_close_block(place.corpus(), named)
        opened = open_spans(place.root, place.schema)
        spans = span_anomalies(place, closed, opened)
    anomalies = [*baseline_anomalies(corpus, place, closed, found), *spans, labelled(CHECK_ROW, f"{failures} {FAIL}")]
    sections = [
        ["found", labelled(HEAD_LABEL, found.render()), *store_rows(environment, place), *span_rows(opened)],
        ["anomalies", *anomalies],
        ["baseline", *(closed.text.rstrip(NEWLINE).splitlines() if closed else [NO_BASELINE])],
        *tail_sections(reported),
    ]
    return SECTION_SEPARATOR.join(NEWLINE.join(map(cut_line, section)) for section in sections) + NEWLINE


def patdown(ctx: typer.Context, span: str | None = typer.Option(None, "--span", envvar=SPAN_VARIABLE, callback=span_or_file, help=PATDOWN_SPAN_HELP)) -> None:
    """Print the pat-down of the records."""
    with refusals_reported():
        report = patdown_report(ctx.obj, wanted_span(span, ctx.obj))
    typer.echo(report, nl=False)
