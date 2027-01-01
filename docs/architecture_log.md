# Architecture Log

## 2026-12-24 — The schema shapes directives, changes, failures and results
KIND:          runnable
FROM → TO:     Labels, change fields, failure paragraphs and result columns were fixed in the code, whatever the schema declared → each verb and check takes them from the schema; a directive needs `ground` only where required_labels says so.
WHY:           A project whose schema dropped or added a label had to fork the tool to pass its own checks.
INVALIDATES:   Every note that a schema's labels must match memento's own, and every fork made for that; the schema text saying an aged archive file joins the retired list, since the archived home covers it. `failure add` now takes one paragraph per schema label.
EVIDENCE:      tests/test_living.py and tests/test_changelog.py; released in v0.11.0.

## 2026-12-24 — Commit takes moved and deleted records
KIND:          runnable
FROM → TO:     `memento commit` refused a path absent from the working tree, and any other record beside a span's journal → it commits a deleted or moved path, staged or not, and refuses only another span's journal files.
WHY:           Archiving a spec leaves one path gone and one new, and members committed such moves by hand.
INVALIDATES:   Every instruction to commit a record's move or a new archive file with plain git.
EVIDENCE:      tests/test_commit.py; released in v0.11.0.

## 2026-12-28 — A journal commits past other records' failures
KIND:          runnable
FROM → TO:     `memento commit` refused every record while any record failed the check → journal files named alone are refused only for a failure of their own; one elsewhere is told on stderr. Any other record named still waits for the whole check.
WHY:           A page that no kind admits, or another member's half-written record, kept a journal from being committed, and members fell back to plain git.
INVALIDATES:   Every note that `memento commit` proves the whole check green: a commit of the journal alone proves only its own files.
EVIDENCE:      tests/test_commit.py; released in v0.13.0.

## 2026-12-28 — A person is a handle, and nobody is the owner by default
KIND:          runnable
FROM → TO:     A journal line's human actor was `owner`, with git's user name filled in beside it, and only a kind verified `owner-stated` stood on a human's word → the actor is `person:<handle>` or `user`, git's name is written nowhere, `person-stated` is the word for it, and a ground may name a ruling, a person or the user, each with its date.
WHY:           Two people can decide on different matters of one project, and the full name from git went into public journals that nobody had asked to carry it.
INVALIDATES:   Every note that the journal's human actor must be `owner`, that init reads the human's name from git, and that the skill for carrying out a ruling is `owner-ruling`: it is `ruling-execution`. Lines and schemas that say `owner`, `owner:<name>` or `owner-stated` still agree, this project's own among them.
EVIDENCE:      tests/test_event.py, tests/test_scaffold.py and tests/test_check_port.py; released in v0.15.0.

## 2026-12-29 — A close names the journal files of a new day
KIND:          runnable
FROM → TO:     The HEAD line of a close block named a new day's folder alone, and pat-down passed over every journal file of the closed span → the line names each file where the new folder holds nothing but the journal, and pat-down passes over only those that a commit since the close holds.
WHY:           A failures file lost before its commit was reported by nothing, and on a new day it could not even be missed by name.
INVALIDATES:   Every pat-down of 0.12.1 to 0.16.1 that showed no gone journal file: it did not look. A close block written before 0.16.2 that names a new day's folder gives one gone line at the next start.
EVIDENCE:      tests/test_read.py; released in v0.16.2.

## 2027-01-01 — An agent's journal may lie in a private store of its own
KIND:          runnable
FROM → TO:     Every project kept its agents' journal, session notes and drafts in its own repository, and an agent was whoever worked from one project's charter and records → a project whose schema lists none of the journal kinds leaves them to each agent's private store, a git repository apart from every project, and an agent is the same one wherever it goes on from the same journal.
WHY:           The diary of an agent lay open in public repositories, and an agent is larger than a single project (ruling of person:ryzhakar, 2027-01-01, heard by newcomers--identity).
INVALIDATES:   Every note that the journal must lie in the project, that the schema must list events, digest, failure and scratch, and that a retired project ends its operator. A project that lists the journal kinds works as before.
EVIDENCE:      tests/test_private_store.py; released in v0.17.0.

## 2027-01-01 — A project keeps only what a newcomer to it needs
KIND:          runnable
FROM → TO:     A whole kind of record belonged to the project, and a rule of one agent stood among the project's → each kind is split by one question, whether somebody who joins tomorrow needs the sentence to use the thing or to change it rightly, and in doubt it leaves; `directive keep` and `directive share` move a rule either way, `store leave` takes the journal out of a schema and a map, and the pat-down says that a store has no remote without calling it lost.
WHY:           The line of the first draft left too much in the project, its agent's own rules above all (ruling of person:ryzhakar, 2027-01-01, heard by newcomers--identity).
INVALIDATES:   The question at a close in a store, whether a line would still be true if somebody else did the work; every note that the journal kinds are taken out of a schema by hand; every demand that a store has a remote.
EVIDENCE:      tests/test_private_store.py; released in v0.18.0.

## 2027-01-01 — Each of several agents takes its own journal, and a line put back is no loss
KIND:          runnable
FROM → TO:     `store take` copied the whole journal of a project, and its verbs went on writing there until `store leave` took the journal out for everybody; a written line that a commit changed stayed a FAIL though a later commit put it back → `store take` with file names copies those alone, before or after `store leave`, and the taker's verbs write to its store from then on; `store leave --others` passes over files of other agents; a line that stands again where it stood, letter for letter, is no FAIL.
WHY:           Three agents write in one project and could not leave it one by one, and a slip in a journal had no end but a person's ruling (reported by two members of the society, 2027-01-01).
INVALIDATES:   Every note that the journal verbs write to the project until `store leave` has run, that a journal is taken whole, and that only project.journal_corrections ends a FAIL over a changed line.
EVIDENCE:      tests/test_private_store.py and tests/test_corrections.py; released in v0.19.0.

## 2027-01-01 — A store knows the form a journal was written in
KIND:          runnable
FROM → TO:     A journal taken into a store was held to the shipped form from its first day → `store take` writes into the store's memento-store.yaml, a record of the store from now on, the day up to which files keep their old shape (`old_form_until`) and the project's own event kinds (`event_kinds`), and the checks there follow both; `directive keep` takes several ids and moves all or none.
WHY:           A journal of 1,280 lines under two kinds of its project's own failed line by line in its store, and the project's hook then refused every commit.
INVALIDATES:   Every FAIL that memento 0.17.0 to 0.19.0 gave over old journal files in a store; the note that a store's own file holds nothing but its form.
EVIDENCE:      tests/test_private_store.py; released in v0.19.1.

## 2027-01-01 — A project declares only the kinds it uses
KIND:          runnable
FROM → TO:     A schema had to declare frame, directive, change, fact and archived whether the project used them or not → it needs charter, schema and map alone, and all four journal kinds together where it keeps a journal; a check of a kind left out is silent, and a verb on one is refused with the way to begin it; `store leave` works without a map.
WHY:           Once the journals had left, a small project kept empty records that every newcomer read for nothing (reported by newcomers--place-maker, 2027-01-01).
INVALIDATES:   Every note that a schema must declare every kind memento knows, or that `memento check` fails one that leaves out frame, directive, change, fact or archived; every empty record kept for that reason alone.
EVIDENCE:      tests/test_private_store.py and tests/test_foreign_schema.py; released in v0.20.0.

## 2027-01-01 — A record leaves together with its kind
KIND:          runnable
FROM → TO:     `memento commit` refused a deleted file whose kind the same change takes out of the schema, as no record → it commits the file beside the schema where the schema at HEAD still covers it; a file left standing without its kind is refused as before.
WHY:           A project that gives up a kind it does not use had to commit the step by plain git, met in this project on the day 0.20.0 allowed it.
INVALIDATES:   Every instruction to commit the removal of a kind and its record with plain git.
EVIDENCE:      tests/test_private_store.py; released in v0.20.1.
