"""The project's records: every read and write of a record goes through this package."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import typer
from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from pathlib import Path

    from memento.findings import Check
    from memento.git import GitRunner
    from memento.store import Store

REFUSED_EXIT_CODE = 1
KEEPER_LINE = "if this refusal is wrong, tell memento--steward: the command and this message are enough"
QUIET_HELP = "Print nothing on success; a refusal still prints on stderr and exits 1."


class Refusal(Exception):
    """A verb declining its input or the world's state before anything lands."""


@dataclass(frozen=True)
class Environment:
    """What a command receives from the composition root: the record store, the clock, the record checks, the git runner, this session's model when the machine knows it, and the path of this agent's private store when one is named."""

    store: Store
    now: Callable[[], datetime]
    checks: tuple[Check, ...]
    run_git: GitRunner
    model: Callable[[], str | None] = lambda: None
    private: Path | None = None


def report_refusal(message: str) -> None:
    """Print a refusal on stderr, and under it the line that says whom to tell when it is wrong."""
    typer.echo(f"refused: {message}\n{KEEPER_LINE}", err=True)


@contextmanager
def refusals_reported() -> Iterator[None]:
    """Turn a refusal, or a schema key the schema lacks, into its message on stderr and exit status 1."""
    from memento.findings import SchemaKeyError  # noqa: PLC0415 -- findings imports this package
    from memento.schema import KNOWN_KINDS, SCHEMA_HOME  # noqa: PLC0415 -- schema imports this package

    try:
        yield
    except Refusal as refusal:
        report_refusal(str(refusal))
        raise typer.Exit(REFUSED_EXIT_CODE) from refusal
    except SchemaKeyError as missing:
        kind = missing.args[0]
        if kind in KNOWN_KINDS:
            report_refusal(f"{SCHEMA_HOME} lists no kind '{kind}', so this project keeps no such record; to begin one, add the kind there, as the plugin's config/default.yaml shows it, its row in the map, and its file")
        else:
            report_refusal(f"the schema does not declare the key {missing}; run `memento check` to see what it lacks")
        raise typer.Exit(REFUSED_EXIT_CODE) from missing
    except FileNotFoundError as absent:
        report_refusal(f"{absent.filename} does not exist, and this verb reads it; run `memento check` to see what else is absent")
        raise typer.Exit(REFUSED_EXIT_CODE) from absent


def construct[Model: BaseModel](model: type[Model], **fields: object) -> Model:
    """A model built from its fields, its first validation failure raised as a refusal."""
    try:
        return model(**fields)
    except ValidationError as invalid:
        first = invalid.errors()[0]
        raise Refusal(str(first.get("ctx", {}).get("error", first["msg"]))) from invalid


def known_name(owner: str, noun: str, name: str, known: Sequence[str]) -> str:
    """The name, refused when the record's model does not have it, the refusal naming the ones it has."""
    if name not in known:
        raise Refusal(f"'{name}' is not a {owner} {noun}; the {noun}s are: {', '.join(known)}")
    return name


def quiet_option() -> bool:
    """The `--quiet` option every write verb takes."""
    return typer.Option(False, "--quiet", help=QUIET_HELP)


def announce(text: str, quiet: bool) -> None:
    """Print a write verb's result on stdout unless the verb ran quiet."""
    if not quiet:
        typer.echo(text)
