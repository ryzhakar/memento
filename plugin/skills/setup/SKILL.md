---
name: setup
description: >
  Explain this memory system to the user, place what that project
  already wrote into it, and write the configuration it runs on.
  First use in a project, "set up memento", "install memento", "configure memento",
  "what is this system", "start keeping memory for this project",
  or any request to explain or configure it.
---

<read-the-design-before-explaining>
Read the design at `${CLAUDE_PLUGIN_ROOT}/ONTOLOGY.md` end to end before explaining this system; never explain it from a summary.

Read the shipped default — the schema at `${CLAUDE_PLUGIN_ROOT}/config/default.yaml`, declaring each kind of record this system keeps, a record being a written statement made to outlast the work that wrote it, the home each kind is given, meaning the one path its records sit at, the tier holding that home, meaning the storage level, and the depth each kind's content is checked to — before proposing where anything in this project goes; never propose a placement from memory.

Hand a project already carrying a charter — the file loaded at the start of every conversation and read as governing the project — to `corpus-reconciliation`; never rewrite a standing charter here.
</read-the-design-before-explaining>

<state-the-condition-to-the-user>
Address the whole explanation to the user — the human at this session's keyboard; never address it to anyone else.

Take the user as the person who decides on everything in this project, unless the peer society's folder of people or the project's records name another for a matter; never settle such a matter on the user's word.

State the condition first: this conversation ends and takes everything learned in it, and the next one opens knowing no more than what the project has written down; never open with this system's parts.

State what that costs the user: a decision made three weeks ago goes on being honoured while something holds the record of it, and nothing announces the moment one stops being honoured; never state that loss as occasional.

State what the system returns: what is written at the paths this system names is read back at the start of every later conversation, and what is written elsewhere waits to be looked for; never promise more than what is written comes back.

State the price: a decision worth keeping gets written down in the stretch of work that makes it, and that writing takes time out of the work; never present the system as free.

State that these files are committed with the project, so a push to a public repository publishes them, and ask whether this project's is public; never leave that unsaid.

Say all of it in the words the user uses about the project; never say a part of it in this system's words.

Name a file by its path when speaking to the user; never name a kind, a home, or a tier to the user.
</state-the-condition-to-the-user>

<read-the-project-before-asking>
Read the project's own files before asking the user anything; never open with a question.

Collect every file holding durable writing about the project — what it is for, how it works, what was decided, what the standing rules are, what is still owed; never collect a file of the product, the product being what the work makes, such as source, data, and builds.

Read what each collected file holds against what each kind admits; never sort a collected file by its name.

Name the kind each collected file matches, or name it matching none; never leave one unsorted.

Look whether the project's records already name who decides on something in it; never take a name from the version control settings.
</read-the-project-before-asking>

<put-the-questions-to-the-user>
Put every question in the words of the project; never put one in the words of this system.

Ask about a thing the user already recognizes — a file the user wrote, a sentence standing in it, a decision the user remembers making; never ask about a part of this system.

Ask what the project is for and how the user will know it is reached; never settle either in the user's place.

Open that question by quoting the sentence the project's own files already give as its purpose; never open it from nothing.

Ask whether the project finishes at a point or runs on without one; never assume either.

Ask what the project may not do on its way there; never supply a limit the user leaves unsaid.

Ask by what handle, a short name of their choosing, the records shall call them, saying that whoever reads the project reads it too; never write their name where they give none.

Take silence for no limit; never press that question again.

Show each collected file to the user by its path with one line saying what it holds; never show one by its kind.

Ask of each collected file whether it still holds, whether it is out of date, or whether it should stop counting; never adopt one unasked.

Ask once whether the files that still hold stay at their paths or move to the paths the shipped default gives, naming both paths for each; never ask that file by file.

Hold the questions to those above; never widen them past that set.
</put-the-questions-to-the-user>

<settle-the-remaining-choices-without-asking>
Settle every remaining choice without asking the user; never hand one over.

Take whole from the shipped default the kinds, the homes, the tiers, the event kinds written down as they happen, the checking depths, and the forms carrying a record's kind and its mark — the note of who wrote it and when; never invent one of the six.

Change a home where the user keeps a file at the path it stands on; never change one on another occasion.

Give the map — the index naming every record and where it sits — a home holding no collected file; never write the map over a file the user wrote.

Take as absent whatever the user leaves unsaid about the goal, the purpose the project pursues; never supply a part of it.

Word every entry this procedure writes, the statement of the reader's condition among them; never ask the user to word one.
</settle-the-remaining-choices-without-asking>

<write-the-configuration>
Write the project's configuration file at `.claude/memento.yaml`, the shipped default's homes kept wherever the user changed none; never leave a project without one, since the tool refuses a project that has none.

Write that file whole, carrying the charter, the schema, and the map, and every further kind that this project has a use for, each with its home and its tier, the event kinds, the checking depths, and both forms; never write a part of it.

Let that file stand in place of the shipped default entire; never fill a gap in one from the other.

Let `schema-resolution` settle which schema is in force from here on; never resolve one by hand.

If `uv` is available, `memento init` is the recommended way to start: it writes the configuration file, the charter stub, the map and a stub of every kind from the user's answers (`--person` with the handle they gave, `--code-root`, `--commit-type`, `--words`, `--ratified-on`, and, where they stated a goal, `--goal` with their own words, `--goal-ground` with who said them, when, and where they stand, and `--goal-evidence` where they named what shows it reached), refuses to overwrite anything, and commits nothing, so the project passes `memento check` once those files are committed. With `--no-journal` it leaves the journal to each agent's private store, as `schema-resolution` describes, where the person who decides on the shape of the records wants no agent's journal in the project. Without `uv`, write the same files from the shipped default.

Take out of a small project each kind it has no use for, its block in the configuration file, its row in the map, and its stub together, and add it again when the first record of that kind is due; never keep an empty record that every newcomer then reads for nothing.

Change only the homes the user chose to differ, then check the file; never leave a schema unchecked.
</write-the-configuration>

<place-each-collected-file>
Treat every collected file as carrying no mark; never read one as marked.

Hold every collected file out of force — power to bind later work — until the user rules on it; never let one bind before that ruling.

Carry every ruling out through `ruling-execution`; never carry one out another way.

Take "still holds" for ratification, returning a file to force, "out of date" for content kept as data, binding nothing, and "should stop counting" for retirement, out of force and kept; never read a fourth answer into a ruling.

Mark each ratified file with the user's own word and today's date, through `record-writing`; never leave one unmarked.

Move each file the user did not ratify into the archive — the store reached by search alone — through `corpus-reconciliation`; never delete one.

Leave a collected file matching no kind at the path it stands on; never move one.

Leave whole a collected file holding two kinds' content; never split a file the user wrote.

Place such a file under the kind holding most of it; never place it under two.

Leave every file of the product untouched; never write one as a record.
</place-each-collected-file>

<write-the-charter>
Leave the charter at `CLAUDE.md`; never offer the user another path for it.

Write every charter entry through `record-writing`; never write one another way.

Write the statement of the reader's condition into the charter: each conversation opens with no memory of the one before, and what the project wrote down is the whole of what carries; never leave that statement out.

Carry the goal into the charter through `record-promotion`, or by `memento init --goal` where that verb writes the charter; never write a goal into the charter another way.

Write one directive — a standing instruction carrying its ground, the reason it cites — opening every stretch of work with `memento:init`; never write a second opening directive.

Ground that directive in the statement of the reader's condition; never leave it ungrounded.

Write into the charter a pointer — a record whose content is another record's home — to the configuration file and a pointer to the map; never copy either file's content into the charter.

Write into the charter a pointer to each ratified file that is to load with it; never point at a file the user did not ratify.

Keep in the charter every standing rule an existing `CLAUDE.md` carried and the user ratified; never drop one.

Write to a charter inside a procedure the user opened; never write to one otherwise.
</write-the-charter>

<build-the-map-and-list-what-is-left>
Build the map through `corpus-reconciliation` once every placement is written; never build one before.

Write through `event-capture` the arrival of each placed file, the goal's entry into the charter, and this stretch of work's start; never write one of the three another way.

Put four lists in front of the user: what was placed and the path each file sits at now, what was moved out of force, what matched no kind and was left alone, and what the user still has to look at; never leave one of the four out.

Name in the fourth list each file holding two kinds' content, each home holding no file at all by its path, and the way the user will know the goal is reached where the user named none; never name in it a thing this procedure settled.

Write each of the four lists by file path in the words of the project; never write one in this system's words.
</build-the-map-and-list-what-is-left>

<close-the-setup>
Tell the user what the next conversation does: the charter loads, `memento:init` runs, and what the project wrote down is read back; never promise the user anything that runs between conversations.

Close this setup once the charter stands, the map matches what exists, and the four lists are in front of the user; never close it before all three hold.
</close-the-setup>
