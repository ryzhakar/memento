"""An agent's private store: a git repository of its own that holds the agent's journal of each project that keeps none."""

import re
from collections.abc import Iterator, Mapping
from pathlib import Path, PurePosixPath
from typing import NamedTuple

import typer
import yaml

from memento import Environment, Refusal, announce, quiet_option, refusals_reported
from memento.findings import Corpus, Finding, normalized, run_checks, schema_mapping
from memento.git import GitRunner, git_exit_status, git_output, main_checkout, tracked_files
from memento.journal_checks import JOURNAL_CHECKS
from memento.journal_git import found_head
from memento.journal_shapes import CLEAN_TREE, DIRTY_PATH_SEPARATOR, DIRTY_TREE
from memento.journal_spans import Span, named_span, span_of, span_path
from memento.project import directory_of_dated_home, history_directory
from memento.scaffold import shipped_default
from memento.schema import DATE_PLACEHOLDER, DIGEST_KIND, DIRECTORY_MARK, EVENTS_KIND, FAILURE_KIND, SCRATCH_KIND, SEGMENT_WILDCARD, SPAN_KINDS, Schema, agreeing_schema, event_kinds_of, keeps_journal, load_corpus, load_schema
from memento.store import Store

store_group = typer.Typer(no_args_is_help=True, help="The private store: init: make the git repository that holds an agent's journal of the projects that have none; take: copy a project's journal into it; leave: take the journal out of the project's schema and map.")

STORE_FILE = ".memento-store"
STORE_VARIABLE = "MEMENTO_STORE"
STORE_MARK = "memento-store.yaml"
STORE_MARK_TEXT = "# A private store of memento: one agent's journal, a folder for each project. memento sets its form.\nform: 1\n"
OLD_FORM_UNTIL = "old_form_until"
OWN_EVENT_KINDS = "event_kinds"
FIRST_SUBJECT = "docs: begin the private store"
NAMES_ONE = f"{STORE_FILE} or {STORE_VARIABLE} names one"
MAKES_ONE = "'memento store init PATH' makes one"
NO_STORE = f"this project keeps no journal, and no private store is named; write its path into {STORE_FILE} at the top of the checkout, or into {STORE_VARIABLE}"
STORE_HOMES = {
    EVENTS_KIND: "journal/{date}/events*.md",
    DIGEST_KIND: "journal/{date}/session*.md",
    FAILURE_KIND: "journal/{date}/failures*.md",
    SCRATCH_KIND: "drafts/{date}/",
}
STORE_JOURNAL = "journal/"
LEFT_FOR_STORES = "the journal went to its agents' private stores"
OWN_PAGES = "own/"
JOB_PAGES = "notes/"
PAGE_SUFFIX = "*.md"


class JournalPlace(NamedTuple):
    """Where a project's journal is written: the project itself, or the agent's private store, with the schema that shapes it there."""

    store: Store
    schema: Schema
    private: bool

    @property
    def root(self) -> Path:
        """The top of the repository that holds the journal."""
        return self.store.root

    def corpus(self) -> Corpus:
        """The corpus the journal is read from: the project's own, or the private store's."""
        if not self.private:
            return load_corpus(self.root)
        return Corpus(root=self.root, schema=self.schema, tracked=tracked_files(self.root))


def named_store(root: Path, variables: Mapping[str, str]) -> Path | None:
    """The private store MEMENTO_STORE names, else the one the .memento-store file of the checkout or of its main checkout names, a relative path read from that file's folder, or None."""
    if variables.get(STORE_VARIABLE):
        return Path(variables[STORE_VARIABLE]).expanduser()
    for checkout in (root, main_checkout(root)):
        if (checkout / STORE_FILE).is_file():
            return checkout / Path((checkout / STORE_FILE).read_text(encoding="utf-8").strip()).expanduser()
    return None


def project_folder(root: Path) -> str:
    """The name of a project's folder in a store: its remote's own name, so that it holds wherever the project is cloned, else its main checkout's folder name."""
    origin = git_exit_status(root, "remote", "get-url", "origin")
    if origin.returncode != 0:
        return main_checkout(root).name
    name = re.split(r"[/:]", origin.stdout.decode().strip().rstrip("/"))[-1].removesuffix(".git")
    return name if name.strip(".") else main_checkout(root).name


class OldForm(NamedTuple):
    """What a store's own file says of the form one project's journal was written in: the day up to which a file keeps its old shape, and the event kinds that project had beside the shipped ones."""

    until: str | None = None
    event_kinds: tuple[str, ...] = ()


def old_form(private: Path, project: str) -> OldForm:
    """What a store's own file says of a project's journal, nothing where it names neither."""
    mark = yaml.safe_load((private / STORE_MARK).read_text(encoding="utf-8")) or {}
    until = (mark.get(OLD_FORM_UNTIL) or {}).get(project)
    return OldForm(None if until is None else str(until), tuple((mark.get(OWN_EVENT_KINDS) or {}).get(project) or ()))


def mark_with_form(private: Path, project: str, form: OldForm) -> str:
    """The text of a store's own file once it also says the form a project's journal was written in: the later of two days, and the event kinds of both."""
    text = (private / STORE_MARK).read_text(encoding="utf-8")
    mark = yaml.safe_load(text) or {}
    before = old_form(private, project)
    until = max((day for day in (before.until, form.until) if day is not None), default=None)
    kinds = list(dict.fromkeys((*before.event_kinds, *form.event_kinds)))
    for key, value in ((OLD_FORM_UNTIL, until), (OWN_EVENT_KINDS, kinds)):
        if value:
            mark[key] = {**(mark.get(key) or {}), project: value}
    comments = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
    return comments + yaml.safe_dump(mark, sort_keys=False, allow_unicode=True)


def store_schema(project: str, form: OldForm = OldForm()) -> Schema:
    """The form memento sets for one project's journal in a private store: the shipped journal kinds, homed in that project's folder, beside the agent's own pages, its pages on this job and the store's own file, with the old form of that project's journal where one is given."""
    shipped = yaml.safe_load(shipped_default())
    kinds = {kind: {**shipped["kinds"][kind], "home": f"projects/{project}/{home}"} for kind, home in STORE_HOMES.items()}
    kinds |= {"own": {"home": OWN_PAGES}, "notes": {"home": f"projects/{project}/{JOB_PAGES}"}, "mark": {"home": STORE_MARK}}
    exempt = {} if form.until is None else {"ratified_on": form.until}
    return schema_mapping({"kinds": kinds, "events": {**shipped["events"], **dict.fromkeys(form.event_kinds, EVENTS_KIND)}, "project": {**shipped["project"], "history_start_file": STORE_MARK, **exempt}})


def has_taken_journal(environment: Environment) -> bool:
    """Whether the agent's private store holds its journal of this project already, so that the agent goes on there, whoever else still writes in the project."""
    private = environment.private
    if private is None or not (private / STORE_MARK).is_file():
        return False
    return (private / history_directory(store_schema(project_folder(environment.store.root)))).is_dir()


def private_journal(environment: Environment) -> JournalPlace | None:
    """The journal in the agent's private store, or None where no store is named, or the project keeps a journal that the agent has not taken."""
    if environment.private is None or (keeps_journal(load_schema(environment.store.root)) and not has_taken_journal(environment)):
        return None
    return journal_place(environment)


def all_findings(environment: Environment, corpus: Corpus) -> list[Finding]:
    """Every finding over the project, then every finding over its journal in the private store, each of these under the store's path."""
    findings = run_checks(corpus, environment.checks)
    private = private_journal(environment)
    if private is not None:
        findings += [finding._replace(where=f"{private.root}/{finding.where}") for finding in run_checks(private.corpus(), JOURNAL_CHECKS)]
    return findings


def drafts_folder(schema: Schema) -> str:
    """The folder holding a journal's drafts, a folder for each date in it, spelled with its trailing slash."""
    return f"{directory_of_dated_home(schema, SCRATCH_KIND)}{DIRECTORY_MARK}"


def folder_in_store(place: JournalPlace) -> str:
    """Where this project's journal and drafts lie in the store."""
    return f"this project's journal/ and drafts/<date>/ lie there in {Path(history_directory(place.schema)).parent}{DIRECTORY_MARK}"


def pages(place: JournalPlace) -> list[str]:
    """The agent's own pages, then its pages on this job, each by its whole path with its count of words."""
    folders = [place.root / place.schema["kinds"][kind]["home"] for kind in ("own", "notes")]
    return [f"{page} ({len(page.read_text(encoding='utf-8').split())} words)" for folder in folders for page in sorted(folder.rglob(PAGE_SUFFIX))]


def store_state(place: JournalPlace, run_git: GitRunner) -> str:
    """The store's path, what it has not committed, and whether it has a remote."""
    dirty = found_head(run_git, place.root, history_directory(place.schema)).dirty
    state = f"{place.root} ({DIRTY_TREE}{DIRTY_PATH_SEPARATOR.join(dirty)})" if dirty else f"{place.root} ({CLEAN_TREE})"
    return state if git_output(place.root, "remote").strip() else f"{state}; it has no remote"


def store_place(environment: Environment, unnamed: str) -> JournalPlace:
    """This project's folder in the agent's private store, refused where no store is named, or the named path is none."""
    if environment.private is None:
        raise Refusal(unnamed)
    if not (environment.private / STORE_MARK).is_file():
        raise Refusal(f"{environment.private} is no private store; 'memento store init {environment.private}' makes one")
    store = Store(root=environment.private, replace_file=environment.store.replace_file)
    project = project_folder(environment.store.root)
    return JournalPlace(store, store_schema(project, old_form(environment.private, project)), private=True)


def journal_place(environment: Environment) -> JournalPlace:
    """Where this project's journal is written: the project where it keeps one that the agent has not taken, else its folder in the agent's private store."""
    root = environment.store.root
    schema = agreeing_schema(root)
    if keeps_journal(schema) and not has_taken_journal(environment):
        return JournalPlace(environment.store, schema, private=False)
    return store_place(environment, NO_STORE)


def wanted_span(text: str | None, environment: Environment) -> Span | None:
    """The span a `--span` argument names in the journal, wherever that is written, or None when it was omitted."""

    def journal() -> tuple[Path, Schema]:
        place = journal_place(environment)
        return place.root, place.schema

    return named_span(text, journal)


def journal_files(root: Path, schema: Schema) -> Iterator[tuple[str, Path]]:
    """Each file that lies where a project's journal kinds live, with its kind."""
    for kind in SPAN_KINDS:
        for file in sorted(root.glob(schema["kinds"][kind]["home"].replace(DATE_PLACEHOLDER, SEGMENT_WILDCARD))):
            yield kind, file


def schema_to_take_by(schema: Schema) -> Schema:
    """A project's schema, or, where its journal was taken out and some of its agents have yet to take theirs, one that finds the old files in the folder it retired for that."""
    if keeps_journal(schema):
        return schema
    old = next((entry["path"] for entry in schema.get("retired") or () if entry.get("reason") == LEFT_FOR_STORES), None)
    if old is None:
        raise Refusal("this project keeps no journal to take")
    shipped = yaml.safe_load(shipped_default())["kinds"]
    homes = {kind: f"{old}{STORE_HOMES[kind].removeprefix(STORE_JOURNAL)}" for kind in SPAN_KINDS}
    return schema_mapping({**schema, "kinds": {**schema["kinds"], **{kind: {**shipped[kind], "home": home} for kind, home in homes.items()}}})


def take_journal(environment: Environment, files: list[str]) -> tuple[list[str], str]:
    """Copy the project's journal, or the named files of it alone, into its folder in the private store, returning the paths written there and where the drafts may go; the project's own stay as they are."""
    root = environment.store.root
    declared = agreeing_schema(root)
    schema = schema_to_take_by(declared)
    place = store_place(environment, f"no private store is named; {NAMES_ONE}")
    journal = place.root / history_directory(place.schema)
    if journal.exists() and not files:
        raise Refusal(f"{journal} holds a journal already; it is taken once")
    sources = {}
    for kind, file in journal_files(root, schema):
        path = normalized(file.relative_to(root))
        span = span_of(schema, kind, path)
        if span is not None:
            sources[path] = (span_path(place.schema, kind, span), file)
    wanted = {normalized(path) for path in files} or set(sources)
    unknown = sorted(wanted - set(sources))
    if unknown:
        raise Refusal(f"{unknown[0]} is no journal file of this project")
    there = sorted(sources[path][0] for path in wanted if (place.root / sources[path][0]).exists())
    if there:
        raise Refusal(f"{place.root / there[0]} is there already; a journal file is taken once")
    taken = {target: file.read_text(encoding="utf-8") for target, file in (sources[path] for path in wanted)}
    days = sorted({PurePosixPath(path).parent.name for path in taken})
    own_kinds = [kind for kind in event_kinds_of(declared) if kind not in event_kinds_of(place.schema)] if keeps_journal(declared) else []
    form = OldForm(days[-2] if len(days) > 1 else None, tuple(own_kinds))
    with place.store.transaction() as act:
        for path in sorted(taken):
            act.replace(path, taken[path])
        if form != OldForm():
            act.replace(STORE_MARK, mark_with_form(place.root, project_folder(root), form))
    drafts = f" from {drafts_folder(declared)}" if keeps_journal(declared) else ""
    return sorted(taken), f"drafts are not taken; copy those you still need{drafts} into {place.root}/{drafts_folder(place.schema)}, a folder for each date"


def git_identity(root: Path) -> dict[str, str]:
    """The name and the address git signs a commit with, as its settings give them at a folder; empty where none stand."""
    return {name: git_exit_status(root, "config", "--get", name).stdout.decode().strip() for name in ("user.name", "user.email")}


def begin_store(path: Path, project: Path) -> None:
    """Make a private store: a new repository holding the mark memento knows it by, committed under the project's git identity where the machine has none of its own."""
    if (path / STORE_MARK).exists():
        raise Refusal(f"{path} is a private store already")
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise Refusal(f"{path} is not empty; a private store begins in a folder of its own")
    around = git_exit_status(next(parent for parent in path.parents if parent.is_dir()), "rev-parse", "--show-toplevel")
    if around.returncode == 0:
        raise Refusal(f"{path} lies inside the repository {around.stdout.decode().strip()}; a private store is a repository of its own")
    path.mkdir(parents=True, exist_ok=True)
    (path / STORE_MARK).write_text(STORE_MARK_TEXT, encoding="utf-8")
    git_output(path, "init", "-q", "-b", "main")
    known, lent = git_identity(path), git_identity(project)
    for name in known:
        if not known[name] and lent[name]:
            git_output(path, "config", name, lent[name])
    git_output(path, "add", "--", STORE_MARK)
    committed = git_exit_status(path, "commit", "-q", "-m", FIRST_SUBJECT)
    if committed.returncode != 0:
        raise Refusal(f"the store is made, and git did not commit its first file: {committed.stderr.decode(errors='replace').strip()}")


@store_group.command(
    "init",
    help=(
        "Make a private store at a path: a new git repository with one committed file, memento-store.yaml, by which memento knows it. A project whose schema lists no events, digest and "
        "failure kinds then has its journal in the store, in projects/<the name of the project's remote, else of its folder>/journal/, once .memento-store at the top of its checkout, which git should ignore, or the "
        "MEMENTO_STORE variable holds the path. Pages that go with the agent everywhere lie in own/, those on one job in projects/<name>/notes/, and the pat-down names both to be read. Where git has no name and address of yours for the whole machine, the store takes those of the project you stand in. A second copy of the store is worth having, since without one it is lost with its machine; memento says nothing of where. Prints the path. Refuses: a path that is a store already, that is not empty, or that lies "
        "inside another repository; a commit git rejects."
    ),
)
def init(ctx: typer.Context, path: str = typer.Argument(..., help="Where the store goes, a folder that is absent or empty."), quiet: bool = quiet_option()) -> None:
    """Make a private store."""
    place = Path(path).expanduser()
    with refusals_reported():
        begin_store(place, ctx.obj.store.root)
    announce(str(place), quiet)


@store_group.command(
    "take",
    help=(
        "Copy the journal a project keeps, its events, session and failures files, into the project's folder in the private store, so that its agent goes on there where it was: from then on your verbs write to the store, whoever else still writes in the project. "
        "Where several agents write in one project, name your own files alone, FILES such as docs/orchestration_log/history/*/*-<your suffix>.md; each agent takes its own when it likes, before or after 'memento store leave'. Its drafts are not copied, since not all are worth keeping; stderr says where those still needed go. What was taken keeps its shape: the check holds only the newest day taken, and what comes after it, to the form of today; the store's memento-store.yaml says so under old_form_until, a day for each project, which you may move, and under event_kinds which kinds of event that project had of its own, which you may go on writing. The project's own files stay, "
        "and so does its schema until 'memento store leave' takes the journal out of it for everybody. "
        "Reads .claude/memento.yaml and the journal; prints one path per file written in the store and commits nothing. Refuses: a project that keeps no journal and left none for its agents; no store named; without FILES, a store that holds a journal of this project already; a file that is no journal file, or that the store holds."
    ),
)
def take(ctx: typer.Context, files: list[str] | None = typer.Argument(None, help="Your own journal files, relative to the project root; with none, the whole journal."), quiet: bool = quiet_option()) -> None:
    """Copy a project's journal into the private store."""
    with refusals_reported():
        written, drafts = take_journal(ctx.obj, files or [])
    announce("\n".join(written), quiet)
    if not quiet:
        typer.echo(drafts, err=True)
