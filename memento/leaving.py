"""Take the journal out of a project whose agents keep it in private stores: the schema's journal kinds and the map's rows, every other line left as it stands."""

from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import typer
import yaml

from memento import Environment, Refusal, announce, quiet_option, refusals_reported
from memento.candidate import failure_identities
from memento.findings import normalized, run_checks, schema_mapping
from memento.journal_spans import span_of, span_path
from memento.living import home_of, map_rows
from memento.private import LEFT_FOR_STORES, NAMES_ONE, JournalPlace, drafts_folder, journal_files, store_place
from memento.project import history_directory
from memento.schema import AGENT_KINDS, DIRECTORY_MARK, SCHEMA_HOME, Schema, agreeing_schema, keeps_journal, load_corpus, structure_disagreements

type KeyPath = tuple[str, ...]

LEFT_DRAFTS = "drafts from before the journal went to its agents' private stores"
BY_HAND = f"{SCHEMA_HOME} is written in a form memento does not edit; take the journal out of it by hand, as 'memento store take --help' says"


def key_lines(text: str, wanted: KeyPath) -> tuple[int, int]:
    """The lines a key and its value take in a YAML text, from the key's own line up to the next key's; blank lines and comments right above that next key stay with it."""
    node, lines = yaml.compose(text), text.splitlines()
    end = len(lines)
    for depth, name in enumerate(wanted):
        if not isinstance(node, yaml.MappingNode):
            raise Refusal(BY_HAND)
        starts = [key.start_mark.line for key, _value in node.value]
        place = next(number for number, (key, _value) in enumerate(node.value) if key.value == name)
        end = starts[place + 1] if place + 1 < len(starts) else end
        if depth == len(wanted) - 1:
            break
        node = node.value[place][1]
    while end > starts[place] + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1
    return starts[place], end


def without_keys(text: str, unwanted: Iterable[KeyPath]) -> str:
    """A YAML text without the lines of some keys, one blank line left where two would meet."""
    for path in unwanted:
        start, end = key_lines(text, path)
        lines = text.splitlines(keepends=True)
        if end < len(lines) and not lines[end].strip() and (start == 0 or not lines[start - 1].strip()):
            end += 1
        text = "".join(lines[:start] + lines[end:])
    return text


def with_retired(text: str, entry: dict[str, str]) -> str:
    """A schema's text with one entry more under `retired`."""
    item = [f"  - path: {entry['path']}\n", f"    reason: {entry['reason']}\n"]
    if "retired" not in yaml.safe_load(text):
        return text.rstrip("\n") + "\n\nretired:\n" + "".join(item)
    start, end = key_lines(text, ("retired",))
    lines = text.splitlines(keepends=True)
    if not yaml.safe_load(text)["retired"]:
        return "".join([*lines[:start], "retired:\n", *item, *lines[end:]])
    indent = next(line for line in lines[start + 1 : end] if line.lstrip().startswith("- "))
    shift = " " * (len(indent) - len(indent.lstrip()))
    return "".join([*lines[:end], *(shift + line[2:] for line in item), *lines[end:]])


def schema_without_journal(text: str, schema: Schema, tracked: Iterable[str]) -> tuple[str, list[str]]:
    """The schema's text without its journal and with the old folder retired, the one of the drafts too where git holds files in it, and the kinds taken out; refused where the lines do not say what the schema then means."""
    history = f"{history_directory(schema)}{DIRECTORY_MARK}"
    gone = [kind for kind, spec in schema["kinds"].items() if kind in AGENT_KINDS or spec["home"].startswith(history)]
    meant: dict[str, Any] = yaml.safe_load(text)
    unwanted: list[KeyPath] = [("kinds", kind) for kind in gone]
    unwanted += [path for path in (("events",), ("project", "journal_corrections")) if path[-1] in (meant if len(path) == 1 else meant["project"])]
    entries = [{"path": history, "reason": LEFT_FOR_STORES}]
    drafts = drafts_folder(schema)
    if any(path.startswith(drafts) for path in tracked):
        entries.insert(0, {"path": drafts, "reason": LEFT_DRAFTS})
    for path in unwanted:
        del (meant if len(path) == 1 else meant[path[0]])[path[-1]]
    meant["retired"] = [*(meant.get("retired") or []), *entries]
    new = without_keys(text, unwanted)
    for entry in entries:
        new = with_retired(new, entry)
    try:
        said = yaml.safe_load(new)
    except yaml.YAMLError:
        said = None
    if said != meant:
        raise Refusal(BY_HAND)
    return new, gone


def refuse_journal_left_behind(environment: Environment, schema: Schema, place: JournalPlace, others: bool) -> None:
    """Refuse while a journal file of the project is not in the store, whole from its first line on; with others, a file the store does not hold at all counts as another agent's, once the store holds one of this project."""
    root = environment.store.root
    others = others and (place.root / history_directory(place.schema)).is_dir()
    for kind, file in journal_files(root, schema):
        path = normalized(file.relative_to(root))
        span = span_of(schema, kind, path)
        if span is None:
            continue
        kept = place.root / span_path(place.schema, kind, span)
        if others and not kept.exists():
            continue
        if not kept.is_file() or not kept.read_text(encoding="utf-8").startswith(file.read_text(encoding="utf-8")):
            raise Refusal(f"the private store lacks {path} as it stands here; 'memento store take' copies a journal once, and a line written here since goes into the store by hand; where the file is another agent's, --others passes over it")


def lines_on_old_folders(path: str, text: str, folders: list[str]) -> list[str]:
    """Where a text still names one of the folders the journal and its drafts lay in, as '<path>:<line>', the entry that retires one left out."""
    names = [f"{Path(folder).name}{DIRECTORY_MARK}" for folder in folders]
    return [f"{path}:{number}" for number, line in enumerate(text.splitlines(), 1) if any(name in line for name in names) and not line.lstrip().startswith("- path:")]


def leave_journal(environment: Environment, others: bool = False) -> tuple[list[str], list[str]]:
    """Take the journal out of the project's schema and map, its written files staying where they are, and return the paths changed and the lines that still speak of its folders."""
    schema = agreeing_schema(environment.store.root)
    if not keeps_journal(schema):
        raise Refusal("this project keeps no journal to leave")
    place = store_place(environment, f"no private store is named; {NAMES_ONE}")
    refuse_journal_left_behind(environment, schema, place, others)
    corpus = load_corpus(environment.store.root)
    new, gone = schema_without_journal(corpus.text(SCHEMA_HOME), schema, corpus.tracked)
    map_path = home_of(corpus, "map")
    wanted = schema_mapping(yaml.safe_load(new))
    changes = {SCHEMA_HOME: new}
    if corpus.exists(map_path):
        unmapped = {number for number, _path, kind, _load, _purpose in map_rows(corpus, map_path) if kind in gone}
        changes[map_path] = "".join(line for number, line in enumerate(corpus.text(map_path).splitlines(keepends=True), 1) if number not in unmapped)
    present = set(failure_identities(run_checks(corpus, environment.checks)))
    faults = structure_disagreements(wanted) or [
        f"{path}  {message}" for path, message in failure_identities(run_checks(replace(corpus.substituted(changes), schema=wanted), environment.checks)) if (path, message) not in present
    ]
    if faults:
        raise Refusal(f"without its journal the project would fail: {'; '.join(dict.fromkeys(faults))}")
    with environment.store.transaction() as act:
        for path, text in changes.items():
            act.replace(path, text)
    folders = [history_directory(schema), drafts_folder(schema)]
    return list(changes), [line for path, text in changes.items() for line in lines_on_old_folders(path, text, folders)]


LEAVE_HELP = (
    "Take the journal out of a project whose journal the private store holds: from .claude/memento.yaml the kinds events, digest, failure and scratch, a kind homed in the same folder, the events block and "
    "project.journal_corrections; from the map their rows; and list the old folder under retired, and that of the drafts where git holds files in it. Every other line of the two files stays as it is, and so do the journal's old files. From then on the journal "
    "verbs of everybody who works here write to a store of their own, and whoever has not taken their files yet still can. It changes the schema for everybody who works here, so let them know first; where a person keeps the schema's shape to themselves, run it on their word. Prints the paths changed, the map's only where there is a map, names on stderr the lines of both files that still speak of the old folders, and commits nothing. Refuses: a project that keeps no journal; no "
    "store named; a journal file the store lacks, unless --others says that such files are other agents', or holds in an older state; a schema written in a form memento cannot edit line by line; any FAIL the change would add."
)


def leave(ctx: typer.Context, others: bool = typer.Option(False, "--others", help="Pass over the journal files your store does not hold: they are other agents', who know that the project lets go of them."), quiet: bool = quiet_option()) -> None:
    """Take the journal out of a project's schema and map."""
    with refusals_reported():
        changed, speaking = leave_journal(ctx.obj, others)
    announce("\n".join(changed), quiet)
    if speaking and not quiet:
        typer.echo(f"these lines still speak of the folders the journal lay in; mend by hand what is no longer true: {', '.join(speaking)}", err=True)
