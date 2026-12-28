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
