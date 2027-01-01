"""`memento init`: write a new project's schema and the stub record of every kind, so `memento check` passes once its files are committed."""

import re
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

import typer
import yaml

from memento import Refusal, announce, quiet_option, refusals_reported
from memento.git import git_exit_status, git_output
from memento.schema import AGENT_KINDS, SCHEMA_HOME

PLACEHOLDER_RATIFIED_ON = "@@RATIFIED_ON@@"
PLACEHOLDER_PERSON = "@@PERSON@@"
CHARTER_STUB = """# {name}

@docs/ground-truth.md
@docs/conventions.md
@docs/architecture_log.md
@.claude/memento.yaml

## Condition

Each session opens with no memory of the last. What is written here and in the records is all that carries over.

## Session start

1. Init: `memento:init`. Ground: the condition above.

## Goals

{goal}

## Prime directives

None stated.

## Pointers

- Record map: `.claude/memento-map.md`.
- On need: `docs/capabilities.md` (what the system is and does).
"""
NO_GOAL = "None stated."
UNSAID = "none stated"
NOBODY_NAMED = "The user, the human at the session's keyboard, decides on everything here"
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?!\d)")
STUBS = {
    "docs/ground-truth.md": "# Project Ground Truth\n\nNot yet written: the person who decides on the standing rules authors this file.\n",
    "docs/conventions.md": (
        "# Conventions\n\n## commit & merge\n\n## code\n\n## measuring & quoting\n\n## reviewing & tests\n\n"
        "## writing craft\n\n## delegating agents\n\n## people\n"
    ),
    "docs/architecture_log.md": "# Architecture Log\n",
    "docs/capabilities.md": "# Capabilities\n",
    "docs/orchestration_log/archive/.gitkeep": "",
}
MAP_ROWS = (
    ("CLAUDE.md", "charter", "self", "goals, session start, prime directives, pointers"),
    ("docs/ground-truth.md", "frame", "self", "the problem as given"),
    ("docs/conventions.md", "directive", "self", "how to work: rules with grounds"),
    ("docs/architecture_log.md", "change", "self", "how the system's core changed"),
    (".claude/memento.yaml", "schema", "self", "record kinds, homes, formats, admission"),
    (".claude/memento-map.md", "map", "start", "index of records"),
    ("docs/orchestration_log/history/{date}/events*.md", "events", "start (tail)", "one line per event"),
    ("docs/orchestration_log/history/{date}/session*.md", "digest", "start (close block)", "a span's narrative and close block"),
    ("docs/capabilities.md", "fact", "need", "what the system is and does, dated"),
    ("docs/orchestration_log/history/{date}/failures*.md", "failure", "latent", "diagnosed failures"),
    ("docs/orchestration_log/archive/", "archived", "latent", "out of force, kept"),
    ("docs/orchestration_log/recon/{date}/", "scratch", "latent", "drafts, claims, worker returns"),
)
MAP_STUB_HEAD = "# {name} map\n\n| path | kind | load | purpose |\n|---|---|---|---|\n"


def goal_text(name: str, goal: str | None, ground: str | None, evidence: str | None) -> str:
    """The charter's first goal in a person's words, or the line saying that none is stated; refuse words whose origin is not named."""
    if goal is None:
        if ground is not None or evidence is not None:
            raise Refusal("--goal-ground and --goal-evidence speak of a goal; give the person's words in --goal")
        return NO_GOAL
    if ground is None or ISO_DATE.search(ground) is None:
        raise Refusal("--goal needs --goal-ground: who said it, the day as YYYY-MM-DD, and where the words stand; only the person who decides on the goal states one")
    given = {"--goal": goal, "--goal-ground": ground} | ({} if evidence is None else {"--goal-evidence": evidence})
    for option, text in given.items():
        if not text.strip() or len(text.splitlines()) != 1:
            raise Refusal(f"{option} takes one line that is not empty")
    fields = [f'- object: "{goal.strip()}"', f"- ground: {ground.strip()}", f"- constraints: {UNSAID}."]
    if evidence is not None:
        fields.insert(1, f"- evidence: {evidence.strip()}")
    return "\n".join([f"### Goal 1 · {name} · {'standing' if evidence is None else 'finite'} · active", "", *fields])


def map_stub(name: str, journal: bool) -> str:
    """The map of a fresh project: one row per non-latent record and one pattern row per latent home, the journal's left out where the project keeps none."""
    rows = "".join(f"| {path} | {kind} | {load} | {purpose} |\n" for path, kind, load, purpose in MAP_ROWS if journal or kind not in AGENT_KINDS)
    return MAP_STUB_HEAD.format(name=name) + rows


def project_block(ratified_on: str, main_branch: str, code_roots: list[str], measured_cli: str, commit_type: str, words: int) -> str:
    """The schema's `project:` block, as YAML text."""
    block = {
        "project": {
            "ratified_on": ratified_on,
            "main_branch": main_branch,
            "record_space": "docs/",
            "code_roots": code_roots,
            "history_start_file": SCHEMA_HOME,
            "measured_cli": measured_cli,
            "commit_type": commit_type,
            "commit_subject_words": words,
        }
    }
    return yaml.safe_dump(block, sort_keys=False)


def schema_text(person: str | None, ratified_on: str, project: str) -> str:
    """The scaffold schema with its placeholders filled and the `project:` block appended."""
    template = resources.files("memento").joinpath("scaffold/memento.yaml").read_text()
    filled = template.replace(PLACEHOLDER_RATIFIED_ON, ratified_on).replace(PLACEHOLDER_PERSON, NOBODY_NAMED if person is None else f"{person} decides on everything here")
    return filled + "\n" + project


def without_journal(schema: str) -> str:
    """The scaffold schema for a project whose agents keep their journals in private stores: the journal kinds, their event kinds and what speaks of them left out."""
    kinds = re.sub(rf"(?m)^  (?:{'|'.join(AGENT_KINDS)}):\n(?:    .*\n|\n(?=    ))*\n?", "", schema)
    blocks = re.sub(r"(?m)^(?:events|baseline|ratification):.*\n(?:  .*\n)*\n?", "", kinds)
    return re.sub(r"(?m)^  - history/ holds .*\n| recon/ carries no provenance\.", "", blocks)


def shipped_default() -> str:
    """The text of the plugin's `config/default.yaml`: the scaffold schema with neutral values, generated so the two never differ."""
    project = project_block("2000-01-01", "main", [], "", "docs", 9)
    return schema_text(None, "2000-01-01", project)


def scaffold(root: Path, name: str, person: str | None, ratified_on: str, main_branch: str, code_roots: list[str], measured_cli: str, commit_type: str, words: int, goal: str = NO_GOAL, journal: bool = True) -> list[str]:
    """Write the schema and every stub under root, refusing to touch a path that already exists; return the paths written."""
    schema = schema_text(person, ratified_on, project_block(ratified_on, main_branch, code_roots, measured_cli, commit_type, words))
    files = {
        SCHEMA_HOME: schema if journal else without_journal(schema),
        "CLAUDE.md": CHARTER_STUB.format(name=name, goal=goal),
        ".claude/memento-map.md": map_stub(name, journal),
        **STUBS,
    }
    present = [path for path in files if (root / path).exists()]
    if present:
        raise Refusal(f"init writes nothing over an existing path; present: {', '.join(present)}")
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return list(files)


INIT_HELP = (
    "Write a new project's schema (.claude/memento.yaml, its project: block from the options and git) and the stub record "
    "of every kind, so 'memento check' passes once the files are committed. Reads git (the checkout's top level and branch). Writes the "
    "files and commits nothing. With --goal, the person's words stand in the charter as the first goal; without it the charter says "
    "none is stated, and the pat-down skill has a session wait for one. A project needs no kind but charter, schema and map: where another is of no use, take its block out of the "
    "schema, its row out of the map, and its stub away. Prints one path per file written, and on stderr those that git ignores. Refuses: a path that already exists, naming every one "
    "present, before writing any; a goal without a dated ground; a directory that is not inside a git checkout."
)


def init(
    name: str | None = typer.Option(None, help="The project's name, for the charter's title; the checkout's directory name when omitted."),
    person: str | None = typer.Option(None, "--person", "--owner", help="The handle of the person who decides on everything in this project, as they chose it; the committed schema shows it. Omitted, the schema names nobody and the user decides."),
    ratified_on: str | None = typer.Option(None, help="The day before setup, 'YYYY-MM-DD'; yesterday when omitted, so no date exempts any file."),
    code_root: list[str] = typer.Option([], help="A directory of code the pointer scan reads; repeat for several."),
    measured_cli: str = typer.Option("", help="The CLI file whose commands the measurement stage check reads; empty when the project has none."),
    commit_type: str = typer.Option("docs", help="The type word `memento commit` prefixes."),
    words: int = typer.Option(9, help="The most words a `memento commit` subject may hold."),
    goal: str | None = typer.Option(None, help="The first goal, in the words of the person who decides on it, on one line; written as a quotation."),
    goal_ground: str | None = typer.Option(None, help="Who said it, the day as YYYY-MM-DD, and where the words stand; required with --goal."),
    goal_evidence: str | None = typer.Option(None, help="What shows the goal is reached; makes the goal finite. Without it the goal is standing."),
    journal: bool = typer.Option(True, "--journal/--no-journal", help="Whether the project keeps the journals of its agents. With --no-journal its schema lists no journal kinds, and each agent writes to a private store of its own: 'memento store init'."),
    quiet: bool = quiet_option(),
) -> None:
    """Write a new project's schema and the stub of every record kind, then stop; commit nothing."""
    with refusals_reported():
        top = Path(git_output(Path.cwd(), "rev-parse", "--show-toplevel").strip())
        branch = git_output(top, "branch", "--show-current").strip() or "main"
        day = ratified_on or (date.today() - timedelta(days=1)).isoformat()
        written = scaffold(top, name or top.name, person, day, branch, list(code_root), measured_cli, commit_type, words, goal_text(name or top.name, goal, goal_ground, goal_evidence), journal)
    announce("\n".join(written), quiet)
    ignored = git_exit_status(top, "check-ignore", "--", *written).stdout.decode().splitlines()
    if ignored:
        typer.echo(f"git ignores {', '.join(ignored)}, and 'memento check' fails until they are committed; let them through in .gitignore", err=True)
