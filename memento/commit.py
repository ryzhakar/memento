"""Committing records: named record paths, after a green check, in the root checkout, under one typed subject line."""

from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict

from memento import Environment, Refusal, announce, construct, quiet_option, refusals_reported
from memento.findings import FAIL, Check, Corpus, Finding, normalized, run_checks, schema_mapping
from memento.git import file_at_head, git_exit_status, git_output, tracks
from memento.journal_checks import JOURNAL_CHECKS
from memento.journal_shapes import visible_single_line
from memento.journal_spans import Span, span_files, span_of, span_or_file
from memento.private import JournalPlace, private_journal, wanted_span
from memento.project import Project, project_of
from memento.schema import SCHEMA_HOME, SCRATCH_KIND, SPAN_KINDS, Schema, agreeing_schema, kind_for
from memento.store import record_lock, refuse_worktree

KINDS_NO_VERB_WRITES = ("label_audit", "label_defects", "report")
COMMIT_HELP = (
    "Commit record paths: run every record check, then 'git add' and 'git commit' the named paths alone in the "
    "checkout the command runs in, a linked worktree included (there, journal files of one suffixed span only), with the one-line message "
    "'<commit_type>: <subject>' and no body, the type and the subject's word cap read from the schema's project "
    "block. Journal files of a project that keeps none, and the agent's drafts and pages, are committed in the private store they lie in, apart from the project's records. Reads .claude/memento.yaml, every record, and git; prints '<short sha> <commit_type>: <subject>' and one "
    "line per path; a deleted or moved record is named by its old path as by its new, and a record given up together with its kind is named beside the schema. Refuses: a folder; a path no record kind covers, a scratch path of the project or a product path; a record of a kind no "
    "memento verb writes (label_audit, label_defects, report); a path with no change; a subject over the cap or of "
    "more than one line; any FAIL finding, the named paths counted as committed, though journal files named alone, and the files of a private store, are refused for a FAIL of their own only, and one elsewhere is told on stderr; in a linked worktree, a journal file of the main span, or of several "
    "spans; with --span, a journal file of another span; with --fold, a HEAD on a remote branch or one that "
    "changed a path the fold does not name; a commit git rejects, after which the named paths are unstaged."
)
COMMIT_FOLD_HELP = (
    "Amend the previous commit with these paths instead of adding one, under the given subject. Refuses while HEAD is on "
    "a remote branch as last fetched, or when HEAD changed a path the fold does not name."
)
COMMIT_SPAN_HELP = (
    "The span whose journal files this commit may hold, '<date>', '<date>-<suffix>', or a suffix alone for its newest span; records other than the journal pass beside them. "
    "A suffixed span may commit its journal from a linked worktree, in that worktree. Omitted, the span a .memento-span file names, else the one the named journal files belong to; unlike the journal verbs, commit does not read MEMENTO_SPAN."
)


class CommitMessage(BaseModel):
    """A record commit's one-line message: the project's commit type and a single-line subject."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    subject: Annotated[str, AfterValidator(visible_single_line("subject"))]

    def render(self, project: Project) -> str:
        """The message as git records it."""
        return f"{project.commit_type}: {self.subject}"


def refuse_long_subject(subject: str, project: Project) -> None:
    """Refuse a subject over the project's word cap."""
    words = len(subject.split())
    if words > project.commit_subject_words:
        raise Refusal(f"subject runs {words} words, over {project.commit_subject_words}")


def span_of_records(schema: Schema, records: list[str]) -> Span | None:
    """The one span the journal files among these paths belong to by their names, or None when there is none or several."""
    kinds = [(kind_for(schema, path), path) for path in records]
    spans = {span_of(schema, kind, path) for kind, path in kinds if kind in SPAN_KINDS}
    return spans.pop() if len(spans) == 1 else None


def refuse_main_journal_in_worktree(root: Path, schema: Schema, span: Span | None, records: list[str]) -> None:
    """Refuse, in a linked worktree, a journal file unless the commit is of one suffixed span; every other record may be committed there."""
    if span is not None and span.suffix is not None:
        return
    if any(kind_for(schema, path) in SPAN_KINDS for path in records) or (span is not None and span.suffix is None):
        refuse_worktree(root)


def refuse_paths_outside_span(schema: Schema, span: Span | None, records: list[str]) -> None:
    """Refuse another span's events, session or failures file; any path passes when no span is named."""
    if span is None:
        return
    own_files = span_files(schema, span)
    for path in records:
        if path not in own_files and kind_for(schema, path) in SPAN_KINDS:
            raise Refusal(f"{path} is outside span {span.name}'s own files: {', '.join(sorted(own_files))}")


def left_with_its_kind(place: JournalPlace, path: str) -> bool:
    """Whether a path is gone from the working tree, and its kind from the schema, while HEAD's schema still covers it: a record the project gives up together with its kind."""
    if (place.root / path).exists() or kind_for(place.schema, path) is not None:
        return False
    held = file_at_head(place.root, SCHEMA_HOME)
    return held is not None and kind_for(schema_mapping(yaml.safe_load(held)), path) is not None


def refuse_unwritten_path(place: JournalPlace, path: str) -> None:
    """Refuse a path that is not committed as a record: a folder, no record at all, the project's scratch, or a kind closed to every verb; a private store keeps its drafts."""
    if (place.root / path).is_dir():
        raise Refusal(f"{path} is a folder; name each file in it")
    if left_with_its_kind(place, path):
        return
    kind = kind_for(place.schema, path)
    if kind is None or (kind == SCRATCH_KIND and not place.private):
        raise Refusal(f"{path} is not a record; commit it with its code")
    if kind in KINDS_NO_VERB_WRITES:
        raise Refusal(f"{path} is a {kind} record, which no memento verb writes")


def refuse_unchanged_path(root: Path, path: str) -> None:
    """Refuse a path git reports no change at."""
    if not git_output(root, "status", "--porcelain", "--", path):
        raise Refusal(f"{path} has no change to commit")


def as_committed(corpus: Corpus, records: list[str]) -> Corpus:
    """The corpus as it stands once the named paths are committed: a new one tracked, a deleted one gone."""
    present = {path for path in records if (corpus.root / path).exists()}
    return replace(corpus, tracked=sorted((set(corpus.tracked) - set(records)) | present))


def told(failures: list[Finding]) -> str:
    """How many failures there are, the first of them, and what lists the rest."""
    return f"{len(failures)} {FAIL}, first {failures[0].where}: {failures[0].message}; 'memento check' lists them"


def place_of(environment: Environment, records: list[str]) -> JournalPlace:
    """The repository these paths are committed in: the private store when a home of the store covers them, else the project; refused when some are and some are not."""
    private = private_journal(environment)
    in_store = [path for path in records if private is not None and kind_for(private.schema, path) is not None]
    if private is None or not in_store:
        return JournalPlace(environment.store, agreeing_schema(environment.store.root), private=False)
    if len(in_store) < len(records):
        raise Refusal("journal files, drafts and own pages lie in the private store and the other records in the project; commit each on their own")
    return private


def refuse_failing_records(place: JournalPlace, checks: tuple[Check, ...], records: list[str]) -> list[Finding]:
    """Refuse while any record check fails, the named paths counted as committed; journal files named alone, and whatever lies in a private store, wait for no other file, so the failures elsewhere are returned."""
    findings = run_checks(as_committed(place.corpus(), records), checks)
    failures = [finding for finding in findings if finding.level == FAIL]
    elsewhere = []
    if place.private or all(kind_for(place.schema, path) in SPAN_KINDS for path in records):
        elsewhere = [finding for finding in failures if finding.where.partition(":")[0] not in records]
    own = [finding for finding in failures if finding not in elsewhere]
    if own:
        raise Refusal(f"the records hold {told(own)}")
    return elsewhere


def refuse_unfoldable_head(root: Path, records: list[str]) -> None:
    """Refuse a fold unless HEAD is on no remote branch and changed only the named paths."""
    if git_output(root, "branch", "-r", "--contains", "HEAD").strip():
        raise Refusal("HEAD is on a remote branch; a fold rewrites only a commit not yet pushed")
    head_paths = set(git_output(root, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines())
    outside = sorted(head_paths - set(records))
    if outside:
        raise Refusal(f"HEAD also changed {', '.join(outside)}, which the fold does not name; commit these paths on their own")


def commit_records(environment: Environment, subject: str, paths: list[str], span: Span | None, fold: bool = False) -> tuple[str, str, list[str], list[Finding]]:
    """Commit the named record paths alone under '<commit_type>: <subject>' once the check lets them, returning the commit's short sha, its message, the paths and the failures of other records; a named span keeps out another span's journal files."""
    message = construct(CommitMessage, subject=subject)
    records = [normalized(path) for path in paths]
    place = place_of(environment, records)
    root, schema = place.root, place.schema
    project = project_of(schema)
    refuse_long_subject(subject, project)
    span = span or span_of_records(schema, records)
    refuse_main_journal_in_worktree(root, schema, span, records)
    refuse_paths_outside_span(schema, span, records)
    with record_lock(root):
        for path in records:
            refuse_unwritten_path(place, path)
            refuse_unchanged_path(root, path)
        elsewhere = refuse_failing_records(place, JOURNAL_CHECKS if place.private else environment.checks, records)
        if fold:
            refuse_unfoldable_head(root, records)
        unstaged = [path for path in records if (root / path).exists() or tracks(root, path)]
        if unstaged:
            git_output(root, "add", "--", *unstaged)
        amend = ["--amend"] if fold else []
        committed = git_exit_status(root, "commit", "-q", *amend, "-m", message.render(project), "--", *records)
        if committed.returncode != 0:
            git_output(root, "reset", "-q", "--", *records)
            raise Refusal(f"git did not commit, so the records are unstaged: {committed.stderr.decode(errors='replace').strip()}")
    return git_output(root, "rev-parse", "--short", "HEAD").strip(), message.render(project), records, elsewhere


def commit(
    ctx: typer.Context,
    subject: str = typer.Argument(..., help="The commit subject after the commit type, within the project's word cap."),
    paths: list[str] = typer.Argument(..., help="The record paths to commit, relative to the project root."),
    span: str | None = typer.Option(None, "--span", callback=span_or_file, help=COMMIT_SPAN_HELP),
    fold: bool = typer.Option(False, "--fold", help=COMMIT_FOLD_HELP),
    quiet: bool = quiet_option(),
) -> None:
    """Commit the named record paths after a green check."""
    with refusals_reported():
        sha, message, records, elsewhere = commit_records(ctx.obj, subject, paths, wanted_span(span, ctx.obj), fold)
    announce("\n".join([f"{sha} {message}", *records]), quiet)
    if elsewhere:
        typer.echo(f"committed, though other records hold {told(elsewhere)}", err=True)
