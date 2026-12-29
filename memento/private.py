"""An agent's private store: a git repository of its own that holds the agent's journal of each project that keeps none."""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import typer
import yaml

from memento import Environment, Refusal, announce, quiet_option, refusals_reported
from memento.findings import Corpus, Finding, run_checks, schema_mapping
from memento.git import GitRunner, git_exit_status, git_output, main_checkout, tracked_files
from memento.journal_checks import JOURNAL_CHECKS
from memento.journal_git import found_head
from memento.journal_shapes import CLEAN_TREE, DIRTY_PATH_SEPARATOR, DIRTY_TREE
from memento.journal_spans import Span, named_span
from memento.project import history_directory
from memento.scaffold import shipped_default
from memento.schema import DIGEST_KIND, EVENTS_KIND, FAILURE_KIND, SCRATCH_KIND, Schema, agreeing_schema, keeps_journal, load_corpus, load_schema
from memento.store import Store

store_group = typer.Typer(no_args_is_help=True, help="The private store: init: make the git repository that holds an agent's journal of the projects that keep none.")

STORE_FILE = ".memento-store"
STORE_VARIABLE = "MEMENTO_STORE"
STORE_MARK = "memento-store.yaml"
STORE_MARK_TEXT = "# A private store of memento: one agent's journal, a folder for each project. memento sets its form.\nform: 1\n"
FIRST_SUBJECT = "docs: begin the private store"
NAMES_ONE = f"{STORE_FILE} or {STORE_VARIABLE} names one"
NO_STORE = f"this project keeps no journal, and no private store is named; write its path into {STORE_FILE} at the top of the checkout, or into {STORE_VARIABLE}"
STORE_HOMES = {
    EVENTS_KIND: "journal/{date}/events*.md",
    DIGEST_KIND: "journal/{date}/session*.md",
    FAILURE_KIND: "journal/{date}/failures*.md",
    SCRATCH_KIND: "drafts/{date}/",
}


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
    return re.split(r"[/:]", origin.stdout.decode().strip().rstrip("/"))[-1].removesuffix(".git")


def store_schema(project: str) -> Schema:
    """The form memento sets for one project's journal in a private store: the shipped journal kinds, homed in that project's folder."""
    shipped = yaml.safe_load(shipped_default())
    kinds = {kind: {**shipped["kinds"][kind], "home": f"projects/{project}/{home}"} for kind, home in STORE_HOMES.items()}
    return schema_mapping({"kinds": kinds, "events": shipped["events"], "project": {**shipped["project"], "history_start_file": STORE_MARK}})


def private_journal(environment: Environment) -> JournalPlace | None:
    """The journal in the agent's private store, or None where the project keeps its own or no store is named."""
    if environment.private is None or keeps_journal(load_schema(environment.store.root)):
        return None
    return journal_place(environment)


def all_findings(environment: Environment, corpus: Corpus) -> list[Finding]:
    """Every finding over the project, then every finding over its journal in the private store, each of these under the store's path."""
    findings = run_checks(corpus, environment.checks)
    private = private_journal(environment)
    if private is not None:
        findings += [finding._replace(where=f"{private.root}/{finding.where}") for finding in run_checks(private.corpus(), JOURNAL_CHECKS)]
    return findings


def store_state(place: JournalPlace, run_git: GitRunner) -> str:
    """The store's path, what it has not committed, and whether it has a remote."""
    dirty = found_head(run_git, place.root, history_directory(place.schema)).dirty
    state = f"{place.root} ({DIRTY_TREE}{DIRTY_PATH_SEPARATOR.join(dirty)})" if dirty else f"{place.root} ({CLEAN_TREE})"
    return state if git_output(place.root, "remote").strip() else f"{state}; it has no remote, so it is lost with this machine"


def journal_place(environment: Environment) -> JournalPlace:
    """Where this project's journal is written, refused where the project keeps none and no private store is named, or the named path is none."""
    root = environment.store.root
    schema = agreeing_schema(root)
    if keeps_journal(schema):
        return JournalPlace(environment.store, schema, private=False)
    if environment.private is None:
        raise Refusal(NO_STORE)
    if not (environment.private / STORE_MARK).is_file():
        raise Refusal(f"{environment.private} is no private store; 'memento store init {environment.private}' makes one")
    return JournalPlace(Store(root=environment.private, replace_file=environment.store.replace_file), store_schema(project_folder(root)), private=True)


def wanted_span(text: str | None, environment: Environment) -> Span | None:
    """The span a `--span` argument names in the journal, wherever that is written, or None when it was omitted."""

    def journal() -> tuple[Path, Schema]:
        place = journal_place(environment)
        return place.root, place.schema

    return named_span(text, journal)


def begin_store(path: Path) -> None:
    """Make a private store: a new repository holding the mark memento knows it by, committed."""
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
    git_output(path, "add", "--", STORE_MARK)
    committed = git_exit_status(path, "commit", "-q", "-m", FIRST_SUBJECT)
    if committed.returncode != 0:
        raise Refusal(f"the store is made, and git did not commit its first file: {committed.stderr.decode(errors='replace').strip()}")


@store_group.command(
    "init",
    help=(
        "Make a private store at a path: a new git repository with one committed file, memento-store.yaml, by which memento knows it. A project whose schema lists no events, digest and "
        "failure kinds then has its journal in the store, in projects/<the name of the project's remote, else of its folder>/journal/, once .memento-store at the top of its checkout, which git should ignore, or the "
        "MEMENTO_STORE variable holds the path. Give the store a private remote of its own, or it is lost with its machine. Prints the path. Refuses: a path that is a store already, that is not empty, or that lies "
        "inside another repository; a commit git rejects."
    ),
)
def init(path: str = typer.Argument(..., help="Where the store goes, a folder that is absent or empty."), quiet: bool = quiet_option()) -> None:
    """Make a private store."""
    place = Path(path).expanduser()
    with refusals_reported():
        begin_store(place)
    announce(str(place), quiet)
