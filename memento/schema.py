"""The schema `.claude/memento.yaml` declares, and what memento knows of it."""

import re
from collections.abc import Collection, Iterator
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

from memento import Refusal
from memento.actor import ACTOR_FORMS, EARLIER_ACTOR_FORMS
from memento.findings import Corpus, Finding, fail, schema_mapping
from memento.git import is_worktree, main_checkout, tracked_files

SCHEMA_HOME = ".claude/memento.yaml"
DATE_PLACEHOLDER = "{date}"
SEGMENT_WILDCARD = "*"
DIRECTORY_MARK = "/"
ISO_DATE_SEGMENT = r"\d{4}-\d{2}-\d{2}"
ANY_SEGMENT_RUN = r"[^/]*"
ANYTHING_BENEATH = r".+"
AMEND_TOGETHER = "amend the module with the schema"
PERSON_STATED = ("person-stated", "owner-stated")
EXACT_HOME_RANK = 0
WILDCARD_HOME_RANK = 1
DIRECTORY_HOME_RANK = 2
OWN_KIND_FIELDS = ("home", "tier", "load", "verification")
PATH_LISTS = ("products", "retired")
SPAN_HOME = re.compile(r"[^*{}]+/\{date\}/[^*{}/]+\*\.md")

KNOWN_KINDS = (
    "charter",
    "frame",
    "directive",
    "change",
    "schema",
    "map",
    "fact",
    "events",
    "digest",
    "failure",
    "scratch",
    "archived",
)

REQUIRED_KINDS = ("charter", "schema", "map")

EventKind = Literal["decision", "discovery", "commitment", "delegation", "receipt", "attenuation"]
EVENTS_KIND = "events"
DIGEST_KIND = "digest"
FAILURE_KIND = "failure"
SCRATCH_KIND = "scratch"
SPAN_KINDS = (EVENTS_KIND, DIGEST_KIND, FAILURE_KIND)
AGENT_KINDS = (*SPAN_KINDS, SCRATCH_KIND)
EVENT_KINDS: tuple[str, ...] = get_args(EventKind)
KNOWN_EVENT_ROUTES = {kind: EVENTS_KIND for kind in EVENT_KINDS} | {
    "span-event": EVENTS_KIND,
    "failure": "failure",
    "change": "change",
}

type Schema = dict[str, Any]


def event_kinds_of(schema: Schema) -> tuple[str, ...]:
    """The kinds `events add` writes under this schema: the shipped ones, then each event kind the schema declares for its own events file."""
    own = [kind for kind, route in schema["events"].items() if route == EVENTS_KIND and kind not in KNOWN_EVENT_ROUTES]
    return (*EVENT_KINDS, *own)


def keeps_journal(schema: Schema) -> bool:
    """Whether the project keeps its journal itself: its schema lists a journal kind; where it lists none, the journal is its agent's own."""
    return any(kind in schema["kinds"] for kind in SPAN_KINDS)


def load_schema(root: Path) -> Schema:
    """The schema as root's `.claude/memento.yaml` declares it."""
    schema_file = root / SCHEMA_HOME
    if not schema_file.is_file():
        raise Refusal(f"{SCHEMA_HOME} not found under {root}; run `memento init` in a new project")
    schema = schema_mapping(yaml.safe_load(schema_file.read_text(encoding="utf-8")))
    refuse_malformed_path_lists(schema)
    return schema


def refuse_malformed_path_lists(schema: Schema) -> None:
    """Refuse a `products` or `retired` that is no list, and each of their entries that names no path."""
    faults = []
    for key in PATH_LISTS:
        entries = schema.get(key, [])
        if not isinstance(entries, list):
            faults.append(f"'{key}:' holds {entries!r}, not a list")
            continue
        faults += [f"'{key}:' entry {number} is {entry!r}" for number, entry in enumerate(entries, 1) if not (isinstance(entry, dict) and isinstance(entry.get("path"), str) and entry["path"])]
    if faults:
        raise Refusal(f"{SCHEMA_HOME} {'; '.join(faults)}; write each entry as '- path: <path>' with a 'reason: <why>' line under it, and a list without entries as []")


def load_corpus(root: Path) -> Corpus:
    """The corpus every check reads: root's schema, its tracked paths, and its working tree, with the main checkout beside it when root is a linked worktree."""
    return Corpus(root=root, schema=load_schema(root), tracked=tracked_files(root), main_root=main_checkout(root) if is_worktree(root) else None)


def structure_disagreements(schema: Schema) -> list[str]:
    """Each place the schema's declared structure differs from the structure memento is built for."""
    declared_kinds = list(schema["kinds"])
    disagreements = []
    journal = keeps_journal(schema)
    needed = (*REQUIRED_KINDS, *AGENT_KINDS) if journal else REQUIRED_KINDS
    missing = [kind for kind in needed if kind not in declared_kinds]
    if missing:
        disagreements.append(f"schema omits the kinds memento is built on: {missing}")
    for kind in declared_kinds:
        lacking = [field for field in OWN_KIND_FIELDS if field not in schema["kinds"][kind]]
        if kind not in KNOWN_KINDS and lacking:
            disagreements.append(f"schema's own kind {kind} lacks {lacking}")
    return disagreements + journal_disagreements(schema) if journal else disagreements


def journal_disagreements(schema: Schema) -> list[str]:
    """Each place the structure of a journal the project keeps differs from the structure memento is built for."""
    disagreements = []
    declared_actors = list(schema["kinds"].get(EVENTS_KIND, {}).get("actors", []))
    declared_routes = dict(schema.get("events", {}))
    if {kind: route for kind, route in declared_routes.items() if kind in KNOWN_EVENT_ROUTES} != KNOWN_EVENT_ROUTES:
        disagreements.append(f"schema declares events {declared_routes}; memento knows {KNOWN_EVENT_ROUTES}")
    misrouted = {kind: route for kind, route in declared_routes.items() if kind not in KNOWN_EVENT_ROUTES and route != EVENTS_KIND}
    if misrouted:
        disagreements.append(f"schema routes its own event kinds {misrouted} elsewhere than to {EVENTS_KIND}")
    if declared_actors not in (list(ACTOR_FORMS), list(EARLIER_ACTOR_FORMS)):
        disagreements.append(f"schema declares events actors {declared_actors}; memento knows {list(ACTOR_FORMS)}")
    return disagreements + span_home_disagreements(schema)


def span_home_disagreements(schema: Schema) -> list[str]:
    """Each span kind whose home leaves no slot for a span's suffix: a home ending `{date}/<name>*.md`."""
    homes = {kind: schema["kinds"].get(kind, {}).get("home", "") for kind in SPAN_KINDS}
    return [
        f"schema declares {kind} home {home}; memento knows homes ending '{DATE_PLACEHOLDER}/<name>{SEGMENT_WILDCARD}.md', the '{SEGMENT_WILDCARD}' standing for a span's suffix"
        for kind, home in homes.items()
        if kind in schema["kinds"] and not SPAN_HOME.fullmatch(home)
    ]


def agreeing_schema(root: Path) -> Schema:
    """The schema at root, refused when its structure disagrees with memento's."""
    schema = load_schema(root)
    disagreements = structure_disagreements(schema)
    if disagreements:
        raise Refusal("; ".join(disagreements) + f"; {AMEND_TOGETHER}")
    return schema


def person_only_kinds(schema: Schema) -> list[str]:
    """The kinds the schema marks as stated by a person, which memento never writes."""
    return [kind for kind, spec in schema["kinds"].items() if spec.get("verification") in PERSON_STATED]


def person_only_group_disagreements(schema: Schema, registered_groups: Collection[str]) -> list[str]:
    """Each kind left to a person for which memento registers a command group."""
    return [
        f"schema marks {kind} {schema['kinds'][kind]['verification']}; memento registers a '{kind}' group"
        for kind in person_only_kinds(schema)
        if kind in registered_groups
    ]


def check_structure(corpus: Corpus, registered_groups: Collection[str]) -> Iterator[Finding]:
    """Fail the schema wherever its declared structure differs from memento's, or a kind left to a person has a group."""
    disagreements = structure_disagreements(corpus.schema) + person_only_group_disagreements(corpus.schema, registered_groups)
    for disagreement in disagreements:
        yield fail(SCHEMA_HOME, f"{disagreement}; {AMEND_TOGETHER}")


def home_pattern(home: str) -> re.Pattern[str]:
    """The paths a home covers, by the schema's home grammar."""
    pieces = re.split(rf"({re.escape(DATE_PLACEHOLDER)}|{re.escape(SEGMENT_WILDCARD)})", home)
    translated = {DATE_PLACEHOLDER: ISO_DATE_SEGMENT, SEGMENT_WILDCARD: ANY_SEGMENT_RUN}
    pattern = "".join(translated.get(piece, re.escape(piece)) for piece in pieces)
    return re.compile(pattern + ANYTHING_BENEATH if home.endswith(DIRECTORY_MARK) else pattern)


def home_precedence(home: str) -> int:
    """A home's rank in resolution: an exact path first, then a wildcard, then a bare directory."""
    if home.endswith(DIRECTORY_MARK):
        return DIRECTORY_HOME_RANK
    if DATE_PLACEHOLDER in home or SEGMENT_WILDCARD in home:
        return WILDCARD_HOME_RANK
    return EXACT_HOME_RANK


def kind_for(schema: Schema, path: str) -> str | None:
    """The kind whose home covers a project-relative path, or None when no home does."""
    covering = [kind for kind, spec in schema["kinds"].items() if home_pattern(spec["home"]).fullmatch(path)]
    return min(covering, key=lambda kind: home_precedence(schema["kinds"][kind]["home"]), default=None)


def events_home(schema: Schema) -> str:
    """The home the schema gives the events kind."""
    return schema["kinds"][EVENTS_KIND]["home"]
