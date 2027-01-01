# memento

Typed reads and writes of a project's records, checked against the schema in the project's `.claude/memento.yaml`.

Run it from any directory inside the project's git checkout:

    uvx --from git+https://github.com/the-agents-of-anarchy/memento@v0.20.2 memento check

The skills that teach agents to keep records with it ship as a plugin from this repository, at the same version:

    /plugin marketplace add the-agents-of-anarchy/memento
    /plugin install memento --marketplace the-agents-of-anarchy/memento

`memento --help` lists the verbs. The project declares itself in `.claude/memento.yaml`: its kinds and their homes, and a top-level `project:` block holding the values memento cannot derive (ratification date, main branch, record space, code roots, history start file, measured CLI, commit type and subject word cap), and optionally `journal_corrections`: the commits, ruled by a person, that the append-only history check skips, each a full `commit` sha and the `ruling` it rests on, an events path and minute that must resolve to the decision line of a person.

The schema shapes the records too. Its `labels` and `required_labels` are what a directive carries (leave `ground` out and no ground is asked for), its `fields` and `required_fields` what a change-log entry carries, its `entry_labels` the paragraphs of a failure, its `columns` a results row. Two optional keys of the change kind: `uncapped_fields` names the fields `word_cap` does not count (`[INVALIDATES]` by default), and `merged: optional` takes an entry for a change no commit holds.

A refusal lands nothing, and its last line names `memento--steward`, the agent that keeps the tool, for when the refusal itself is wrong.

Develop: `uv sync && uv run python -m pytest tests -q -n 8`. Needs Python 3.12 or newer.

## Moving an older schema to the current shape

`memento check` refuses a schema of an older dialect with a line naming what is missing. Fix them by hand, running `memento check` after each step; `memento init` in a scratch repository writes a current schema to copy kinds from.

1. Add the top-level `project:` block (see above). `measured_cli` must name an existing file.
2. Rename an event kind that is not `events` and every route that points at it, under `events:` and in the map.
3. Declare the kinds that every project needs, `charter`, `schema` and `map`, and of the others those you use, each with its home. Kinds of your own stay as they are, each with `home`, `tier`, `load` and `verification`.
4. Give the failure home the form `.../{date}/failures*.md`.
5. Give the map exactly one row per declared kind that has a home, a pattern row for a wildcard home such as `docs/lists/*.md`, and rewrite a row whose kind or path changed.
6. List every other file under the record space as a map row, a declared product, or a retired path (a harness lock file goes in `.gitignore`).
7. Write a change-log pointer in a fact as `decided YYYY-MM-DD, see docs/architecture_log.md`, and pair each failure entry with a failure events line (`memento failure add` does both).
