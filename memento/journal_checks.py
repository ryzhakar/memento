"""The journal's record checks: each record's shape, the files that must agree, and the history that is only ever appended."""

from collections import Counter
from collections.abc import Iterator
from functools import wraps
from itertools import groupby
from pathlib import PurePosixPath

from memento import Refusal
from memento.actor import Owner, Person, User, parse_actor
from memento.clock import minute
from memento.findings import Check, Corpus, Finding, fail, split_entries
from memento.git import file_at, is_ancestor
from memento.journal_git import HistoryStart, RemovedLine, history_start, lines_removed_since
from memento.journal_shapes import (
    ROUTED_EVENT_KINDS,
    ACTOR_FIELD,
    CLOSE_HEADING,
    ENTRY_HEADING,
    FAILURE_EVENT,
    MINUTE_FIELD,
    QUOTED_LINE_WIDTH,
    WHAT_FIELD,
    close_label_width_shortfall,
    close_labels_disagreement,
    event_fields_of_kind,
    failure_shape,
    failure_unsoundness,
    parse_close_block,
    parse_event_line,
    parse_failure_entry,
    state_overrun,
)
from memento.journal_spans import (
    SPAN_CLOSING,
    SPAN_FILE_NAME,
    SPAN_MARK_END,
    SPAN_OPENING,
    span_marks,
    span_of,
    span_path,
)
from memento.project import JournalCorrection, history_glob, project_of
from memento.schema import DIGEST_KIND, EVENTS_KIND, FAILURE_KIND, SCHEMA_HOME, event_kinds_of, keeps_journal, kind_for


SHORT_SHA_WIDTH = 8
DECISION_EVENT = "decision"
CORRECTION_WAY = (
    f"; a new commit that puts the line back where it stood, letter for letter, ends this; where a person ruled it, list it under project.journal_corrections in {SCHEMA_HOME}: "
    "commit <full sha>, ruling <events path> <minute of their decision line>"
)
SPAN_FILE_PATTERNS = ((EVENTS_KIND, "events*.md"), (DIGEST_KIND, "session*.md"), (FAILURE_KIND, "failures*.md"))


def written_after_ratification(corpus: Corpus, pattern: str) -> list[str]:
    """Journal files the current formats govern; those standing at ratification keep the shape they had."""
    ratified_on = project_of(corpus.schema).ratified_on
    return [path for path in corpus.glob(f"{history_glob(corpus.schema)}/{pattern}") if PurePosixPath(path).parent.name > ratified_on]


def of_a_kept_journal(check: Check) -> Check:
    """The check, silent over a project that keeps no journal."""

    @wraps(check)
    def guarded(corpus: Corpus) -> Iterator[Finding]:
        return check(corpus) if keeps_journal(corpus.schema) else iter(())

    return guarded


@of_a_kept_journal
def check_event_lines(corpus: Corpus) -> Iterator[Finding]:
    """Fail events files misdated at their first line, lines off the events shape, and time running backwards."""
    declared_kinds = {*event_kinds_of(corpus.schema), *ROUTED_EVENT_KINDS}
    for path in written_after_ratification(corpus, "events*.md"):
        day = PurePosixPath(path).parent.name
        lines = corpus.text(path).splitlines()
        if lines and not lines[0].startswith(day):
            yield fail(f"{path}:1", f"first line is not dated {day}, the date naming the file")
        previous = ""
        for number, line in enumerate(lines, 1):
            try:
                event = parse_event_line(line)
            except Refusal as unreadable:
                yield fail(f"{path}:{number}", str(unreadable))
                continue
            if event.kind not in declared_kinds:
                yield fail(f"{path}:{number}", f"'{event.kind}' is not an event kind this schema declares ({', '.join(sorted(declared_kinds))})")
            stamp = minute(event.at)
            if stamp < previous:
                yield fail(f"{path}:{number}", f"time {stamp} goes back from {previous}")
            previous = max(previous, stamp)


def close_block_findings(corpus: Corpus, path: str) -> Iterator[Finding]:
    """Fail each close block of a session record that breaks the close shape or runs its state too long."""
    spec = corpus.schema["kinds"]["digest"]
    for line_number, header, body in split_entries(corpus.text(path)):
        if not header.startswith(CLOSE_HEADING):
            continue
        where = f"{path}:{line_number}"
        try:
            block = parse_close_block(header, body, spec["close_label_width"])
        except Refusal as unreadable:
            yield fail(where, str(unreadable))
            continue
        overrun = state_overrun(block, spec["state_max_lines"])
        if overrun is not None:
            yield fail(where, overrun)


@of_a_kept_journal
def check_close_blocks(corpus: Corpus) -> Iterator[Finding]:
    """Fail a schema whose close labels differ from CloseBlock's or whose close label width cannot hold them, and close blocks breaking the close shape in every session record written after ratification."""
    for disagreement in (close_labels_disagreement(corpus.schema), close_label_width_shortfall(corpus.schema)):
        if disagreement is not None:
            yield fail(SCHEMA_HOME, disagreement)
    for path in written_after_ratification(corpus, "session*.md"):
        yield from close_block_findings(corpus, path)


def unpointed_titles(titles: list[str], events_text: str) -> list[str]:
    """The failure titles no failure line of the span's events file names."""
    pointed = [fields[WHAT_FIELD] for line in events_text.splitlines() if (fields := event_fields_of_kind(line, FAILURE_EVENT)) is not None]
    return [title for title in titles if not any(title in what for what in pointed)]


@of_a_kept_journal
def check_failures(corpus: Corpus) -> Iterator[Finding]:
    """Fail a schema whose failure labels cannot open a paragraph, entries off the failure shape, and failure files outnumbering their events file's failure lines."""
    unsound = failure_unsoundness(corpus.schema)
    if unsound is not None:
        yield fail(SCHEMA_HOME, unsound)
        return
    shape = failure_shape(corpus.schema)
    for path in written_after_ratification(corpus, "failures*.md"):
        entries = list(split_entries(corpus.text(path)))
        for line_number, header, body in entries:
            try:
                parse_failure_entry(header, body, shape)
            except Refusal as unreadable:
                yield fail(f"{path}:{line_number}", str(unreadable))
        span = span_of(corpus.schema, FAILURE_KIND, path)
        if span is None:
            continue
        events_file = span_path(corpus.schema, EVENTS_KIND, span)
        events_text = corpus.text(events_file) if corpus.exists(events_file) else ""
        pointers = sum(event_fields_of_kind(line, FAILURE_EVENT) is not None for line in events_text.splitlines())
        if pointers < len(entries):
            unpointed = unpointed_titles([header.removeprefix(ENTRY_HEADING) for _number, header, _body in entries], events_text)
            named = f"; no failure line names: {'; '.join(unpointed)}" if unpointed else ""
            yield fail(path, f"{len(entries)} entries but {pointers} failure lines in {events_file}{named}")


@of_a_kept_journal
def check_spans_closed_in_digest(corpus: Corpus) -> Iterator[Finding]:
    """Fail events files recording more span closes than their session record holds close blocks."""
    for events_file in written_after_ratification(corpus, "events*.md"):
        span = span_of(corpus.schema, EVENTS_KIND, events_file)
        if span is None:
            continue
        closes = sum(mark.mark == SPAN_CLOSING for mark in span_marks(corpus.text(events_file)))
        digest = span_path(corpus.schema, DIGEST_KIND, span)
        blocks = sum(line.startswith(CLOSE_HEADING) for line in corpus.text(digest).splitlines()) if corpus.exists(digest) else 0
        if closes > blocks:
            yield fail(events_file, f"{closes} span closes but {blocks} close blocks in {digest}")


@of_a_kept_journal
def check_span_file_names(corpus: Corpus) -> Iterator[Finding]:
    """Fail events, session and failures files written after ratification whose names carry no valid span."""
    for kind, pattern in SPAN_FILE_PATTERNS:
        for path in written_after_ratification(corpus, pattern):
            if span_of(corpus.schema, kind, path) is None:
                yield fail(path, SPAN_FILE_NAME)


def check_journal_history(corpus: Corpus) -> Iterator[Finding]:
    """Fail what the journal's history since the memento recipes first landed holds: a removed written line, then a span opened or closed out of turn."""
    start = history_start(corpus.root, project_of(corpus.schema).history_start_file)
    if start is None:
        return
    yield from removed_line_findings(corpus, start)
    if keeps_journal(corpus.schema):
        yield from alternation_findings(corpus, start)


def lines_at(corpus: Corpus, revision: str, path: str) -> list[str]:
    """The lines a revision holds at a path, none where it holds no such file."""
    return (file_at(corpus.root, revision, path) or b"").decode("utf-8").splitlines()


def lines_still_lost(corpus: Corpus, path: str, removed: list[RemovedLine]) -> Iterator[RemovedLine]:
    """The lines removed from one file, given newest commit first as git logs them, without those put back where they stood and without the wrong ones that stood in their place meanwhile."""
    now = corpus.text(path).splitlines() if corpus.exists(path) else []
    stand_ins: Counter[str] = Counter()
    for sha, lines in reversed([(sha, list(lines)) for sha, lines in groupby(removed, key=lambda line: line.sha)]):
        before, after = lines_at(corpus, f"{sha}^", path), lines_at(corpus, sha, path)
        lost: list[RemovedLine] = []
        for line in lines if now[: len(before)] != before else ():
            if stand_ins[line.line]:
                stand_ins[line.line] -= 1
            else:
                lost.append(line)
        if not lost and len(before) == len(after):
            stand_ins += Counter(after) - Counter(before) - Counter(now)
        yield from lost


def removed_line_findings(corpus: Corpus, start: HistoryStart) -> Iterator[Finding]:
    """Fail every line a commit since the start removed from an events, session, failures or measurement file, except one put back where it stood, and except in a commit the project lists as a journal correction that a person ruled."""
    corrected = {correction.commit for correction in project_of(corpus.schema).journal_corrections}
    history = list(lines_removed_since(corpus.root, corpus.schema, start))
    lost = {line for path in {removed.path for removed in history} for line in lines_still_lost(corpus, path, [removed for removed in history if removed.path == path])}
    for removed in history:
        if removed in lost and removed.sha not in corrected:
            yield fail(removed.path, f"commit {removed.sha[:SHORT_SHA_WIDTH]} removes a written line: {removed.line[:QUOTED_LINE_WIDTH]!r}{CORRECTION_WAY}")


def alternation_findings(corpus: Corpus, start: HistoryStart) -> Iterator[Finding]:
    """Fail a span-event opening an open span or closing a closed one, written since the start."""
    lineages: dict[str, str] = {}
    for events_file in written_after_ratification(corpus, "events*.md"):
        lineage = PurePosixPath(events_file).name
        for mark in span_marks(corpus.text(events_file)):
            due = SPAN_CLOSING if lineages.get(lineage) == SPAN_OPENING else SPAN_OPENING
            if mark.mark != due and mark.minute >= start.minute:
                yield fail(f"{events_file}:{mark.line_number}", f"span-event '{mark.mark}{SPAN_MARK_END}' where '{due}{SPAN_MARK_END}' is due; spans open and close in turn")
            lineages[lineage] = mark.mark


def is_a_persons(actor_field: str) -> bool:
    """Whether an events line's actor field spells a human: a person by handle, the user, or the owner of the earlier lines."""
    try:
        return isinstance(parse_actor(actor_field), (Person, User, Owner))
    except Refusal:
        return False


def holds_ruling_at(events_text: str, stamp: str) -> bool:
    """Whether an events file holds a person's decision line stamped at the minute."""
    lines = (event_fields_of_kind(line, DECISION_EVENT) for line in events_text.splitlines())
    return any(fields is not None and fields[MINUTE_FIELD] == stamp and is_a_persons(fields[ACTOR_FIELD]) for fields in lines)


def ruling_problem(corpus: Corpus, correction: JournalCorrection) -> str | None:
    """Why a correction's ruling resolves to no decision line of a person, or None when it resolves."""
    path, stamp = correction.ruling_path, correction.ruling_minute
    if kind_for(corpus.schema, path) != EVENTS_KIND:
        return f"ruling {path} is not an events file"
    if not corpus.exists(path):
        return f"ruling {path} does not exist"
    if not holds_ruling_at(corpus.text(path), stamp):
        return f"ruling {path} holds no decision line of a person at {stamp}"
    return None


def check_journal_corrections(corpus: Corpus) -> Iterator[Finding]:
    """Fail a listed journal correction whose commit is not in HEAD's history, and one whose ruling resolves to no decision line of a person at its minute."""
    for correction in project_of(corpus.schema).journal_corrections:
        if not is_ancestor(corpus.root, correction.commit, "HEAD"):
            yield fail(SCHEMA_HOME, f"journal correction commit {correction.commit} is not in HEAD's history")
        problem = ruling_problem(corpus, correction)
        if problem is not None:
            yield fail(SCHEMA_HOME, f"journal correction {correction.commit}: {problem}")


JOURNAL_CHECKS: tuple[Check, ...] = (check_event_lines, check_close_blocks, check_failures, check_spans_closed_in_digest, check_span_file_names, check_journal_history)
