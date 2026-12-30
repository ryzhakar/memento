# Conventions

## commit & merge

### work-on-the-session-branch
when    committing or pushing in this repository
do      commit on the steward/session branch and push that branch after each commit; release on my own judgment once the full suite and the check pass, moving main by a fast-forward push and tagging the release commit
never   commit on main, rewrite it, or wait for the owner to sign off on a release
why     the owner does not sign off on releases, and every member installs from main and its tags, so main holds released states only
ground  owner ruling, 2026-12-24, "you can release things without me. i don't sign off on them.", recorded in docs/orchestration_log/history/2026-10-21/events.md; the branch itself from the owner ruling of 2026-10-22 in the same file

### update-the-installed-plugin
when    a release is on main and tagged
do      on each machine where members live, run `claude plugin marketplace update memento`, then `claude plugin update memento@memento` from the home folder once for each scope that `claude plugin list` shows, the scope named by `--scope user` or `--scope project`, and look at that list again
never   count a release as done while the installed plugin is older
why     members run the plugin that is installed, and 0.11.1 to 0.12.0 never reached them
ground  docs/orchestration_log/history/2026-12-28/events.md, the decision line of 2026-12-28 on the update, and docs/orchestration_log/history/2026-12-30/events.md, the receipt line of 2026-12-30 on the scopes; the owner ruling of 2026-12-28T13:56 on rolling out plugins, quoted in the first of the two files

## code

## measuring & quoting

## reviewing & tests

### quieter-report-keeps-its-loud-cases
when    a change makes a report, a check or a refusal say less than before
do      list the cases that must still be said, and give each a test that fails when it falls silent
never   release it with a test of the silenced case alone
why     the mend of 0.12.1 silenced a false line of pat-down and a true one with it, and ten releases carried that, up to 0.16.1
ground  docs/orchestration_log/history/2026-12-29/failures.md, A mend hid the loss that its own help promised to tell

## writing craft

### no-russian-sources
when    citing a source in anything written or shipped
do      cite no Russian-authored source
never   cite one, whoever suggested it
why     the owner ruled it for every writing, the society included
ground  owner ruling, 2026-10-15T17:02+0300 and 21:52+0300, journal /Users/ryzhakar/pp/agents-of-anarchy-marketplace/docs/orchestration_log/history/2026-10-15/events.md lines 17 and 28

### public-journal-names-no-team
when    writing anything this public repository holds, the journal and commit subjects included
do      call an outside team "an outside team" and cite its records by date alone
never   write the name, a folder path or a figure of a team that asked to stay out of public places
why     every push publishes the records, and a pushed line leaves only by a rewrite of main
ground  docs/orchestration_log/history/2026-10-21/events.md, the decision and receipt lines of 2026-12-27 on the outside team's wish

## delegating agents

### agent-source-line-counts
when    briefing an agent to read sources and report what it read
do      ask it to name each source's line count read against the source's length
never   take "I read it" without the counts
why     an agent's binding report once claimed full manifesto loads while four of five stopped at the tool output cap
ground  docs/orchestration_log/history/2026-10-16/events.md, the decision line of 2026-10-16 adopting commons line 86 (maximalist-review, 2026-10-16T14:13+0300); checked against the steward's own reviewer

### agent-correction-in-the-brief
when    correcting an agent that is already running
do      write the correction into the agent's brief file in the same turn, then message the agent
never   leave a correction only in the message
why     a correction lives only in the running agent's context, and the next agent briefed from the same file repeats the defect
ground  docs/orchestration_log/history/2026-10-16/events.md, the decision line of 2026-10-16 adopting commons line 91 (maximalist-review, 2026-10-16T21:13+0300)

## people
