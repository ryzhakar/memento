# 2026-12-29 — failures

## A mend hid the loss that its own help promised to tell

What happened: The mend of 0.12.1 took the closed span's own journal files out of the pat-down's gone lines. A failures file that was never committed and then lost was told by 0.12.0 and by nothing since, up to 0.16.1. A reader who was told no names found it on 2026-12-29, one day after the release.

Mechanism: The code took the names out without asking git, while the help and the docstring said that they are left out once committed. The tests covered the case that was to fall silent and none that had to stay loud, though this member had written beforehand, for the reviewer, that hiding a change is worse than the fault and that a close must not hide an uncommitted journal.

Correction: The span's own files are left out only where HEAD holds them otherwise than the HEAD of the close did, and a close names the files of a new day. Three tests hold the lost cases. A mend that makes a report quieter gets a test for each case that must stay loud before it is released.
