"""An agent's own rules: a rule goes from the project into the agent's private store, and back into the project, written anew."""

from pathlib import Path

import typer

from memento import Environment, Refusal, announce, quiet_option, refusals_reported
from memento.candidate import refuse_new_failures
from memento.living import BLOCK_SEPARATOR, RULE_HEADER_LINE, block_span, directive_add, directive_corpus, directive_drop, directive_input, next_marker_after
from memento.private import NAMES_ONE, JournalPlace, store_place

RULES_PAGE = "rules.md"
NO_STORE_NAMED = f"no private store is named; {NAMES_ONE}"


def own_page(place: JournalPlace, kind: str) -> str:
    """The page of an agent's own rules: among the pages that go with it everywhere, or among its notes on this project."""
    return f"{place.schema['kinds'][kind]['home']}{RULES_PAGE}"


def page_text(place: JournalPlace, path: str) -> str:
    """The text of a page in the store, empty where none stands."""
    page = place.root / path
    return page.read_text(encoding="utf-8") if page.is_file() else ""


def page_holding(place: JournalPlace, rule_id: str) -> str | None:
    """The page of the agent's own rules that holds a rule, or None."""
    return next((path for path in (own_page(place, "notes"), own_page(place, "own")) if any(match["id"] == rule_id for match in RULE_HEADER_LINE.finditer(page_text(place, path)))), None)


def replace_page(place: JournalPlace, path: str, text: str) -> None:
    """Write one page of the store whole."""
    with place.store.transaction() as act:
        act.replace(path, text)


def keep_rule(environment: Environment, rule_id: str, everywhere: bool) -> str:
    """Move a rule from the project's directive record into the agent's own rules, its lines unchanged, and return the page's path."""
    place = store_place(environment, NO_STORE_NAMED)
    corpus, record, _width, _shape = directive_corpus(environment)
    text = corpus.text(record)
    start, end = block_span(text, rule_id, record)
    held = page_holding(place, rule_id)
    if held is not None:
        raise Refusal(f"rule '{rule_id}' stands in {held} already; drop one of the two by hand")
    path = own_page(place, "own" if everywhere else "notes")
    before = page_text(place, path)
    refuse_new_failures(environment, {record: text[:start] + text[end:]})
    replace_page(place, path, (before.rstrip("\n") + BLOCK_SEPARATOR if before.strip() else "") + text[start:end].strip("\n") + "\n")
    directive_drop(environment, rule_id)
    return path


def share_rule(environment: Environment, rule_path: str) -> tuple[str, str]:
    """Add a rule file's rule to the project's directive record and take the agent's own rule of that id out of its store."""
    place = store_place(environment, NO_STORE_NAMED)
    _corpus, _record, _width, shape = directive_corpus(environment)
    rule_id, _heading, _rule = directive_input(rule_path, shape)
    path = page_holding(place, rule_id)
    if path is None:
        raise Refusal(f"no rule '{rule_id}' of your own stands in the store; 'memento directive add' writes a rule that is new")
    record, rule_id = directive_add(environment, rule_path)
    text = page_text(place, path)
    start = next(match.start() for match in RULE_HEADER_LINE.finditer(text) if match["id"] == rule_id)
    replace_page(place, path, text[:start] + text[next_marker_after(text, start) :])
    return record, rule_id


KEEP_HELP = (
    "Take a rule that binds you alone out of the project and into your private store, its lines unchanged: into projects/<name>/notes/rules.md, or with --everywhere into own/rules.md, which goes with you into "
    "every project. The pat-down names both pages to be read. Prints '<page in the store>: <id>'. Refuses: no store named; the id does not exist; the rule is cited as a directive rule in a record or in tracked "
    "code; a rule of that id stands in your store already."
)


def keep(
    ctx: typer.Context,
    rule_id: str = typer.Argument(..., help="The rule's id in the project."),
    everywhere: bool = typer.Option(False, "--everywhere", help="The rule holds for you in every project, and not in this one alone."),
    quiet: bool = quiet_option(),
) -> None:
    """Move a rule from the project into the agent's own rules."""
    with refusals_reported():
        path = keep_rule(ctx.obj, rule_id, everywhere)
    announce(f"{path}: {rule_id}", quiet)


SHARE_HELP = (
    "Make a rule of your own the project's, once it should bind everybody who works on it: write it anew in a block-form YAML file, as for 'directive add', with its reason and without yourself, under the id it has "
    "in your store. The rule is added to the directive record, and your own one of that id is taken out of the store. Prints '<directive home>: <id>'. Refuses: no store named; no rule of that id in your store; "
    "any refusal 'directive add' names."
)


def share(ctx: typer.Context, rule: Path = typer.Argument(..., help="The rule.yaml file."), quiet: bool = quiet_option()) -> None:
    """Move a rule of the agent's own into the project, written anew."""
    with refusals_reported():
        record, rule_id = share_rule(ctx.obj, str(rule))
    announce(f"{record}: {rule_id}", quiet)
