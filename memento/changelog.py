"""The change log: entries appended oldest first, and the fact record's pointers into it."""

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

import typer
import yaml

from memento import Environment, Refusal, announce, known_name, quiet_option, refusals_reported
from memento.candidate import refuse_new_failures
from memento.findings import DATE, FAIL, Corpus, Finding, fail, split_entries, where_kept
from memento.git import git_exit_status, git_output
from memento.pointers import home_of
from memento.project import (
    change_log_archive_path,
    change_log_mention,
    change_log_pointer,
    change_log_pointer_form,
    project_of,
)
from memento.schema import SCHEMA_HOME, Schema, agreeing_schema, load_corpus
from memento.shapes import Shape

change_group = typer.Typer(no_args_is_help=True, help="The change log: add an entry, supersede one, set one of its fields, repair one that fails the check, age the oldest out.")

ENTRY_HEADER = re.compile(rf"^## (?P<start>{DATE})(?: → (?P<end>{DATE}))? — (?P<title>\S.*)$")
FIELD_LABEL = re.compile(r"^(?P<label>[A-Z][A-Z →-]*[A-Z]):(?P<pad> *)")
KIND_FIELD = "KIND"
SUPERSEDED_BY_FIELD = "SUPERSEDED-BY"
UNCAPPED_BY_DEFAULT = "INVALIDATES"
ENTRY_DATE = re.compile(rf"(?m)^## ({DATE})")
ENTRY_DATE_FIELD = re.compile(rf"(?m)^\w+: (?P<text>{DATE})$")

START_KEY, END_KEY, TITLE_KEY, MERGED_KEY = "start", "end", "title", "merged"
FRAME_KEYS = (START_KEY, END_KEY, TITLE_KEY, MERGED_KEY)
MERGED_OPTIONAL = "optional"
MERGED_REQUIRED = "required"
CANONICAL_LEADING_BLANK_LINES = 0
CANONICAL_TRAILING_BLANK_LINES = 1
CANONICAL_FINAL_TRAILING_BLANK_LINES = 0


class EntryShapeError(Refusal):
    """A change-log entry whose shape does not fit the schema, naming its body offset and what is wrong."""

    def __init__(self, offset: int, message: str) -> None:
        """Carry the body offset a shape problem was found at, and the message describing it."""
        super().__init__(message)
        self.offset = offset
        self.message = message


@dataclass(frozen=True)
class ChangeEntry:
    """One `## ` entry of the change log: its header, its fields by label in the schema's order, and the blank lines framing it."""

    start: date
    end: date | None
    title: str
    fields: Mapping[str, str]
    leading_blank_lines: int
    trailing_blank_lines: int

    def header_text(self) -> str:
        """The `## ...` header line this entry renders."""
        span = f"{self.start.isoformat()} → {self.end.isoformat()}" if self.end else self.start.isoformat()
        return f"## {span} — {self.title}"

    def render(self, *, width: int) -> str:
        """The exact text this entry occupies in the change log, header through its trailing blank lines."""
        lines = [self.header_text(), *([""] * self.leading_blank_lines)]
        for label, value in self.fields.items():
            value_lines = value.split("\n")
            lines.append(f"{label}:".ljust(width) + value_lines[0])
            lines += [line if not line else " " * width + line for line in value_lines[1:]]
        lines += [""] * self.trailing_blank_lines
        return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class ChangeShape:
    """The fields the schema's change kind declares and what each may hold: the label width, the one-line fields, the fields outside the word cap, KIND's values, and whether an entry must name its merged commit."""

    fields: Shape
    width: int
    one_line: tuple[str, ...]
    uncapped: tuple[str, ...]
    kind_values: tuple[str, ...]
    word_cap: int
    merged: str

    def key_labels(self) -> dict[str, str]:
        """Each field's label by the key an entry file gives it under."""
        return {field_key(label): label for label in self.fields.names}

    def ordered(self, fields: Mapping[str, str]) -> dict[str, str]:
        """Field values put in the schema's order."""
        return {label: fields[label] for label in self.fields.names if label in fields}

    def unsoundness(self) -> str | None:
        """Why the declared fields cannot shape an entry, or None."""
        problem = self.fields.unsoundness(self.width - 1)
        if problem:
            return problem
        misspelled = [label for label in self.fields.names if not FIELD_LABEL.fullmatch(f"{label}:")]
        if misspelled:
            return f"declares {', '.join(misspelled)}; a field is capital letters, with spaces, hyphens or → between them"
        keys = [field_key(label) for label in self.fields.names]
        if len({*keys, *FRAME_KEYS}) != len(keys) + len(FRAME_KEYS):
            return f"declares fields an entry file cannot tell apart by key: {', '.join(keys)}; {', '.join(FRAME_KEYS)} are the entry's own"
        strange = [label for label in (*self.one_line, *self.uncapped) if label not in self.fields.names]
        if strange:
            return f"names {', '.join(strange)} in one_line_fields or uncapped_fields, which it does not declare"
        if self.merged not in (MERGED_REQUIRED, MERGED_OPTIONAL):
            return f"says merged: {self.merged}, neither {MERGED_REQUIRED} nor {MERGED_OPTIONAL}"
        return None


def field_key(label: str) -> str:
    """The key an entry file gives a field under: its label lowercased, every run of other characters an underscore."""
    return re.sub(r"[^a-z]+", "_", label.lower())


def change_shape(spec: Mapping[str, Any]) -> ChangeShape:
    """The entry shape the schema's change kind declares; uncapped_fields defaults to INVALIDATES where that field stands, merged to required."""
    names = tuple(spec["fields"])
    default_uncapped = [label for label in names if label == UNCAPPED_BY_DEFAULT]
    return ChangeShape(
        fields=Shape("field", "change", names, tuple(spec["required_fields"])),
        width=spec["label_width"],
        one_line=tuple(spec.get("one_line_fields", ())),
        uncapped=tuple(spec.get("uncapped_fields", default_uncapped)),
        kind_values=tuple(spec["kind_values"]) if KIND_FIELD in names else (),
        word_cap=spec["word_cap"],
        merged=spec.get("merged", MERGED_REQUIRED),
    )


def count_words(text: str) -> int:
    """The whitespace-separated word count of a text, its embedded line breaks folded to spaces."""
    return len(text.replace("\n", " ").split())


def entry_problems(shape: ChangeShape, header_words: int, fields: Mapping[str, str]) -> list[str]:
    """Everything the schema refuses in an entry's fields: a missing required one, a KIND outside its values, a one-line field spanning lines, too many words."""
    problems = []
    missing = shape.fields.missing(fields)
    if missing:
        problems.append(f"missing required field(s): {', '.join(missing)}")
    if KIND_FIELD in fields and fields[KIND_FIELD] not in shape.kind_values:
        problems.append(f"{KIND_FIELD} '{fields[KIND_FIELD]}' is not one of {list(shape.kind_values)}")
    for label in shape.one_line:
        if "\n" in fields.get(label, ""):
            problems.append(f"{label} spans {fields[label].count(chr(10)) + 1} lines; it takes one")
    words = header_words + sum(count_words(value) for label, value in fields.items() if label not in shape.uncapped)
    if words > shape.word_cap:
        outside = f" outside {', '.join(shape.uncapped)}" if shape.uncapped else ""
        problems.append(f"{words} words{outside}, over {shape.word_cap}")
    return problems


def calendar_date(text: str) -> date:
    """The date a YYYY-MM-DD text names, refusing one that is not a calendar date."""
    try:
        return date.fromisoformat(text)
    except ValueError as invalid:
        raise EntryShapeError(0, f"{text} is not a calendar date") from invalid


def parse_entry_text(header: str, body: Sequence[str], shape: ChangeShape) -> ChangeEntry:
    """Build a ChangeEntry from one `## ` entry's header and body lines, raising EntryShapeError on any shape violation."""
    heading = ENTRY_HEADER.match(header)
    if not heading:
        raise EntryShapeError(0, "header is not '## YYYY-MM-DD — Title' or '## YYYY-MM-DD → YYYY-MM-DD — Title'")
    width, names = shape.width, shape.fields.names
    current: str | None = None
    blocks: dict[str, list[str]] = {}
    pending_blanks = 0
    leading_blank_lines = 0
    for offset, line in enumerate(body, 1):
        if not line.strip():
            pending_blanks += 1
            continue
        label = FIELD_LABEL.match(line)
        if label and label["label"] in names:
            name = label["label"]
            if len(name) + 1 + len(label["pad"]) != width:
                raise EntryShapeError(offset, f"{name} label is not padded to column {width}")
            if name in blocks:
                raise EntryShapeError(offset, f"{name} appears twice")
            if current is None:
                leading_blank_lines = pending_blanks
            elif pending_blanks:
                raise EntryShapeError(offset, f"a blank line separates {current} from {name}")
            pending_blanks = 0
            blocks[name] = [line[width:]]
            current = name
        elif label and label["pad"]:
            raise EntryShapeError(offset, f"unknown field {label['label']}")
        elif current is None:
            raise EntryShapeError(offset, "text before the first field")
        else:
            if not line.startswith(" " * width):
                raise EntryShapeError(offset, f"continuation not indented to column {width}")
            blocks[current] += [""] * pending_blanks + [line[width:]]
            pending_blanks = 0
    fields = {name: "\n".join(lines) for name, lines in blocks.items()}
    problems = entry_problems(shape, len(header.split()), fields)
    if list(fields) != list(shape.ordered(fields)):
        problems.append(f"fields out of order: {' / '.join(fields)}")
    if problems:
        raise EntryShapeError(0, "; ".join(problems))
    return ChangeEntry(
        start=calendar_date(heading["start"]),
        end=calendar_date(heading["end"]) if heading["end"] else None,
        title=heading["title"],
        fields=fields,
        leading_blank_lines=leading_blank_lines,
        trailing_blank_lines=pending_blanks,
    )


def split_log(text: str) -> tuple[str, list[str]]:
    """A change log's text before its first entry, and each entry's raw text, cut where findings.split_entries cuts."""
    lines = text.splitlines(keepends=True)
    starts = [number - 1 for number, _header, _body in split_entries(text)]
    if not starts:
        return text, []
    bounds = [*starts, len(lines)]
    return "".join(lines[: starts[0]]), ["".join(lines[begin:end]) for begin, end in zip(bounds, bounds[1:])]


def header_line(raw: str) -> str:
    """The first line of a raw entry, its `## ` header as written."""
    return raw.splitlines()[0]


def entry_header(raw: str) -> re.Match[str] | None:
    """The shape match of a raw entry's header line, or None when that line is not a change-log header."""
    return ENTRY_HEADER.match(header_line(raw))


def parse_raw_entry(raw: str, shape: ChangeShape) -> ChangeEntry:
    """The ChangeEntry one raw entry holds, raising EntryShapeError on any shape violation."""
    header, *body = raw.splitlines()
    return parse_entry_text(header, body, shape)


def matching_index(raws: Sequence[str], target: date, title_prefix: str) -> int:
    """The index of the one raw entry dated target whose title starts with title_prefix, refusing on zero or several."""
    matches = [
        index
        for index, raw in enumerate(raws)
        if (shape := entry_header(raw)) and shape["start"] == target.isoformat() and shape["title"].startswith(title_prefix)
    ]
    if not matches:
        raise Refusal(f"no entry dated {target.isoformat()} with title starting '{title_prefix}'")
    if len(matches) > 1:
        raise Refusal(f"{len(matches)} entries dated {target.isoformat()} with title starting '{title_prefix}'; name one")
    return matches[0]


def estimate_tokens(text: str, tokens_per_word: float) -> int:
    """The schema's token estimate for a text: its word count times tokens-per-word, rounded."""
    return round(len(text.split()) * tokens_per_word)


def refuse_entry_shape(entry: ChangeEntry, shape: ChangeShape) -> None:
    """Refuse an entry whose fields break the schema's change shape, naming every break."""
    problems = entry_problems(shape, len(entry.header_text().split()), entry.fields)
    if problems:
        raise Refusal("; ".join(problems))


def refuse_future_date(label: str, value: date | None, today: date) -> None:
    """Refuse a date field standing after today."""
    if value is not None and value > today:
        raise Refusal(f"{label} {value.isoformat()} is after today ({today.isoformat()})")


def main_branches(root: Path, main_branch: str) -> list[str]:
    """The refs a merge may stand on: the local main branch, then each remote's copy of it as last fetched."""
    return [main_branch, *git_output(root, "for-each-ref", "--format=%(refname)", f"refs/remotes/*/{main_branch}").splitlines()]


def refuse_unmerged_sha(root: Path, schema: Schema, sha: str) -> None:
    """Refuse a `merged` sha that git knows as an ancestor of neither the project's main branch nor a remote's copy of it."""
    main_branch = project_of(schema).main_branch
    if not any(git_exit_status(root, "merge-base", "--is-ancestor", sha, branch).returncode == 0 for branch in main_branches(root, main_branch)):
        raise Refusal(f"{sha} is not on {main_branch}; an entry is written after its change is merged")


def change_spec(environment: Environment) -> tuple[Path, Schema, str, ChangeShape]:
    """The root, the schema, the change log's home, and the entry shape its kind declares, refusing one that cannot shape an entry."""
    root = environment.store.root
    schema = agreeing_schema(root)
    spec = schema["kinds"]["change"]
    shape = change_shape(spec)
    unsound = shape.unsoundness()
    if unsound:
        raise Refusal(f"the schema's change kind {unsound}")
    return root, schema, spec["home"], shape


def with_closing_seam(entry: ChangeEntry) -> ChangeEntry:
    """The entry with the one blank line that stands between entries, now that it is no longer the log's last."""
    if entry.trailing_blank_lines:
        return entry
    return replace(entry, trailing_blank_lines=CANONICAL_TRAILING_BLANK_LINES)


def read_entry_yaml(entry_path: Path) -> dict[str, Any]:
    """The mapping an entry file holds, refusing a file that does not read, decode, parse, or hold a mapping with text keys."""
    try:
        text = entry_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as invalid:
        raise Refusal(f"{entry_path.name} is not UTF-8 text") from invalid
    except OSError as invalid:
        raise Refusal(f"{entry_path.name} does not read: {invalid.strerror}") from invalid
    try:
        raw = yaml.safe_load(text)
    except ValueError as invalid:
        for field in ENTRY_DATE_FIELD.finditer(text):
            calendar_date(field["text"])
        raise Refusal(f"{entry_path.name} does not parse: {invalid}") from invalid
    except yaml.YAMLError as invalid:
        raise Refusal(f"{entry_path.name} is not valid YAML: {invalid}") from invalid
    except RecursionError as invalid:
        raise Refusal(f"{entry_path.name} is nested too deeply to parse") from invalid
    if not isinstance(raw, dict):
        raise Refusal(f"{entry_path.name} is not a mapping")
    if not all(isinstance(key, str) for key in raw):
        raise Refusal(f"{entry_path.name} has a key that is not text")
    return raw


def date_problem(key: str, value: object) -> str | None:
    """Why an entry file's start or end is no date, or None when it is one."""
    if isinstance(value, str):
        try:
            calendar_date(value)
        except EntryShapeError as error:
            return error.message
        return f"{key} {value} is quoted; write it unquoted as a YAML date"
    if not isinstance(value, date) or isinstance(value, datetime):
        return f"{key} is not a YAML date, YYYY-MM-DD"
    return None


def field_text(value: object) -> str | None:
    """The text an entry file gives a field, a list of lines joined and closing line breaks dropped, or None when it is neither text nor lines."""
    if isinstance(value, list) and all(isinstance(line, str) for line in value):
        value = "\n".join(value)
    return value.rstrip("\n") if isinstance(value, str) else None


def input_problems(raw: Mapping[str, Any], shape: ChangeShape) -> list[str]:
    """Everything wrong with an entry file's keys and values, before the entry they build is weighed."""
    labels = shape.key_labels()
    problems = [START_KEY + " is missing"] if raw.get(START_KEY) is None else []
    dates = [date_problem(key, raw[key]) for key in (START_KEY, END_KEY) if raw.get(key) is not None]
    problems = [*(problem for problem in dates if problem), *problems]
    title = raw.get(TITLE_KEY)
    if not isinstance(title, str) or not title.strip() or title.splitlines() != [title]:
        problems.append(f"{TITLE_KEY} is not one line of text")
    if raw.get(MERGED_KEY) is None and shape.merged == MERGED_REQUIRED:
        problems.append(f"{MERGED_KEY} is missing: the sha on the main branch that holds the change (a schema whose change kind says 'merged: {MERGED_OPTIONAL}' takes an entry without one)")
    elif raw.get(MERGED_KEY) is not None and not isinstance(raw[MERGED_KEY], str):
        problems.append(f"{MERGED_KEY} is not one sha as text; quote a sha of digits alone")
    unknown = [key for key in raw if key not in labels and key not in FRAME_KEYS]
    if unknown:
        problems.append(f"{', '.join(unknown)} is no key of an entry; the keys are: {', '.join((*FRAME_KEYS, *labels))}")
    for key, label in labels.items():
        if raw.get(key) is None:
            if label in shape.fields.required:
                problems.append(f"{key} is missing")
            continue
        text = field_text(raw[key])
        if text is None:
            problems.append(f"{key} is neither text nor a list of lines")
        elif not text.strip():
            problems.append(f"{key} is empty")
    return problems


def entry_of_file(raw: Mapping[str, Any], shape: ChangeShape) -> ChangeEntry:
    """The canonically formatted entry an entry file describes, no blank line around it, refused naming every problem its keys and values hold."""
    problems = input_problems(raw, shape)
    if problems:
        raise Refusal("; ".join(problems))
    return ChangeEntry(
        start=raw[START_KEY],
        end=raw.get(END_KEY),
        title=raw[TITLE_KEY],
        fields={label: text for key, label in shape.key_labels().items() if (text := field_text(raw.get(key))) is not None},
        leading_blank_lines=CANONICAL_LEADING_BLANK_LINES,
        trailing_blank_lines=CANONICAL_FINAL_TRAILING_BLANK_LINES,
    )


def refuse_unproven_merge(root: Path, schema: Schema, raw: Mapping[str, Any]) -> None:
    """Refuse an entry file whose merged sha, when it names one, is not on the project's main branch."""
    if raw.get(MERGED_KEY) is not None:
        refuse_unmerged_sha(root, schema, raw[MERGED_KEY])


def replaced(raws: Sequence[str], index: int, text: str) -> str:
    """The raw entries with the one at index replaced by text, joined back into a log body."""
    return "".join([*raws[:index], text, *raws[index + 1 :]])


def pending_entry(environment: Environment, entry_path: Path) -> ChangeEntry:
    """The entry entry_path's YAML builds, refused on every ground 'change add' refuses it before the candidate check."""
    root, schema, _path, shape = change_spec(environment)
    raw = read_entry_yaml(entry_path)
    if shape.key_labels().get(field_key(SUPERSEDED_BY_FIELD)) and raw.get(field_key(SUPERSEDED_BY_FIELD)) is not None:
        raise Refusal(f"{field_key(SUPERSEDED_BY_FIELD)} is written by 'memento change supersede', once a later entry stands")
    entry = entry_of_file(raw, shape)
    refuse_entry_shape(entry, shape)
    today = environment.now().date()
    refuse_future_date(START_KEY, entry.start, today)
    refuse_future_date(END_KEY, entry.end, today)
    refuse_unproven_merge(root, schema, raw)
    return entry


def place_by_start(raws: Sequence[str], start: date) -> int:
    """Where an entry starting at start goes in a log that runs oldest start first: after the last entry starting no later."""
    place = len(raws)
    while place:
        heading = entry_header(raws[place - 1])
        if heading is None:
            raise Refusal(f"'{header_line(raws[place - 1])}' is not a change-log header; 'memento change repair' replaces the entry")
        if calendar_date(heading["start"]) <= start:
            return place
        place -= 1
    return place


def append_entry(environment: Environment, entry_path: Path) -> str:
    """Validate one new entry built from entry_path's YAML and land it in the change log at its start date's place, the end for the newest, returning the log's path."""
    root, _schema, path, shape = change_spec(environment)
    prefix, raws = split_log((root / path).read_text(encoding="utf-8"))
    entry = pending_entry(environment, entry_path)
    place = place_by_start(raws, entry.start)
    if place < len(raws):
        entry = with_closing_seam(entry)
    before = list(raws[:place])
    if not raws:
        prefix = prefix.rstrip("\n") + "\n\n"
    if before:
        before[-1] = with_closing_seam(parse_raw_entry(before[-1], shape)).render(width=shape.width)
    new_text = "".join([prefix, *before, entry.render(width=shape.width), *raws[place:]])
    with environment.store.transaction() as act:
        refuse_new_failures(environment, {path: new_text})
        act.replace(path, new_text)
    return path


def supersede_entry(environment: Environment, target_date_text: str, title_prefix: str, by: str) -> str:
    """Add SUPERSEDED-BY to the one matching entry, or append `by` as its new line, returning the change log's path."""
    root, _schema, path, shape = change_spec(environment)
    known_name("change", "field", SUPERSEDED_BY_FIELD, shape.fields.names)
    target = calendar_date(target_date_text)
    prefix, raws = split_log((root / path).read_text(encoding="utf-8"))
    index = matching_index(raws, target, title_prefix)
    entry = parse_raw_entry(raws[index], shape)
    standing = entry.fields.get(SUPERSEDED_BY_FIELD)
    superseded_by = by if standing is None else f"{standing}\n{by}"
    updated = replace(entry, fields=shape.ordered({**entry.fields, SUPERSEDED_BY_FIELD: superseded_by}))
    refuse_entry_shape(updated, shape)
    new_text = prefix + replaced(raws, index, updated.render(width=shape.width))
    with environment.store.transaction() as act:
        refuse_new_failures(environment, {path: new_text})
        act.replace(path, new_text)
    return path


def appended_archive(standing: str, moved: str) -> str:
    """An archive file's text with further entries after the ones it holds, one blank line between."""
    return f"{standing.rstrip()}\n\n{moved}" if standing.strip() else moved


def age_out(environment: Environment, entry_path: Path | None = None) -> str:
    """Move the oldest whole entries out of the change log until it, with the pending entry at entry_path when given, is under budget, returning the archive path they went to."""
    root, schema, path, shape = change_spec(environment)
    per_word, budget = schema["token_estimate"]["tokens_per_word"], schema["kinds"]["change"]["budget_tokens"]
    current_text = (root / path).read_text(encoding="utf-8")
    prefix, raws = split_log(current_text)
    pending = "" if entry_path is None else pending_entry(environment, entry_path).render(width=shape.width)
    if estimate_tokens(current_text + pending, per_word) <= budget:
        subject = "the change log is" if entry_path is None else "the change log and the pending entry are"
        raise Refusal(f"{subject} under its budget of {budget} tokens")
    remaining = list(raws)
    moved: list[str] = []
    while remaining and estimate_tokens(prefix + "".join(remaining) + pending, per_word) > budget:
        moved.append(remaining.pop(0))
    if not moved:
        raise Refusal(f"no whole entry can move out of the change log to fit its budget of {budget} tokens")
    if pending and estimate_tokens(prefix + "".join(remaining) + pending, per_word) > budget:
        raise Refusal(f"the pending entry does not fit the change log's budget of {budget} tokens even with every entry moved out")
    moved_entries = [parse_raw_entry(raw, shape) for raw in moved]
    archive_path = change_log_archive_path(schema, moved_entries[0].start.isoformat(), moved_entries[-1].start.isoformat())
    standing = (root / archive_path).read_text(encoding="utf-8") if (root / archive_path).exists() else ""
    archive_text = appended_archive(standing, "".join(moved))
    new_log_text = prefix + "".join(remaining)
    with environment.store.transaction() as act:
        refuse_new_failures(environment, {path: new_log_text, archive_path: archive_text})
        act.replace(path, new_log_text)
        act.replace(archive_path, archive_text)
    return archive_path


def header_index(raws: Sequence[str], header_prefix: str) -> int:
    """The index of the one raw entry whose header line, after `## `, starts with header_prefix, refusing on zero or several."""
    matches = [index for index, raw in enumerate(raws) if header_line(raw).removeprefix("## ").startswith(header_prefix)]
    if not matches:
        raise Refusal(f"no entry whose header starts with '{header_prefix}'")
    if len(matches) > 1:
        raise Refusal(f"{len(matches)} entries whose header starts with '{header_prefix}'; name one")
    return matches[0]


def first_line_of(prefix: str, raws: Sequence[str], index: int) -> int:
    """The 1-based line at which entry index begins in a log made of prefix and raws."""
    return len((prefix + "".join(raws[:index])).splitlines(keepends=True)) + 1


def fails_within(findings: Iterable[Finding], path: str, first: int, count: int) -> list[Finding]:
    """The FAILs among findings that point at the count lines from first in the file at path."""
    return [
        finding
        for finding in findings
        if finding.level == FAIL and finding.where.rpartition(":")[0] == path and first <= int(finding.where.rpartition(":")[2]) < first + count
    ]


def land_entry_replacement(environment: Environment, corpus: Corpus, path: str, prefix: str, raws: Sequence[str], index: int, replacement: str) -> None:
    """Replace the raw entry at index with a replacement text, refusing a replacement that holds a FAIL of the change-log check and any other candidate FAIL."""
    new_text = prefix + replaced(raws, index, replacement)
    first = first_line_of(prefix, raws, index)
    holding = fails_within(check_change_log(corpus.substituted({path: new_text})), path, first, len(replacement.splitlines()))
    if holding:
        raise Refusal(f"the replacement holds a FAIL of the change-log check: {holding[0].message}")
    with environment.store.transaction() as act:
        refuse_new_failures(environment, {path: new_text})
        act.replace(path, new_text)


def parsed_entry(raw: str, header_prefix: str, shape: ChangeShape) -> ChangeEntry:
    """The entry a raw text holds, refused naming repair when it does not parse."""
    try:
        return parse_raw_entry(raw, shape)
    except EntryShapeError as error:
        raise Refusal(
            f"the entry whose header starts with '{header_prefix}' does not parse: {error.message}; "
            "'memento change repair' replaces an entry that fails the check"
        ) from error


def refuse_blank_value(label: str, value: str) -> None:
    """Refuse a field value that says nothing."""
    if not value.strip():
        raise Refusal(f"{label} is empty")


def set_entry_field(environment: Environment, header_prefix: str, field: str, value: str) -> str:
    """Set one field of the one entry whose header starts with header_prefix, the whole new entry built from its own fields and validated as repair validates a replacement, returning the change log's path."""
    root, schema, path, shape = change_spec(environment)
    label = known_name("change", "field", field, (*shape.fields.names, MERGED_KEY))
    refuse_blank_value(label, value)
    corpus = load_corpus(root)
    prefix, raws = split_log(corpus.text(path))
    index = header_index(raws, header_prefix)
    entry = parsed_entry(raws[index], header_prefix, shape)
    if label == MERGED_KEY:
        refuse_unmerged_sha(root, schema, value)
        updated = entry
    else:
        updated = replace(entry, fields=shape.ordered({**entry.fields, label: value}))
    land_entry_replacement(environment, corpus, path, prefix, raws, index, updated.render(width=shape.width))
    return path


def repair_entry(environment: Environment, header_prefix: str, entry_path: Path) -> str:
    """Replace the one entry whose header starts with header_prefix, when it holds a change-log FAIL and its replacement holds none, returning the change log's path."""
    root, schema, path, shape = change_spec(environment)
    corpus = load_corpus(root)
    prefix, raws = split_log(corpus.text(path))
    index = header_index(raws, header_prefix)
    first, count = first_line_of(prefix, raws, index), len(raws[index].splitlines())
    if not fails_within(check_change_log(corpus), path, first, count):
        raise Refusal(
            f"the entry whose header starts with '{header_prefix}' holds no FAIL of the change-log check; "
            "repair is for an entry that fails the check"
        )
    raw = read_entry_yaml(entry_path)
    entry = entry_of_file(raw, shape)
    refuse_unproven_merge(root, schema, raw)
    trailing = CANONICAL_FINAL_TRAILING_BLANK_LINES if index == len(raws) - 1 else CANONICAL_TRAILING_BLANK_LINES
    replacement = replace(entry, trailing_blank_lines=trailing).render(width=shape.width)
    land_entry_replacement(environment, corpus, path, prefix, raws, index, replacement)
    return path


@where_kept("change")
def check_change_log(corpus: Corpus) -> Iterator[Finding]:
    """Fail a schema whose change fields cannot shape an entry, entries off the shape it declares, and entries dated out of order."""
    path = home_of(corpus, "change")
    shape = change_shape(corpus.schema["kinds"]["change"])
    unsound = shape.unsoundness()
    if unsound:
        yield fail(SCHEMA_HOME, f"the change kind {unsound}")
        return
    previous: ChangeEntry | None = None
    for line_number, header, body in split_entries(corpus.text(path)):
        try:
            entry = parse_entry_text(header, body, shape)
        except EntryShapeError as error:
            yield fail(f"{path}:{line_number + error.offset}", error.message)
            continue
        if previous is not None and entry.start < previous.start:
            yield fail(
                f"{path}:{line_number}",
                f"dated {entry.start.isoformat()} after an entry dated {previous.start.isoformat()}; entries run oldest first",
            )
        previous = entry


@where_kept("change", "fact")
def check_change_log_pointers(corpus: Corpus) -> Iterator[Finding]:
    """Fail the fact record reaching the change log other than as 'decided YYYY-MM-DD, see <change log home>'."""
    entry_dates = set(ENTRY_DATE.findall(corpus.text(home_of(corpus, "change"))))
    fact = home_of(corpus, "fact")
    mention, pointer = change_log_mention(corpus.schema), change_log_pointer(corpus.schema)
    for number, line in enumerate(corpus.text(fact).splitlines(), 1):
        where = f"{fact}:{number}"
        mentions = line.count(mention)
        pointers = pointer.findall(line)
        if mentions > len(pointers):
            yield fail(where, f"cites the change log other than as '{change_log_pointer_form(corpus.schema)}'")
        for date_text in pointers:
            if date_text not in entry_dates:
                yield fail(where, f"points at a change-log entry dated {date_text}; none exists")


@change_group.command(
    "add",
    help=(
        "Write one entry into the change log (the change kind's home) at its start date's place, the end for the newest, built from "
        "<entry-yaml>: start, end (a change of several days), title, merged, and one key per field the schema's change kind declares, the "
        "field's label in lowercase with underscores (FROM → TO is from_to), each value text or a list of lines. Fields render in schema "
        "order. Reads .claude/memento.yaml, the change log and <entry-yaml>; prints the path written. Every fault of the file's keys and "
        "values is named at once. Refuses: an entry-yaml that does "
        "not read, is not UTF-8, is not valid YAML or is not a mapping with text keys; a key the entry does not take; a required field that is "
        "missing or empty; a start or end that is not a "
        "calendar date or is quoted; over word_cap words outside the uncapped_fields (INVALIDATES when the schema names none); a "
        "one_line_fields field spanning lines; an entry above its place "
        "that does not parse; a start or end after today; a merged sha that git does not know as an ancestor of "
        "the project's main branch, here or on a remote as last fetched; no merged sha, unless the schema's change kind says 'merged: optional'; "
        "a schema whose change fields cannot shape an entry; a candidate FAIL."
    ),
)
def add(
    ctx: typer.Context,
    entry_path: Path = typer.Argument(..., help="A block-form YAML file with the entry's start, end, title and merged, and one key per field the schema declares."),
    quiet: bool = quiet_option(),
) -> None:
    """Append one new entry to the change log."""
    with refusals_reported():
        path = append_entry(ctx.obj, entry_path)
    announce(path, quiet)


@change_group.command(
    "supersede",
    help=(
        "Add SUPERSEDED-BY '<by>' to the one entry dated <date> whose title starts with <title-prefix>, or append "
        "<by> as a further line of its existing SUPERSEDED-BY. Reads .claude/memento.yaml and the matching entry; "
        "prints the path written. Refuses: a <date> that is not a calendar date; zero or several matching entries; a "
        "matching entry that does not parse; the word cap broken by the addition; a schema that declares no SUPERSEDED-BY field or whose "
        "change fields cannot shape an entry; a candidate FAIL."
    ),
)
def supersede(
    ctx: typer.Context,
    date_text: str = typer.Argument(..., help="The matching entry's start date, YYYY-MM-DD."),
    title_prefix: str = typer.Argument(..., help="A prefix of the matching entry's title."),
    by: str = typer.Argument(..., help="The SUPERSEDED-BY text to add or append."),
    quiet: bool = quiet_option(),
) -> None:
    """Add or extend one entry's SUPERSEDED-BY field."""
    with refusals_reported():
        path = supersede_entry(ctx.obj, date_text, title_prefix, by)
    announce(path, quiet)


@change_group.command(
    "age",
    help=(
        "Move the change log's oldest whole entries, unedited, into "
        "<archived home>/<change log name>-<first>--<last>.md until the log is under its budget_tokens, "
        "in one act; an archive file of that name takes them after the entries it holds. Reads .claude/memento.yaml and the entries it "
        "moves; prints the archive path, which the archived home covers without a `retired` line in the schema. With <entry-yaml>, the entry 'change add' is about to append counts "
        "toward the budget and is not written, so the add lands after. Refuses: the log, with the pending entry when "
        "given, already under budget; a pending entry 'change add' would refuse; a pending entry that fits no budget "
        "even with every entry moved out; no whole entry whose move brings the log under budget; a moved entry that does not parse; a schema whose "
        "change fields cannot shape an entry; a candidate "
        "FAIL."
    ),
)
def age(
    ctx: typer.Context,
    entry_path: Path | None = typer.Argument(None, help="A pending entry's YAML, as 'change add' takes it, to make room for."),
    quiet: bool = quiet_option(),
) -> None:
    """Move the oldest whole entries out of the change log until it, with any pending entry, is under budget."""
    with refusals_reported():
        archive_path = age_out(ctx.obj, entry_path)
    announce(archive_path, quiet)


@change_group.command(
    "set",
    help=(
        "Set one field (a label the schema's change kind declares, such as WHY, or merged) of the one entry whose header line "
        "starts with <header-prefix> (the text after '## ') to a value: the whole new entry is built from the entry's own "
        "fields with that field replaced, validated as 'change repair' validates a replacement, and landed in place with "
        "the blank lines it had; a multi-line value separates its lines by newlines; merged is a sha checked as 'change add' checks it "
        "and not written, so setting it leaves the entry as it stands. Reads .claude/memento.yaml and the change log; "
        "prints the path written. Refuses: a field the schema does not declare (naming the fields); a value that is empty "
        "or blank; a merged sha that git does not know as an ancestor of the project's main branch; zero or several entries whose header line starts with <header-prefix>; an entry that does not parse "
        "('change repair' replaces it); a replacement that holds a FAIL of the change-log check, named; a candidate FAIL "
        "elsewhere; a schema whose change fields cannot shape an entry."
    ),
)
def set_field(
    ctx: typer.Context,
    header_prefix: str = typer.Argument(..., help="The start of the entry's header line, the text after '## '."),
    field: str = typer.Argument(..., help="The field to set: a label the schema's change kind declares, as it spells it, or merged."),
    value: str = typer.Argument(..., help="The field's new value; lines of a multi-line one are separated by newlines."),
    quiet: bool = quiet_option(),
) -> None:
    """Set one field of a change-log entry."""
    with refusals_reported():
        path = set_entry_field(ctx.obj, header_prefix, field, value)
    announce(path, quiet)


@change_group.command(
    "repair",
    help=(
        "Replace the one entry whose header line starts with <header-prefix> (the text after '## '), whole, with the entry "
        "in <entry-yaml>, with the seam its position gives. Reads .claude/memento.yaml, the change log and <entry-yaml>; "
        "prints the path written. Refuses: zero or several entries whose header line starts with <header-prefix>; an entry "
        "that holds no FAIL of the change-log check (repair is for an entry that fails the check); a replacement that holds "
        "a FAIL of the check, named; an entry-yaml that does not read, is not UTF-8, is not valid YAML, is not a mapping, "
        "holds a key or value the entry does not take, or holds a date that is not a calendar date; a merged sha that git "
        "does not know as an ancestor of the project's main branch; a candidate FAIL elsewhere."
    ),
)
def repair(
    ctx: typer.Context,
    header_prefix: str = typer.Argument(..., help="The start of the entry's header line, the text after '## '."),
    entry_path: Path = typer.Argument(..., help="A block-form YAML file with the replacement's keys, as 'change add' takes them, superseded_by too."),
    quiet: bool = quiet_option(),
) -> None:
    """Replace one entry that fails the check with the entry in a YAML file."""
    with refusals_reported():
        path = repair_entry(ctx.obj, header_prefix, entry_path)
    announce(path, quiet)
