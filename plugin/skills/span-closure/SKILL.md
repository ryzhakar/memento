---
name: span-closure
description: >
  Close out a stretch of work — one continuous thread of narrative —
  flushing, summarizing, and auditing what it leaves behind.
  The end of a stretch of work is signalled ahead of it: work completes,
  the person the work is for calls an end,
  notice arrives that the working text — the text in front of one right now — is about to be condensed,
  "close the session", "wrap up", "we're done here", "finish up", "before we stop".
---

<enter-at-a-foreseeable-end>
Count a stretch of work as beginning where working text first carries the work now in hand; never count one as beginning before that.

Take a stretch of work as ended where the work in hand no longer continues its thread; never take one as ended while the work in hand still continues it.

Enter at a foreseeable end — an end something signals ahead of it; never enter where nothing signalled the end.

Refuse this whole procedure at a blind end — an end arriving with no signal ahead of it; never close a stretch of work nobody saw ending.
</enter-at-a-foreseeable-end>

<flush-what-went-unwritten>
Read what this stretch of work wrote into the journal — where event-capture writes an event — against what it did; never skip that comparison.

Write every event this stretch of work left unwritten — every happening here of a kind schema-resolution names — each through event-capture; never write one by other means.

Treat this flush as a second pass over what should already be written; never treat it as what writes events.

Leave each event's own writing to event-capture at the moment it happens; never let an event wait for the end.

Add what is missing; never rewrite an event already written.
</flush-what-went-unwritten>

<condense-what-the-stretch-carried>
Write one closing summary of the whole working text this stretch of work carried — a lossy condensation, keeping what it can and dropping the rest — through record-writing; never write a second for one end.

Condense into a summary a set of records or the whole working text a stretch of work carried; never condense anything else into one.

Tell one summary from another by the set it condensed and by the occasion that produced it — what called for the writing, and when; never tell one from another by its content.

Write the summary oneself; never have another write one in one's place.

Grant every summary the full force of one's own record, whatever occasion produced it; never attach an exception to one.

Leave a summary's content unconstrained — no declared shape it has to match, no field of it guaranteed; never demand a named field of a summary.

Replace a summary by a fuller summary through record-writing; never edit one in place.
</condense-what-the-stretch-carried>

<give-the-project-what-is-its-own>
Ask, where the journal lies in a private store, of each decision, discovery, and failure of this stretch of work whether somebody who joins the project tomorrow needs it, to use the thing or to change it rightly; never close with one unasked.

Write what they need into the project's own records through record-promotion, without yourself in it; never leave it in the store alone, and never write there what is doubtful.

Write a person's decision there with their handle and its date; never quote their words in the project.
</give-the-project-what-is-its-own>

<write-the-baseline>
Write a `baseline` record — the standing statement of the state this work is expected to be in — naming the state this stretch of work leaves behind, through record-writing; never write one naming the state this stretch of work began in.

Take the baseline's shape from the schema — what fixes a record's shape — through schema-resolution; never take it from elsewhere.

Skip the `baseline` where the schema declares no such kind, the summary standing as the expected state; never invent a home for one.
</write-the-baseline>

<audit-the-waking-causes>
Audit every waking cause — what begins later work — this stretch of work laid through staging-relay, confirming each still points at work that remains; never end a stretch of work leaving one unexamined.

Write what the audit found through event-capture; never leave a waking cause found stale unwritten.
</audit-the-waking-causes>

<let-the-end-come>
Let the end come once the flush, the summary, the `baseline`, and the audit are done or written down as undone; never delay an end for a step of this procedure.
</let-the-end-come>

<close-the-span-and-the-tool>
Close the span by writing a short narrative, then a closing block that says where the work stands: the commit it ended on and whether the tree was clean, the state in a few lines, what is still open, and the first step to take next; never end a stretch of work without that block.

If `uv` is available, `memento digest add` writes the narrative and `memento digest close` writes the closing block and the closing event in one step, taking the time from the clock; it refuses an empty field, an over-long state, a next step of more than one line, and a span that is already closed. Where the journal lies in a private store, it lists those decisions, discoveries, and failures and waits until `--shared` names each project record that holds what was the project's, or says `none`. This is the recommended way. `memento check` then confirms the records still pass.
</close-the-span-and-the-tool>

